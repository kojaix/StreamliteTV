"""Ponte QtWebChannel entre o JavaScript do launcher e o backend Python.
Otimizado: menos emissões desnecessárias e suporte a reordenação.
"""

from __future__ import annotations

import subprocess
from typing import Any

from PyQt6.QtCore import QObject, pyqtSignal, pyqtSlot

from apps import AppRepository, AppTile, launch_app


class LauncherBridge(QObject):
    """Objeto exposto ao frontend como window.bridge."""

    appsChanged = pyqtSignal(list, arguments=["apps"])
    statusChanged = pyqtSignal(str, arguments=["message"])
    categoryChanged = pyqtSignal(str, arguments=["category"])
    appLaunched = pyqtSignal(str, arguments=["name"])
    commandFromWeb = pyqtSignal(str, arguments=["command"])
    webAppRequested = pyqtSignal(str, str)

    def __init__(self, repository: AppRepository | None = None, parent=None):
        super().__init__(parent)
        self.repository = repository or AppRepository()
        self.apps: list[AppTile] = []
        self.last_app: AppTile | None = None
        self.last_proc: subprocess.Popen | None = None
        self.app_is_open = False

    @pyqtSlot()
    def ready(self) -> None:
        self.reload()

    @pyqtSlot()
    def reload(self) -> None:
        self.apps = self.repository.load(force=True)
        self.appsChanged.emit(self.repository.to_json(self.apps))
        self.statusChanged.emit(
            f"{len(self.apps)} apps • "
            f"{sum(1 for a in self.apps if a.type == 'flatpak')} Flatpak • "
            f"{sum(1 for a in self.apps if a.type == 'waydroid')} Android"
        )

    @pyqtSlot(int)
    def launch(self, index: int) -> None:
        if 0 <= index < len(self.apps):
            self._do_launch(self.apps[index])

    @pyqtSlot(str, str, str)
    def launchCommand(self, command: str, app_type: str = "", name: str = "") -> None:
        matches = [
            app
            for app in self.apps
            if app.command == command and (not app_type or app.type == app_type)
        ]
        if not matches and name:
            matches = [app for app in self.apps if app.name == name]

        if not matches:
            self.statusChanged.emit(f"App não encontrado: {name or command}")
            return

        self._do_launch(matches[0])

    def _do_launch(self, app: AppTile) -> None:
        if app.type == "web":
            self.last_app = app
            self.last_proc = None
            self.app_is_open = True
            self.webAppRequested.emit(app.command, app.name)
            self.appLaunched.emit(app.name)
            self.statusChanged.emit(f"Abrindo {app.name}…")
            return

        message, proc = launch_app(app)
        self.last_app = app
        self.last_proc = proc
        self.app_is_open = not message.startswith("Erro")
        self.appLaunched.emit(app.name)
        self.statusChanged.emit(message)

    @pyqtSlot()
    def closeLastApp(self) -> None:
        app = self.last_app
        proc = self.last_proc

        if proc is not None and proc.poll() is None:
            try:
                proc.terminate()
            except Exception:
                pass

        self.last_app = None
        self.last_proc = None
        self.app_is_open = False
        label = app.name if app else "app"
        self.statusChanged.emit(f"Voltando do {label}…")

    @pyqtSlot(str)
    def setCategory(self, category: str) -> None:
        self.categoryChanged.emit(category)

    @pyqtSlot(str)
    def notify(self, message: str) -> None:
        self.statusChanged.emit(message)

    @pyqtSlot(str)
    def webCommand(self, command: str) -> None:
        self.commandFromWeb.emit(command)

    @pyqtSlot(list)
    def saveOrder(self, ordered_apps: list) -> None:
        """Recebe a lista atual de apps (dicts) e persiste a ordem no apps.json."""
        try:
            self.repository.save_order(ordered_apps)
            self.statusChanged.emit("Ordem dos cards salva")
            # Recarrega para refletir a nova ordem
            self.apps = self.repository.load(force=True)
            self.appsChanged.emit(self.repository.to_json(self.apps))
        except Exception as exc:
            self.statusChanged.emit(f"Erro ao salvar ordem: {exc}")
