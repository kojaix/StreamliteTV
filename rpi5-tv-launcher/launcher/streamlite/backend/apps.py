"""Carregamento e lançamento de aplicativos do StreamLite — otimizado para desempenho.

Mudanças principais de performance:
- Cache curto de Flatpak/Waydroid (evita subprocess a cada reload)
- Ordenação por campo 'order' (rápida e estável)
- Resolução de ícones locais muito mais fácil (pasta icons/ + match por nome)
- Deduplicação eficiente
"""

from __future__ import annotations

import json
import os
import re
import shlex
import shutil
import subprocess
import time
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any


@dataclass
class AppTile:
    name: str
    type: str
    command: str
    icon: str = ""
    category: str = "Outros"
    order: int = 500


# Cache simples em memória (TTL 90s) — evita listar flatpak/waydroid toda vez
_cache: dict[str, tuple[float, list[AppTile]]] = {}
_CACHE_TTL = 90.0


DEFAULT_APPS = {
    "apps": [
        {"name": "YouTube", "type": "web", "command": "https://www.youtube.com/tv", "category": "Favoritos", "order": 10},
        {"name": "Pluto TV", "type": "web", "command": "https://pluto.tv", "category": "Favoritos", "order": 20},
        {"name": "Tubi", "type": "web", "command": "https://tubitv.com", "category": "Favoritos", "order": 30},
        {"name": "Netflix", "type": "web", "command": "https://www.netflix.com", "category": "Favoritos", "order": 40},
        {"name": "Disney+", "type": "web", "command": "https://www.disneyplus.com", "category": "Streaming", "order": 50},
        {"name": "Prime Video", "type": "web", "command": "https://www.primevideo.com", "category": "Streaming", "order": 60},
        {"name": "+SBT", "type": "web", "command": "https://maissbt.com.br", "category": "Streaming", "order": 70},
        {"name": "Soul TV", "type": "web", "command": "https://soultv.com", "category": "Streaming", "order": 80},
        {"name": "Mercado Play", "type": "web", "command": "https://play.mercadolivre.com.br", "category": "Streaming", "order": 90},
        {"name": "Crackle", "type": "web", "command": "https://www.crackle.com", "category": "Streaming", "order": 100},
        {"name": "Plex", "type": "web", "command": "https://app.plex.tv", "category": "Streaming", "order": 110},
        {"name": "Twitch", "type": "web", "command": "https://www.twitch.tv", "category": "Streaming", "order": 120},
        {"name": "Runtime", "type": "web", "command": "https://www.runtime.tv", "category": "Streaming", "order": 130},
        {"name": "Terminal", "type": "command", "command": "x-terminal-emulator", "category": "Sistema", "order": 900},
    ]
}


def _safe_int(value, default: int = 500) -> int:
    """int() seguro: um 'order' inválido não derruba a lista inteira."""
    try:
        return int(value)
    except (TypeError, ValueError):
        return default


def _atomic_write_json(path: Path, data) -> None:
    """Escreve via arquivo temporário + rename (sem arquivo pela metade
    se o Pi cair no meio da gravação)."""
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8")
    os.replace(tmp, path)


def _app_key(app) -> str:
    """Chave estável de um app (manual ou descoberto)."""
    return f"{app.get('type', '')}|{app.get('command', '')}"


def _normalize_name(name: str) -> str:
    """Normaliza nome para match de ícone (minúsculo, sem espaços/especiais)."""
    s = name.lower().strip()
    s = re.sub(r"[^a-z0-9]+", "", s)
    return s


