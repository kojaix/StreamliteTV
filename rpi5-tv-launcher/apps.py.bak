"""Carregamento e lançamento de aplicativos do StreamLite.

Esta camada extende o legado ``tv_launcher.py`` para o modo híbrido:
o PyQt6 continua sendo responsável pelas ações no sistema, enquanto a
interface é renderizada em HTML/CSS/JS dentro do QWebEngineView.
"""

from __future__ import annotations

import json
import os
import shutil
import subprocess
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any


@dataclass
class AppTile:
    name: str
    type: str
    command: str
    icon: str = ""
    category: str = "Outros"


DEFAULT_APPS = {
    "apps": [
        {"name": "YouTube", "type": "web", "command": "https://youtube.com/tv", "category": "Favoritos"},
        {"name": "Netflix", "type": "web", "command": "https://www.netflix.com", "category": "Favoritos"},
        {"name": "Disney+", "type": "web", "command": "https://www.disneyplus.com", "category": "Streaming"},
        {"name": "Prime Video", "type": "web", "command": "https://www.primevideo.com", "category": "Streaming"},
        {"name": "Twitch", "type": "web", "command": "https://www.twitch.tv", "category": "Streaming"},
        {"name": "Terminal", "type": "command", "command": "x-terminal-emulator", "category": "Sistema"},
    ]
}


class AppRepository:
    def __init__(self, config_path: Path | None = None):
        self.config_path = config_path or Path.home() / ".config" / "tv_launcher" / "apps.json"
        self.config_path.parent.mkdir(parents=True, exist_ok=True)

    def load(self) -> list[AppTile]:
        apps: list[AppTile] = []
        apps.extend(self._load_manual_apps())
        apps.extend(self._load_flatpaks())
        apps.extend(self._load_waydroid_apps())

        # Ordenação estável e deduplicação por (tipo, comando).
        seen: set[tuple[str, str]] = set()
        unique: list[AppTile] = []
        for app in sorted(apps, key=lambda item: (item.category, item.name.lower())):
            key = (app.type, app.command)
            if key in seen:
                continue
            seen.add(key)
            unique.append(app)
        return unique

    def to_json(self, apps: list[AppTile]) -> list[dict[str, Any]]:
        """Converte apps para o JS, resolvendo o caminho do ícone customizado."""
        result: list[dict[str, Any]] = []
        for app in apps:
            data = asdict(app)
            data["icon"] = self._resolve_icon(data.get("icon", ""))
            result.append(data)
        return result

    def _resolve_icon(self, icon: str) -> str:
        if not icon:
            return ""
        if icon.startswith(("http://", "https://", "file://", "data:")):
            return icon

        path = Path(icon).expanduser()
        if not path.is_absolute():
            candidates = [
                self.config_path.parent / path,
                Path(__file__).resolve().parent.parent / "assets" / path,
            ]
            path = next((candidate for candidate in candidates if candidate.exists()), path)

        try:
            return path.resolve().as_uri() if path.exists() else ""
        except Exception:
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
                    )
                )
        except Exception as exc:
            print("[apps] erro ao ler config:", exc)
        return apps

    @staticmethod
    def _load_flatpaks() -> list[AppTile]:
        if not shutil.which("flatpak"):
            return []
        try:
            result = subprocess.run(
                ["flatpak", "list", "--app", "--columns=application,name"],
                capture_output=True,
                text=True,
                timeout=10,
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
                apps.append(AppTile(name, "flatpak", app_id, category="Flatpak"))
            return apps
        except Exception as exc:
            print("[apps] flatpak:", exc)
            return []

    @staticmethod
    def _parse_waydroid_output(output: str) -> list[AppTile]:
        """Interpreta a saída real do Waydroid.

        Exemplo:
            Name: Google Play Store
            packageName: com.android.vending
            categories:
                android.intent.category.LAUNCHER
        """
        apps: list[AppTile] = []
        name = ""
        package = ""

        def commit() -> None:
            nonlocal name, package
            if not package:
                return
            display_name = name.strip()
            if not display_name:
                display_name = package.split(".")[-1].replace("_", " ").title()
            apps.append(AppTile(display_name, "waydroid", package, category="Android"))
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
                # Se houver dois registros seguidos sem linha em branco,
                # o nome anterior ainda não teve pacote: descarta-o.
                if package:
                    name = ""
                package = line.split(":", 1)[1].strip()
            elif line.startswith("categories:"):
                continue

        commit()
        return apps

    @staticmethod
    def _load_waydroid_apps() -> list[AppTile]:
        if not shutil.which("waydroid"):
            return []
        try:
            result = subprocess.run(
                ["waydroid", "app", "list"],
                capture_output=True,
                text=True,
                timeout=12,
            )
            if result.returncode != 0:
                return []
            return AppRepository._parse_waydroid_output(result.stdout)
        except Exception as exc:
            print("[apps] waydroid:", exc)
            return []


def launch_app(app: AppTile) -> tuple[str, subprocess.Popen | None]:
    """Executa um AppTile. Retorna (mensagem, processo) para o status/fechamento."""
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
                ["waydroid", "status"], capture_output=True, text=True, timeout=8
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
