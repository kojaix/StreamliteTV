"""Ponte QtWebChannel entre o JavaScript do launcher e o backend Python.
Otimizado: menos emissões desnecessárias e suporte a reordenação.
"""

from __future__ import annotations

import subprocess
import time
from typing import Any

from PyQt6.QtCore import QObject, QTimer, pyqtSignal, pyqtSlot

from apps import AppRepository, AppTile, launch_app


class LauncherBridge(QObject):
    """Objeto exposto ao frontend como window.bridge."""

    appsChanged = pyqtSignal(list, arguments=["apps"])
    statusChanged = pyqtSignal(str, arguments=["message"])
    categoryChanged = pyqtSignal(str, arguments=["category"])
    appLaunched = pyqtSignal(str, arguments=["name"])
    commandFromWeb = pyqtSignal(str, arguments=["command"])
    webAppRequested = pyqtSignal(str, str)
    settingsChanged = pyqtSignal(dict, arguments=["settings"])
    historyChanged = pyqtSignal(list, arguments=["history"])

    def __init__(self, repository: AppRepository | None = None, parent=None):
        super().__init__(parent)
        self.repository = repository or AppRepository()
        self.apps: list[AppTile] = []
        self.last_app: AppTile | None = None
        self.last_proc: subprocess.Popen | None = None
        self.app_is_open = False
        self._discovery_started = False
        # Histórico de WebApps abertos (mais recentes no fim), capado para
        # não crescer sem fim em sessões longas.
        self.web_history: list[dict] = []

    @pyqtSlot()
    def ready(self) -> None:
        # Partida não-bloqueante: só os apps manuais (sem subprocess)
        # para a tela aparecer na hora. Flatpak/Waydroid entram depois,
        # em segundo plano, sem travar o primeiro paint.
        self.apps = self.repository.load(manual_only=True, force=False)
        self.appsChanged.emit(self.repository.to_json(self.apps))
        self.settingsChanged.emit(self.repository.load_settings())
        self.statusChanged.emit(f"{len(self.apps)} apps…")
        if not self._discovery_started:
            self._discovery_started = True
            QTimer.singleShot(1200, self._refresh_discovered)

    def _refresh_discovered(self) -> None:
        try:
            self.reload()
        except Exception as exc:
            print("[bridge] erro na descoberta atrasada:", exc)

    @pyqtSlot()
    def reload(self) -> None:
        # Refresh EXPLÍCITO (tecla R / recarga manual): força a varredura.
        # Não usar no caminho normal de partida — ver ready().
        self.apps = self.repository.load(force=True)
        self.appsChanged.emit(self.repository.to_json(self.apps))
        self.statusChanged.emit(
            f"{len(self.apps)} apps • "
            f"{sum(1 for a in self.apps if a.type == 'flatpak')} Flatpak • "
            f"{sum(1 for a in self.apps if a.type == 'waydroid')} Android"
        )

    @pyqtSlot(int)
    def launch(self, index: int) -> None:
        # DEPRECADO: o índice é sobre a lista global e ignora o filtro de
        # categoria do frontend — abriria o app errado. O frontend usa
        # launchCommand(command, type, name), que casa por (tipo, command).
        # Mantido apenas por compatibilidade; não chamar de novo código.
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
            entry = {"name": app.name, "url": app.command}
            # Evita duplicar a mesma abertura seguida; cap de 20 entradas.
            if not self.web_history or self.web_history[-1] != entry:
                self.web_history.append(entry)
                del self.web_history[:-20]
                self.historyChanged.emit(list(self.web_history))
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
            # terminate() sozinho não garante nada: aguarda até 2,5s e
            # só então usa kill(). Evita processos órfãos comendo RAM.
            try:
                proc.terminate()
                deadline = time.monotonic() + 2.5
                while proc.poll() is None and time.monotonic() < deadline:
                    time.sleep(0.1)
                if proc.poll() is None:
                    proc.kill()
                    try:
                        proc.wait(timeout=1.0)
                    except Exception:
                        pass
            except Exception:
                pass

        # Fecha também a entrada do histórico (se for WebApp), para o
        # histórico refletir só o que ainda está aberto/recuperável.
        if app is not None and app.type == "web" and self.web_history:
            if self.web_history[-1] == {"name": app.name, "url": app.command}:
                self.web_history.pop()
                self.historyChanged.emit(list(self.web_history))
        self.last_app = None
        self.last_proc = None
        self.app_is_open = False
        label = app.name if app else "app"
        self.statusChanged.emit(f"Voltando do {label}…")

    # ---- Personalização (favoritos + categorias próprias) ----

    @pyqtSlot(result="QVariantMap")
    def getSettings(self):
        return self.repository.load_settings()

    @pyqtSlot(str, str)
    def toggleFavorite(self, command: str, app_type: str = "") -> None:
        try:
            favorites = self.repository.toggle_favorite(f"{app_type}|{command}")
        except Exception as exc:
            self.statusChanged.emit(f"Erro ao favoritar: {exc}")
            return
        self.settingsChanged.emit({**self.repository.load_settings(), "favorites": favorites})

    @pyqtSlot(str)
    def addCategory(self, name: str) -> None:
        try:
            cats = self.repository.add_category(name)
        except Exception as exc:
            self.statusChanged.emit(f"Erro ao criar categoria: {exc}")
            return
        self.settingsChanged.emit({**self.repository.load_settings(), "customCategories": cats})
        self.statusChanged.emit(f"Categoria '{name.strip()}' criada")

    @pyqtSlot(str)
    def removeCategory(self, name: str) -> None:
        try:
            cats = self.repository.remove_category(name)
        except Exception as exc:
            self.statusChanged.emit(f"Erro ao remover categoria: {exc}")
            return
        self.settingsChanged.emit({**self.repository.load_settings(), "customCategories": cats})
        self.statusChanged.emit(f"Categoria '{name}' removida")

    # ---- Histórico de WebApps (Fase 5) ----

    @pyqtSlot(result="QVariantList")
    def getHistory(self):
        return list(self.web_history)

    @pyqtSlot(int)
    def reopenHistory(self, index: int) -> None:
        """Reabre um WebApp pelo índice do histórico (mesma regra de
        casamento exato por tipo+URL de launchCommand)."""
        if not 0 <= index < len(self.web_history):
            self.statusChanged.emit("Entrada de histórico inválida.")
            return
        entry = self.web_history[index]
        matches = [a for a in self.apps if a.type == "web" and a.command == entry["url"]]
        if not matches:
            self.statusChanged.emit(f"App do histórico não encontrado: {entry['name']}")
            return
        self._do_launch(matches[0])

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
        """Recebe a lista COMPLETA de apps (dicts) e persiste a ordem.
        Apps manuais vão ao apps.json; Flatpak/Waydroid, aos overrides."""
        try:
            self.repository.save_order(ordered_apps)
            self.statusChanged.emit("Ordem dos cards salva")
            # Recarrega apenas do cache: save_order já gravou os dados.
            self.apps = self.repository.load(force=False)
            self.appsChanged.emit(self.repository.to_json(self.apps))
        except Exception as exc:
            self.statusChanged.emit(f"Erro ao salvar ordem: {exc}")
