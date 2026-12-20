#!/usr/bin/env python3
"""StreamLite: casca PyQt6/QWebEngine + interface HTML/CSS/JS.
Otimizado para desempenho no Raspberry Pi 5.
"""

import os
import sys
from pathlib import Path

from PyQt6.QtCore import QUrl, Qt, pyqtSlot, QEvent
from PyQt6.QtGui import QKeyEvent
from PyQt6.QtWebChannel import QWebChannel
from PyQt6.QtWebEngineWidgets import QWebEngineView
from PyQt6.QtWebEngineCore import QWebEngineSettings, QWebEngineProfile
from PyQt6.QtWidgets import QApplication, QMainWindow, QStackedWidget

BASE_DIR = Path(__file__).resolve().parent.parent
STREAMLITE_DIR = BASE_DIR / "launcher" / "streamlite"
HTML_FILE = STREAMLITE_DIR / "launcher" / "index.html"

sys.path.insert(0, str(STREAMLITE_DIR / "backend"))
from bridge import LauncherBridge  # noqa: E402
from joystick import JoystickThread  # noqa: E402


def _apply_performance_flags():
    """Flags que reduzem uso de CPU/RAM no RPi5 sem quebrar a UI.

    GPU: o Chromium é deixado livre para usar aceleração por hardware
    (WebGL / canvas 2D / compositing) — com --disable-gpu-compositing
    o CPU fazia todo o trabalho e o vídeo engasgava. Se o driver da sua
    placa der problema, defina STREAMLITE_NO_GPU=1 para voltar ao modo
    somente-CPU sem editar código.
    """
    # Já costuma vir do start.sh, mas garantimos aqui também
    flags = os.environ.get("QTWEBENGINE_CHROMIUM_FLAGS", "")
    if os.environ.get("STREAMLITE_NO_GPU") == "1":
        extra = ["--disable-gpu", "--disable-gpu-compositing"]
    else:
        # Remove flag antiga que matava a aceleração, se vier do start.sh
        flags = " ".join(f for f in flags.split() if f != "--disable-gpu-compositing")
        extra = [
            "--enable-gpu-rasterization",
            "--enable-oop-rasterization",
        ]
    extra += [
        "--no-sandbox",
        "--disable-features=TranslateUI",
        "--disable-background-networking",
        "--disable-sync",
        "--metrics-recording-only",
        # NUNCA --mute-audio: silenciaria a TV inteira (YouTube, Plex...)
    ]
    for f in extra:
        if f not in flags.split():
            flags = (flags + " " + f).strip()
    os.environ["QTWEBENGINE_CHROMIUM_FLAGS"] = flags


class StreamLiteWindow(QMainWindow):
    def __init__(self):
        super().__init__()

        self.setWindowTitle("StreamLite")
        self.resize(1280, 720)
        self.setMinimumSize(960, 580)

        self.bridge = LauncherBridge()
        self.bridge.statusChanged.connect(self.set_status)
        self.bridge.commandFromWeb.connect(self.send_command)
        self.bridge.webAppRequested.connect(self.open_web_app)

        # Perfil compartilhado com cache em disco (mais rápido na 2ª abertura)
        profile = QWebEngineProfile.defaultProfile()
        profile.setHttpCacheType(QWebEngineProfile.HttpCacheType.DiskHttpCache)
        # Limite de cache: sem isso, vídeos/páginas acumulam disco sem parar
        try:
            profile.setCacheMaximumSize(256 * 1024 * 1024)  # 256 MiB
        except Exception:
            pass
        profile.setPersistentCookiesPolicy(
            QWebEngineProfile.PersistentCookiesPolicy.ForcePersistentCookies
        )

        self.browser = QWebEngineView()
        self.browser.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self._tune_webengine(self.browser)

        self.web_browser = QWebEngineView()
        self.web_browser.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self._tune_webengine(self.web_browser)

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

    def _tune_webengine(self, view: QWebEngineView):
        s = view.settings()
        s.setAttribute(QWebEngineSettings.WebAttribute.JavascriptEnabled, True)
        s.setAttribute(QWebEngineSettings.WebAttribute.LocalContentCanAccessRemoteUrls, True)
        s.setAttribute(QWebEngineSettings.WebAttribute.LocalContentCanAccessFileUrls, True)
        s.setAttribute(QWebEngineSettings.WebAttribute.PluginsEnabled, False)
        s.setAttribute(QWebEngineSettings.WebAttribute.ScrollAnimatorEnabled, False)
        # Acelera um pouco o carregamento de páginas de streaming
        s.setAttribute(QWebEngineSettings.WebAttribute.Accelerated2dCanvasEnabled, True)
        s.setAttribute(QWebEngineSettings.WebAttribute.WebGLEnabled, True)

    @pyqtSlot(bool)
    def page_loaded(self, success):
        if not success:
            print("Erro ao carregar:", HTML_FILE)
            return
        print("Interface StreamLite carregada.")
        self.browser.setFocus()
        # Joystick não depende dos apps: sobe junto com a interface,
        # mesmo se a descoberta de Flatpak/Waydroid demorar.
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

        if command == "enter_fullscreen":
            if not self.isFullScreen():
                self.showFullScreen()
            return

        if command == "exit_fullscreen":
            if self.isFullScreen():
                self.showNormal()
            return

        if command == "back" and self.bridge.app_is_open:
            is_web_app = (
                self.bridge.last_app is not None
                and self.bridge.last_app.type == "web"
            )
            self.bridge.closeLastApp()
            if is_web_app:
                self.stack.setCurrentWidget(self.browser)
                # stop() antes de about:blank: interrompe downloads/streams
                # em andamento e libera memória do WebEngine.
                try:
                    self.web_browser.page().stop()
                except Exception:
                    pass
                self.web_browser.setUrl(QUrl("about:blank"))
            self.showNormal()
            self.raise_()
            self.activateWindow()
            self.browser.setFocus()
            return

        # Quando um web app está aberto, direciona setas/confirm para ele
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
                press = QKeyEvent(QEvent.Type.KeyPress, key, Qt.KeyboardModifier.NoModifier)
                QApplication.sendEvent(self.web_browser, press)
                release = QKeyEvent(QEvent.Type.KeyRelease, key, Qt.KeyboardModifier.NoModifier)
                QApplication.sendEvent(self.web_browser, release)
            return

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
    _apply_performance_flags()
    app = QApplication(sys.argv)
    window = StreamLiteWindow()
    window.show()
    return sys.exit(app.exec())


if __name__ == "__main__":
    main()
