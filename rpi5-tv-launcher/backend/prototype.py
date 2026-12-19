#!/usr/bin/env python3
"""StreamLite: casca PyQt6/QWebEngine + interface HTML/CSS/JS.

Substitui o antigo protótipo que apenas injetava comandos no JS. Agora há
uma ponte QWebChannel completa: o JS renderiza a UI e pede ao Python para
carregar e lançar aplicativos reais (apps.json, Flatpak, Waydroid, web...).
"""

import sys
from pathlib import Path

from PyQt6.QtCore import QUrl, Qt, pyqtSlot, QEvent
from PyQt6.QtGui import QKeyEvent
from PyQt6.QtWebChannel import QWebChannel
from PyQt6.QtWebEngineWidgets import QWebEngineView
from PyQt6.QtWidgets import QApplication, QMainWindow, QStackedWidget

BASE_DIR = Path(__file__).resolve().parent.parent
STREAMLITE_DIR = BASE_DIR / "launcher" / "streamlite"
HTML_FILE = STREAMLITE_DIR / "launcher" / "index.html"

sys.path.insert(0, str(STREAMLITE_DIR / "backend"))
from bridge import LauncherBridge  # noqa: E402
from joystick import JoystickThread  # noqa: E402


class StreamLiteWindow(QMainWindow):
    def __init__(self):
        super().__init__()

        self.setWindowTitle("StreamLite")
        self.resize(1280, 720)
        self._pre_fullscreen_geometry = None
        self._pre_fullscreen_was_maximized = False
        self.setMinimumSize(960, 580)

        self.bridge = LauncherBridge()
        self.bridge.statusChanged.connect(self.set_status)
        self.bridge.commandFromWeb.connect(self.send_command)
        self.bridge.webAppRequested.connect(self.open_web_app)

        # Tela inicial do StreamLite
        self.browser = QWebEngineView()
        self.browser.setFocusPolicy(Qt.FocusPolicy.StrongFocus)

        # Navegador interno dos serviços de streaming
        self.web_browser = QWebEngineView()
        self.web_browser.setFocusPolicy(Qt.FocusPolicy.StrongFocus)

        # Alternância entre as duas telas
        self.stack = QStackedWidget()
        self.stack.addWidget(self.browser)
        self.stack.addWidget(self.web_browser)

        self.setCentralWidget(self.stack)

        channel = QWebChannel(self.browser.page())
        self.browser.page().setWebChannel(channel)
        channel.registerObject("bridge", self.bridge)

        self.browser.loadFinished.connect(self.page_loaded)
        self.browser.setUrl(QUrl.fromLocalFile(str(HTML_FILE)))

        self.joystick = JoystickThread()
        self.joystick.command.connect(self.send_command)

    @pyqtSlot(bool)
    def page_loaded(self, success):
        if not success:
            print("Erro ao carregar:", HTML_FILE)
            return

        print("Interface StreamLite carregada.")
        self.browser.setFocus()
        if not self.joystick.isRunning():
            self.joystick.start()

    @pyqtSlot(str)
    def set_status(self, message):
        self.setWindowTitle(f"StreamLite — {message}")

    @pyqtSlot(str, str)
    def open_web_app(self, url, name):
        print(f"[WebApp] Abrindo {name}: {url}", flush=True)

        self.web_browser.setUrl(QUrl.fromUserInput(url))
        self.stack.setCurrentWidget(self.web_browser)
        self.web_browser.setFocus()


    @pyqtSlot(str)
    def send_command(self, command):
        import json

        # L2: entrar em tela cheia
        if command == "enter_fullscreen":
            if not self.isFullScreen():
                self.showFullScreen()
            return

        # R2: sair da tela cheia
        if command == "exit_fullscreen":
            if self.isFullScreen():
                self.showNormal()
            return

        # Voltar para a tela inicial
        if command == "back" and self.bridge.app_is_open:
            is_web_app = (
                self.bridge.last_app is not None
                and self.bridge.last_app.type == "web"
            )

            self.bridge.closeLastApp()

            if is_web_app:
                self.stack.setCurrentWidget(self.browser)
                self.web_browser.setUrl(QUrl("about:blank"))

            self.showNormal()
            self.raise_()
            self.activateWindow()
            self.browser.setFocus()
            return

        # Direcionar joystick para o serviço aberto
        if (
            self.bridge.app_is_open
            and self.bridge.last_app is not None
            and self.bridge.last_app.type == "web"
        ):
            key_map = {
                "up": Qt.Key.Key_Up,
                "down": Qt.Key.Key_Down,
                "left": Qt.Key.Key_Left,
                "right": Qt.Key.Key_Right,
                "confirm": Qt.Key.Key_Return,
            }

            key = key_map.get(command)

            if key is not None:
                press = QKeyEvent(
                    QEvent.Type.KeyPress,
                    key,
                    Qt.KeyboardModifier.NoModifier
                )
                QApplication.sendEvent(self.web_browser, press)

                release = QKeyEvent(
                    QEvent.Type.KeyRelease,
                    key,
                    Qt.KeyboardModifier.NoModifier
                )
                QApplication.sendEvent(self.web_browser, release)

            return

        # Demais comandos vão para o JavaScript
        script = (
            "if (typeof window.streamLiteCommand === 'function') "
            "window.streamLiteCommand(%s);" % json.dumps(command)
        )

        self.browser.page().runJavaScript(script)

        if command == "fullscreen":
            self.toggle_fullscreen()
        elif command == "reload":
            self.bridge.reload()

    @pyqtSlot()
    def toggle_fullscreen(self):
        if self.isFullScreen():
            self.showNormal()
        else:
            self.showFullScreen()

    def closeEvent(self, event):
        if self.joystick.isRunning():
            self.joystick.stop()
        super().closeEvent(event)


def main():
    app = QApplication(sys.argv)
    window = StreamLiteWindow()
    window.show()
    return sys.exit(app.exec())


if __name__ == "__main__":
    main()