class AppRepository:
    def __init__(self, config_path: Path | None = None):
        self.config_path = config_path or Path.home() / ".config" / "tv_launcher" / "apps.json"
        self.config_path.parent.mkdir(parents=True, exist_ok=True)
        self.icons_dir = self.config_path.parent / "icons"
        self.icons_dir.mkdir(parents=True, exist_ok=True)
        # Ordem de apps DESCOBERTOS (Flatpak/Waydroid) — não vivem no
        # apps.json, então precisam de um arquivo próprio para persistir.
        self.overrides_path = self.config_path.parent / "order-overrides.json"
        # Personalização do usuário: favoritos e categorias próprias.
        # Separado do apps.json para sobreviver a atualizações do pacote.
        self.settings_path = self.config_path.parent / "settings.json"

    # ---- Personalização (settings.json) ----

    def load_settings(self) -> dict:
        data: dict = {"favorites": [], "customCategories": []}
        try:
            if self.settings_path.exists():
                raw = json.loads(self.settings_path.read_text(encoding="utf-8"))
                if isinstance(raw, dict):
                    favs = raw.get("favorites")
                    cats = raw.get("customCategories")
                    if isinstance(favs, list):
                        data["favorites"] = [str(k) for k in favs]
                    if isinstance(cats, list):
                        data["customCategories"] = [
                            str(c).strip() for c in cats if str(c).strip()
                        ]
        except Exception as exc:
            print("[apps] erro ao ler settings.json:", exc)
            # Arquivo corrompido: guarda backup e volta aos padrões
            try:
                os.replace(self.settings_path, self.settings_path.with_suffix(".json.bak-corrupt"))
            except Exception:
                pass
        return data

    def save_settings(self, data: dict) -> None:
        _atomic_write_json(self.settings_path, data)

    def toggle_favorite(self, key: str) -> list[str]:
        settings = self.load_settings()
        favorites = settings["favorites"]
        if key in favorites:
            favorites.remove(key)
        else:
            favorites.append(key)
        settings["favorites"] = favorites
        self.save_settings(settings)
        return list(favorites)

    def add_category(self, name: str) -> list[str]:
        name = (name or "").strip()
        if not name:
            return self.load_settings()["customCategories"]
        settings = self.load_settings()
        cats = settings["customCategories"]
        if all(c.lower() != name.lower() for c in cats):
            cats.append(name)
        settings["customCategories"] = cats
        self.save_settings(settings)
        return list(cats)

    def remove_category(self, name: str) -> list[str]:
        settings = self.load_settings()
        settings["customCategories"] = [
            c for c in settings["customCategories"] if c.lower() != (name or "").strip().lower()
        ]
        self.save_settings(settings)
        return list(settings["customCategories"])

    def _load_overrides(self) -> dict[str, int]:
        try:
            if self.overrides_path.exists():
                data = json.loads(self.overrides_path.read_text(encoding="utf-8"))
                return {k: _safe_int(v, 500) for k, v in data.items()}
        except Exception as exc:
            print("[apps] erro ao ler order-overrides:", exc)
        return {}

    def load(self, force: bool = False, manual_only: bool = False) -> list[AppTile]:
        """manual_only=True: só os apps do apps.json (rápido, sem subprocess).
        Usado na partida para a tela aparecer imediatamente; Flatpak e
        Waydroid entram depois, em segundo plano."""
        apps: list[AppTile] = []
        apps.extend(self._load_manual_apps())
        if not manual_only:
            apps.extend(self._load_flatpaks(force=force))
            apps.extend(self._load_waydroid_apps(force=force))

        # Deduplicação rápida por (type, command)
        seen: set[tuple[str, str]] = set()
        unique: list[AppTile] = []
        for app in apps:
            key = (app.type, app.command)
            if key in seen:
                continue
            seen.add(key)
            unique.append(app)

        # Overrides de ordem vencem o valor padrão (600/700) dos descobertos
        overrides = self._load_overrides()
        for app in unique:
            key = f"{app.type}|{app.command}"
            if key in overrides:
                app.order = overrides[key]

        # Ordenação estável e barata
        unique.sort(key=lambda a: (a.order, a.category, a.name.lower()))
        return unique

    def to_json(self, apps: list[AppTile]) -> list[dict[str, Any]]:
        result: list[dict[str, Any]] = []
        for app in apps:
            data = asdict(app)
            data["icon"] = self._resolve_icon(app)
            result.append(data)
        return result

    def save_order(self, ordered: list[dict[str, Any]]) -> None:
        """Persiste a ordem de TODOS os apps recebidos.

        Apps manuais voltam para o apps.json; Flatpak/Waydroid (que não
        estão nesse arquivo) vão para order-overrides.json. Assim a
        ordenação sobrevive a reinício e a atualizações do pacote.
        A lista enviada deve ser a lista COMPLETA (não só a categoria
        filtrada), senão os demais apps perdem a posição relativa.
        """
        if not ordered:
            return
        # 1) Overrides para todos os itens, na ordem recebida
        try:
            overrides = self._load_overrides()
            for idx, item in enumerate(ordered):
                key = _app_key(item)
                if key and key != "|":
                    overrides[key] = (idx + 1) * 10
            _atomic_write_json(self.overrides_path, dict(sorted(overrides.items())))
        except Exception as exc:
            print("[apps] erro ao salvar overrides de ordem:", exc)
        # 2) apps.json manual, preservando os que não vieram na lista
        if not self.config_path.exists():
            return
        try:
            data = json.loads(self.config_path.read_text(encoding="utf-8"))
            current = { _app_key(a): a for a in data.get("apps", []) }
            seen: set[str] = set()
            new_list = []
            for idx, item in enumerate(ordered):
                key = _app_key(item)
                if key in current and key not in seen:
                    entry = current[key]
                    entry["order"] = (idx + 1) * 10
                    new_list.append(entry)
                    seen.add(key)
            for key, entry in current.items():
                if key not in seen:
                    new_list.append(entry)
            data["apps"] = new_list
            _atomic_write_json(self.config_path, data)
        except Exception as exc:
            print("[apps] erro ao salvar ordem:", exc)

    def _resolve_icon(self, app: AppTile) -> str:
        """Prioridade:
        1. Campo icon explícito (absoluto, relativo, http, file, data)
        2. Arquivo em ~/.config/tv_launcher/icons/ com nome normalizado
           Ex: "Pluto TV" → pluto.png / plutotv.png / pluto.jpg
        """
        icon = (app.icon or "").strip()
        if icon:
            if icon.startswith(("http://", "https://", "file://", "data:")):
                return icon
            path = Path(icon).expanduser()
            if not path.is_absolute():
                candidates = [
                    self.config_path.parent / path,
                    self.icons_dir / path,
                    Path(__file__).resolve().parent.parent / "assets" / path,
                ]
                path = next((c for c in candidates if c.exists()), path)
            try:
                if path.exists():
                    return path.resolve().as_uri()
            except Exception:
                pass

        # Match automático por nome na pasta icons/
        norm = _normalize_name(app.name)
        if not norm:
            return ""

        for ext in (".png", ".jpg", ".jpeg", ".webp", ".svg"):
            candidate = self.icons_dir / f"{norm}{ext}"
            if candidate.exists():
                try:
                    return candidate.resolve().as_uri()
                except Exception:
                    pass

        # Também tenta o nome original sem espaços
        for ext in (".png", ".jpg", ".jpeg", ".webp"):
            safe = re.sub(r"\s+", "", app.name.lower())
            candidate = self.icons_dir / f"{safe}{ext}"
            if candidate.exists():
                try:
                    return candidate.resolve().as_uri()
                except Exception:
                    pass

        return ""

    def _load_manual_apps(self) -> list[AppTile]:
        if not self.config_path.exists():
            self.config_path.write_text(
                json.dumps(DEFAULT_APPS, indent=2, ensure_ascii=False),
                encoding="utf-8",
            )

        apps: list[AppTile] = []
        try:
            data = json.loads(self.config_path.read_text(encoding="utf-8"))
        except Exception as exc:
            # Config corrompido: preserva o original e recria os padrões
            # em vez de ficar com a tela vazia para sempre.
            print("[apps] config inválido, restaurando padrões:", exc)
            try:
                shutil.copy2(self.config_path, self.config_path.with_suffix(".json.bak-corrupt"))
            except Exception:
                pass
            _atomic_write_json(self.config_path, DEFAULT_APPS)
            data = DEFAULT_APPS
        for item in data.get("apps", []):
            if not isinstance(item, dict) or not item.get("command"):
                continue
            apps.append(
                AppTile(
                    name=item.get("name", "Sem nome"),
                    type=item.get("type", "command"),
                    command=item.get("command", ""),
                    icon=item.get("icon", ""),
                    category=item.get("category", "Favoritos"),
                    order=_safe_int(item.get("order", 500)),
                )
            )
        return apps

    def _cached(self, key: str, force: bool, loader) -> list[AppTile]:
        now = time.monotonic()
        if not force and key in _cache:
            ts, value = _cache[key]
            if now - ts < _CACHE_TTL:
                return value
        value = loader()
        _cache[key] = (now, value)
        return value

    def _load_flatpaks(self, force: bool = False) -> list[AppTile]:
        def loader() -> list[AppTile]:
            if not shutil.which("flatpak"):
                return []
            try:
                result = subprocess.run(
                    ["flatpak", "list", "--app", "--columns=application,name"],
                    capture_output=True,
                    text=True,
                    timeout=8,
                )
                if result.returncode != 0:
                    return []
                apps: list[AppTile] = []
                for line in result.stdout.strip().splitlines():
                    parts = line.split("\t")
                    app_id = parts[0].strip()
                    if not app_id:
                        continue
                    name = parts[1].strip() if len(parts) > 1 else app_id.split(".")[-1]
                    apps.append(AppTile(name, "flatpak", app_id, category="Flatpak", order=600))
                return apps
            except Exception as exc:
                print("[apps] flatpak:", exc)
                return []

        return self._cached("flatpak", force, loader)

    @staticmethod
    def _parse_waydroid_output(output: str) -> list[AppTile]:
        apps: list[AppTile] = []
        name = ""
        package = ""

        def commit() -> None:
            nonlocal name, package
            if not package:
                return
            display_name = name.strip() or package.split(".")[-1].replace("_", " ").title()
            apps.append(AppTile(display_name, "waydroid", package, category="Android", order=700))
            name = ""
            package = ""

        for raw in output.splitlines():
            line = raw.strip()
            if not line:
                commit()
                continue
            if line.startswith("Name:"):
                commit()
                name = line.split(":", 1)[1].strip()
            elif line.startswith("packageName:"):
                if package:
                    name = ""
                package = line.split(":", 1)[1].strip()
            elif line.startswith("categories:"):
                continue
        commit()
        return apps

    def _load_waydroid_apps(self, force: bool = False) -> list[AppTile]:
        def loader() -> list[AppTile]:
            if not shutil.which("waydroid"):
                return []
            try:
                result = subprocess.run(
                    ["waydroid", "app", "list"],
                    capture_output=True,
                    text=True,
                    timeout=10,
                )
                if result.returncode != 0:
                    return []
                return AppRepository._parse_waydroid_output(result.stdout)
            except Exception as exc:
                print("[apps] waydroid:", exc)
                return []

        return self._cached("waydroid", force, loader)


