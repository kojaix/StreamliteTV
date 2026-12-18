import sys
import json
from pathlib import Path

from PyQt6.QtCore import QUrl, Qt
from PyQt6.QtWidgets import QApplication, QMainWindow
from PyQt6.QtWebEngineWidgets import QWebEngineView

BASE_DIR = Path(__file__).resolve().parent.parent
STREAMLITE_DIR = BASE_DIR / "launcher" / "streamlite"
HTML_FILE = STREAMLITE_DIR / "launcher" / "index.html"

sys.path.insert(0, str(STREAMLITE_DIR / "backend"))
from joystick import JoystickThread


class StreamLitePrototype(QMainWindow):
    def __init__(self):
        super().__init__()

        self.setWindowTitle("StreamLite")
        self.resize(1280, 720)

        self.browser = QWebEngineView()
        self.setCentralWidget(self.browser)

        self.browser.setFocusPolicy(Qt.FocusPolicy.StrongFocus)

        self.page_ready = False

        self.joystick = JoystickThread()
        self.joystick.command.connect(self.send_command)

        self.browser.loadFinished.connect(self.page_loaded)
        self.browser.setUrl(QUrl.fromLocalFile(str(HTML_FILE)))

    def page_loaded(self, success):
        if not success:
            print("Erro ao carregar:", HTML_FILE)
            return

        print("Interface StreamLite carregada.")

        self.page_ready = True
        self.browser.setFocus()

        if not self.joystick.isRunning():
            self.joystick.start()

    def send_command(self, command):
        if not self.page_ready:
            return

        js_command = json.dumps(command)

        script = f"""
        if (typeof window.streamLiteCommand === "function") {{
            window.streamLiteCommand({js_command});
        }}
        """

        self.browser.page().runJavaScript(script)

    def closeEvent(self, event):
        self.page_ready = False

        if self.joystick.isRunning():
            self.joystick.stop()

        event.accept()


app = QApplication(sys.argv)

window = StreamLitePrototype()
window.show()

sys.exit(app.exec())
