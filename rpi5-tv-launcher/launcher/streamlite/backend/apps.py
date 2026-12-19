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
        {"name": "Samsung TV Plus", "type": "web", "command": "https://www.samsungtvplus.com", "category": "Streaming", "order": 70},
        {"name": "LG Channels", "type": "web", "command": "https://www.lgchannels.com", "category": "Streaming", "order": 80},
        {"name": "The Roku Channel", "type": "web", "command": "https://therokuchannel.roku.com", "category": "Streaming", "order": 90},
        {"name": "Crackle", "type": "web", "command": "https://www.crackle.com", "category": "Streaming", "order": 100},
        {"name": "Plex", "type": "web", "command": "https://app.plex.tv", "category": "Streaming", "order": 110},
        {"name": "Twitch", "type": "web", "command": "https://www.twitch.tv", "category": "Streaming", "order": 120},
        {"name": "Runtime", "type": "web", "command": "https://www.runtime.tv", "category": "Streaming", "order": 130},
        {"name": "Terminal", "type": "command", "command": "x-terminal-emulator", "category": "Sistema", "order": 900},
    ]
}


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

    def load(self, force: bool = False) -> list[AppTile]:
        apps: list[AppTile] = []
        apps.extend(self._load_manual_apps())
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
        """Persiste a ordem dos apps manuais (os que estão no apps.json)."""
        if not self.config_path.exists():
            return
        try:
            data = json.loads(self.config_path.read_text(encoding="utf-8"))
            current = { (a.get("type"), a.get("command")): a for a in data.get("apps", []) }

            new_list = []
            for idx, item in enumerate(ordered):
                key = (item.get("type"), item.get("command"))
                if key in current:
                    entry = current[key]
                    entry["order"] = (idx + 1) * 10
                    new_list.append(entry)

            # Mantém apps que não estavam na lista enviada
            for key, entry in current.items():
                if key not in {(o.get("type"), o.get("command")) for o in ordered}:
                    new_list.append(entry)

            data["apps"] = new_list
            self.config_path.write_text(
                json.dumps(data, indent=2, ensure_ascii=False),
                encoding="utf-8",
            )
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
            for item in data.get("apps", []):
                apps.append(
                    AppTile(
                        name=item.get("name", "Sem nome"),
                        type=item.get("type", "command"),
                        command=item.get("command", ""),
                        icon=item.get("icon", ""),
                        category=item.get("category", "Favoritos"),
                        order=int(item.get("order", 500)),
                    )
                )
        except Exception as exc:
            print("[apps] erro ao ler config:", exc)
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
            state = subprocess.run(
                ["waydroid", "status"], capture_output=True, text=True, timeout=6
            )
            if "RUNNING" not in state.stdout.upper():
                subprocess.Popen(
                    ["waydroid", "session", "start"],
                    stdout=subprocess.DEVNULL,
                    stderr=subprocess.DEVNULL,
                    start_new_session=True,
                )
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
            proc = subprocess.Popen(
                app.command,
                shell=True,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                start_new_session=True,
            )
        else:
            raise ValueError(f"Tipo de app desconhecido: {app.type}")
    except Exception as exc:
        return f"Erro ao abrir {app.name}: {exc}", None
    return f"Abrindo {app.name}…", proc