def launch_app(app: AppTile) -> tuple[str, subprocess.Popen | None]:
    """Executa um AppTile. Retorna (mensagem, processo)."""
    proc = None
    try:
        if app.type == "flatpak":
            proc = subprocess.Popen(
                ["flatpak", "run", app.command],
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                start_new_session=True,
            )
        elif app.type == "waydroid":
            def _is_running() -> bool:
                try:
                    state = subprocess.run(
                        ["waydroid", "status"], capture_output=True, text=True, timeout=6
                    )
                    return "RUNNING" in state.stdout.upper()
                except Exception:
                    return False

            if not _is_running():
                subprocess.Popen(
                    ["waydroid", "session", "start"],
                    stdout=subprocess.DEVNULL,
                    stderr=subprocess.DEVNULL,
                    start_new_session=True,
                )
                # Espera a sessão subir de verdade antes de lançar o app
                # (antes, o launch corria atrás e falhava sem avisar).
                deadline = time.monotonic() + 12.0
                while time.monotonic() < deadline and not _is_running():
                    time.sleep(0.5)
            proc = subprocess.Popen(
                ["waydroid", "app", "launch", app.command],
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                start_new_session=True,
            )
        elif app.type == "appimage":
            path = Path(app.command).expanduser()
            if not path.exists():
                raise FileNotFoundError(f"AppImage não encontrado: {path}")
            os.chmod(path, 0o755)
            proc = subprocess.Popen(
                [str(path)],
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                start_new_session=True,
            )
        elif app.type == "web":
            # Web apps são tratados pelo prototype (navegador interno).
            # Fallback caso chegue aqui:
            if not shutil.which("xdg-open"):
                raise RuntimeError("xdg-open não está instalado.")
            proc = subprocess.Popen(
                ["xdg-open", app.command],
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                start_new_session=True,
            )
        elif app.type == "command":
            # Sem shell quando não há metacaracteres: evita surpresas e
            # deixa o processo filho bem definido para closeLastApp matar.
            if any(c in app.command for c in "|><&;`$(){}[]*?~" ):
                proc = subprocess.Popen(
                    app.command, shell=True,
                    stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                    start_new_session=True,
                )
            else:
                proc = subprocess.Popen(
                    shlex.split(app.command),
                    stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                    start_new_session=True,
                )
        else:
            raise ValueError(f"Tipo de app desconhecido: {app.type}")
    except Exception as exc:
        return f"Erro ao abrir {app.name}: {exc}", None
    return f"Abrindo {app.name}…", proc
