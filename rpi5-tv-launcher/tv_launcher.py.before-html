#!/usr/bin/env python3
"""
Raspberry Pi 5 - Streaming TV Launcher (PyQt6)
Dark + Sidebar + Rounded Cards + Flatpak + Waydroid + Web + Gamepad + HDMI-CEC
"""

import sys
import os
import json
import time
import shutil
import subprocess
from pathlib import Path
from typing import List

from PyQt6.QtCore import Qt, QThread, pyqtSignal
from PyQt6.QtGui import QColor, QPainter, QFont, QPixmap
from PyQt6.QtWidgets import (
    QApplication, QMainWindow, QWidget, QHBoxLayout, QVBoxLayout,
    QLabel, QLineEdit, QScrollArea, QGridLayout, QFrame, QPushButton,
    QMessageBox
)

try:
    import pygame
    HAS_PYGAME = True
except ImportError:
    HAS_PYGAME = False


MENU_TABS = [
    ("Favoritos", "★"),
    ("Flatpak", "📦"),
    ("Web App", "🌐"),
    ("Android", "🤖"),
    ("Todos", "⊞"),
    ("Sistema", "⚙"),
    ("Streaming", "▶"),
    ("Outros", "▦"),
]

GRID_COLS = 4


class AppTile:
    def __init__(self, name: str, app_type: str, command: str,
                 icon: str = "", category: str = "Outros"):
        self.name = name
        self.app_type = app_type
        self.command = command
        self.icon = icon
        self.category = category


def make_badge_pixmap(app: AppTile, size: int = 72) -> QPixmap:
    if app.icon and Path(app.icon).exists():
        pm = QPixmap(app.icon)
        if not pm.isNull():
            return pm.scaled(
                size, size,
                Qt.AspectRatioMode.KeepAspectRatioByExpanding,
                Qt.TransformationMode.SmoothTransformation
            )

    colors = {
        "flatpak": QColor("#2563eb"),
        "waydroid": QColor("#7c3aed"),
        "appimage": QColor("#16a34a"),
        "web": QColor("#4f46e5"),
        "command": QColor("#d97706"),
    }
    bg = colors.get(app.app_type, QColor("#4f46e5"))

    pm = QPixmap(size, size)
    pm.fill(Qt.GlobalColor.transparent)

    painter = QPainter(pm)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    painter.setBrush(bg)
    painter.setPen(Qt.PenStyle.NoPen)
    painter.drawRoundedRect(0, 0, size, size, 18, 18)

    painter.setPen(QColor("#ffffff"))
    font = QFont("Sans", int(size * 0.38), QFont.Weight.Bold)
    painter.setFont(font)
    letter = (app.name[:1] or "?").upper()
    painter.drawText(pm.rect(), Qt.AlignmentFlag.AlignCenter, letter)
    painter.end()
    return pm


class CardWidget(QFrame):
    clicked = pyqtSignal(int)

    def __init__(self, app: AppTile, index: int, parent=None):
        super().__init__(parent)
        self.app = app
        self.index = index
        self.selected = False

        self.setFixedSize(228, 188)
        self.setCursor(Qt.CursorShape.PointingHandCursor)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(14, 18, 14, 14)
        layout.setSpacing(6)
        layout.setAlignment(Qt.AlignmentFlag.AlignCenter)

        self.icon_lbl = QLabel()
        self.icon_lbl.setFixedSize(72, 72)
        self.icon_lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.icon_lbl.setPixmap(make_badge_pixmap(app, 72))

        short_name = app.name if len(app.name) <= 18 else app.name[:17] + "…"
        self.name_lbl = QLabel(short_name)
        self.name_lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.name_lbl.setWordWrap(True)
        self.name_lbl.setFont(QFont("Sans", 12, QFont.Weight.Bold))

        self.type_lbl = QLabel(app.app_type.upper())
        self.type_lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.type_lbl.setFont(QFont("Sans", 9, QFont.Weight.Bold))

        layout.addWidget(self.icon_lbl, alignment=Qt.AlignmentFlag.AlignHCenter)
        layout.addWidget(self.name_lbl)
        layout.addWidget(self.type_lbl)

        self.apply_style(hover=False)

    def set_selected(self, selected: bool):
        self.selected = selected
        self.apply_style(hover=False)

    def apply_style(self, hover: bool):
        if self.selected:
            bg = "#16263d"
            border = "#38bdf8"
            width = 3
            name_color = "#ffffff"
            type_color = "#93c5fd"
        elif hover:
            bg = "#1b2230"
            border = "#3b82f6"
            width = 2
            name_color = "#f8fafc"
            type_color = "#94a3b8"
        else:
            bg = "#141923"
            border = "#232a3b"
            width = 2
            name_color = "#f1f5f9"
            type_color = "#94a3b8"

        self.setStyleSheet(f"""
            CardWidget {{
                background-color: {bg};
                border: {width}px solid {border};
                border-radius: 18px;
            }}
            QLabel {{
                background-color: transparent;
                border: none;
            }}
        """)
        self.name_lbl.setStyleSheet(f"color: {name_color};")
        self.type_lbl.setStyleSheet(f"color: {type_color};")

    def enterEvent(self, event):
        if not self.selected:
            self.apply_style(hover=True)
        super().enterEvent(event)

    def leaveEvent(self, event):
        if not self.selected:
            self.apply_style(hover=False)
        super().leaveEvent(event)

    def mousePressEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            self.clicked.emit(self.index)
        super().mousePressEvent(event)


class GamepadThread(QThread):
    move_signal = pyqtSignal(int)
    launch_signal = pyqtSignal()
    back_signal = pyqtSignal()
    fullscreen_signal = pyqtSignal()
    reload_signal = pyqtSignal()
    settings_signal = pyqtSignal()
    quick_menu_signal = pyqtSignal()
    category_signal = pyqtSignal(int)
    status_signal = pyqtSignal(bool)

    def __init__(self, cols: int):
        super().__init__()
        self.cols = cols
        self.running = True

    def run(self):
        if not HAS_PYGAME:
            self.status_signal.emit(False)
            return

        try:
            pygame.init()
            pygame.joystick.init()

            if pygame.joystick.get_count() == 0:
                self.status_signal.emit(False)
                return

            joy = pygame.joystick.Joystick(0)
            joy.init()
            self.status_signal.emit(True)

            deadzone = 0.55
            last_direction = 0
            last_move_time = 0.0
            repeat_delay = 0.28
            repeat_interval = 0.16

            while self.running:
                events = pygame.event.get()

                for event in events:
                    if event.type == pygame.JOYBUTTONDOWN:
                        btn = event.button

                        if btn == 0:
                            self.launch_signal.emit()
                        elif btn == 1:
                            self.back_signal.emit()
                        elif btn == 10:
                            self.settings_signal.emit()
                        elif btn == 11:
                            self.quick_menu_signal.emit()
                        elif btn == 6:
                            self.category_signal.emit(-1)
                        elif btn == 7:
                            self.category_signal.emit(1)

                try:
                    hx, hy = joy.get_hat(0)
                    x = joy.get_axis(0)
                    y = joy.get_axis(1)
                except Exception:
                    hx = hy = 0
                    x = y = 0.0

                direction = 0

                # O D-pad tem prioridade sobre o analógico.
                if hx < 0:
                    direction = -1
                elif hx > 0:
                    direction = 1
                elif hy > 0:
                    direction = -self.cols
                elif hy < 0:
                    direction = self.cols
                elif abs(x) > deadzone or abs(y) > deadzone:
                    if abs(x) >= abs(y):
                        direction = -1 if x < 0 else 1
                    else:
                        direction = -self.cols if y < 0 else self.cols

                now = time.monotonic()

                if direction == 0:
                    last_direction = 0
                elif direction != last_direction:
                    self.move_signal.emit(direction)
                    last_direction = direction
                    last_move_time = now
                elif now - last_move_time >= repeat_interval:
                    self.move_signal.emit(direction)
                    last_move_time = now

                time.sleep(0.02)

        except Exception as exc:
            print("Erro no joystick:", exc)

        finally:
            self.status_signal.emit(False)
            try:
                pygame.quit()
            except Exception:
                pass

    def stop(self):
        self.running = False
        self.wait(1000)


class CecThread(QThread):
    move_signal = pyqtSignal(int)
    launch_signal = pyqtSignal()
    back_signal = pyqtSignal()
    fullscreen_signal = pyqtSignal()
    status_signal = pyqtSignal(bool)

    def __init__(self, cols: int):
        super().__init__()
        self.cols = cols
        self.running = True
        self.proc = None

    def run(self):
        if not shutil.which("cec-client"):
            self.status_signal.emit(False)
            return
        try:
            self.proc = subprocess.Popen(
                ["cec-client", "-t", "p", "-m"],
                stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                text=True, bufsize=1
            )
            self.status_signal.emit(True)
            for line in self.proc.stdout:
                if not self.running:
                    break
                low = line.lower()
                if "key pressed: up" in low or "key pressed: 01" in low:
                    self.move_signal.emit(-self.cols)
                elif "key pressed: down" in low or "key pressed: 02" in low:
                    self.move_signal.emit(self.cols)
                elif "key pressed: left" in low or "key pressed: 03" in low:
                    self.move_signal.emit(-1)
                elif "key pressed: right" in low or "key pressed: 04" in low:
                    self.move_signal.emit(1)
                elif "key pressed: select" in low or "key pressed: 00" in low or "key pressed: ok" in low or "key pressed: play" in low:
                    self.launch_signal.emit()
                elif "key pressed: exit" in low or "key pressed: 0d" in low or "key pressed: return" in low or "key pressed: stop" in low:
                    self.back_signal.emit()
                elif "key pressed: root menu" in low or "key pressed: setup menu" in low:
                    self.fullscreen_signal.emit()
        except Exception:
            pass
        finally:
            self.status_signal.emit(False)
            if self.proc and self.proc.poll() is None:
                self.proc.terminate()

    def stop(self):
        self.running = False
        if self.proc and self.proc.poll() is None:
            self.proc.terminate()
        self.wait(1000)


class TVLauncherWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("RPi5 Streaming TV")
        self.resize(1280, 720)
        self.setMinimumSize(960, 580)

        self.apps: List[AppTile] = []
        self.filtered_apps: List[AppTile] = []
        self.cards: List[CardWidget] = []
        self.tab_buttons = {}
        self.selected_index = 0
        self.current_category = "Favoritos"
        self.gamepad_active = False
        self.cec_active = False

        self.config_path = Path.home() / ".config" / "tv_launcher" / "apps.json"
        self.config_path.parent.mkdir(parents=True, exist_ok=True)

        self.setup_ui()
        self.load_apps()
        self.start_inputs()

    def setup_ui(self):
        self.setStyleSheet("""
            QMainWindow {
                background-color: #090b10;
            }
            QScrollArea {
                background-color: #090b10;
                border: none;
            }
            QScrollBar:vertical {
                background: #0e1118;
                width: 8px;
                border-radius: 4px;
            }
            QScrollBar::handle:vertical {
                background: #283248;
                border-radius: 4px;
            }
        """)

        central = QWidget()
        self.setCentralWidget(central)
        root_layout = QHBoxLayout(central)
        root_layout.setContentsMargins(0, 0, 0, 0)
        root_layout.setSpacing(0)

        sidebar = QFrame()
        sidebar.setFixedWidth(232)
        sidebar.setStyleSheet("""
            QFrame {
                background-color: #0e1118;
                border-right: 1px solid #1b2232;
            }
        """)
        side_layout = QVBoxLayout(sidebar)
        side_layout.setContentsMargins(14, 24, 14, 18)
        side_layout.setSpacing(4)

        brand_title = QLabel("◈ STREAMING TV")
        brand_title.setFont(QFont("Sans", 13, QFont.Weight.Bold))
        brand_title.setStyleSheet("color: #ffffff; border: none;")

        brand_sub = QLabel("Biblioteca / Apps")
        brand_sub.setFont(QFont("Sans", 9))
        brand_sub.setStyleSheet("color: #94a3b8; border: none; margin-bottom: 14px;")

        side_layout.addWidget(brand_title)
        side_layout.addWidget(brand_sub)

        for name, icon_char in MENU_TABS:
            btn = QPushButton(f"  {icon_char}   {name}")
            btn.setCheckable(True)
            btn.setCursor(Qt.CursorShape.PointingHandCursor)
            btn.setFont(QFont("Sans", 11, QFont.Weight.Bold))
            btn.setFixedHeight(42)
            btn.clicked.connect(lambda checked, cat=name: self.select_category(cat))
            side_layout.addWidget(btn)
            self.tab_buttons[name] = btn

        side_layout.addStretch()
        self.update_sidebar_buttons()

        main_panel = QWidget()
        main_layout = QVBoxLayout(main_panel)
        main_layout.setContentsMargins(24, 20, 24, 14)
        main_layout.setSpacing(12)

        top_bar = QHBoxLayout()
        self.section_label = QLabel(self.current_category)
        self.section_label.setFont(QFont("Sans", 20, QFont.Weight.Bold))
        self.section_label.setStyleSheet("color: #ffffff;")

        self.status_label = QLabel("")
        self.status_label.setFont(QFont("Sans", 10))
        self.status_label.setStyleSheet("color: #94a3b8;")

        top_bar.addWidget(self.section_label)
        top_bar.addStretch()
        top_bar.addWidget(self.status_label)
        main_layout.addLayout(top_bar)

        self.search_input = QLineEdit()
        self.search_input.setPlaceholderText("🔍  Buscar app...")
        self.search_input.setFont(QFont("Sans", 11))
        self.search_input.setStyleSheet("""
            QLineEdit {
                background-color: #121722;
                color: #f1f5f9;
                border: 1px solid #232a3b;
                border-radius: 10px;
                padding: 8px 12px;
            }
            QLineEdit:focus {
                border: 1px solid #38bdf8;
            }
        """)
        self.search_input.textChanged.connect(self.apply_filter)
        main_layout.addWidget(self.search_input)

        self.scroll_area = QScrollArea()
        self.scroll_area.setWidgetResizable(True)
        self.grid_host = QWidget()
        self.grid_host.setStyleSheet("background-color: #090b10;")
        self.grid_layout = QGridLayout(self.grid_host)
        self.grid_layout.setContentsMargins(4, 4, 4, 12)
        self.grid_layout.setHorizontalSpacing(14)
        self.grid_layout.setVerticalSpacing(14)
        self.scroll_area.setWidget(self.grid_host)
        main_layout.addWidget(self.scroll_area)

        footer = QLabel(
            "Gamepad / Controle TV  •  Setas  •  Enter/A Abrir  •  Esc/B Voltar  •  F Tela cheia  •  R Recarregar"
        )
        footer.setFont(QFont("Sans", 9))
        footer.setStyleSheet("color: #64748b;")
        main_layout.addWidget(footer)

        root_layout.addWidget(sidebar)
        root_layout.addWidget(main_panel, 1)

    def update_sidebar_buttons(self):
        for cat, btn in self.tab_buttons.items():
            active = (cat == self.current_category)
            btn.setChecked(active)
            if active:
                btn.setStyleSheet("""
                    QPushButton {
                        background-color: #e2e8f0;
                        color: #090b10;
                        border: none;
                        border-radius: 10px;
                        text-align: left;
                        padding-left: 8px;
                    }
                """)
            else:
                btn.setStyleSheet("""
                    QPushButton {
                        background-color: transparent;
                        color: #94a3b8;
                        border: none;
                        border-radius: 10px;
                        text-align: left;
                        padding-left: 8px;
                    }
                    QPushButton:hover {
                        background-color: #161c28;
                        color: #ffffff;
                    }
                """)

    def select_category(self, category: str):
        self.current_category = category
        self.section_label.setText(category)
        self.update_sidebar_buttons()
        self.apply_filter()

    def load_apps(self):
        self.apps.clear()
        self.load_manual_apps()
        self.load_flatpaks()
        self.load_waydroid_apps()
        self.apps.sort(key=lambda a: (a.category, a.name.lower()))
        self.apply_filter()

    def load_manual_apps(self):
        if not self.config_path.exists():
            default = {"apps": [
                {"name": "YouTube", "type": "web", "command": "https://youtube.com/tv", "category": "Favoritos"},
                {"name": "Netflix", "type": "web", "command": "https://www.netflix.com", "category": "Favoritos"},
                {"name": "Twitch", "type": "web", "command": "https://www.twitch.tv", "category": "Streaming"},
                {"name": "Disney+", "type": "web", "command": "https://www.disneyplus.com", "category": "Streaming"},
                {"name": "Terminal", "type": "command", "command": "x-terminal-emulator", "category": "Sistema"},
            ]}
            self.config_path.write_text(json.dumps(default, indent=2, ensure_ascii=False), encoding="utf-8")

        try:
            data = json.loads(self.config_path.read_text(encoding="utf-8"))
            for item in data.get("apps", []):
                self.apps.append(AppTile(
                    name=item.get("name", "Sem nome"),
                    app_type=item.get("type", "command"),
                    command=item.get("command", ""),
                    icon=item.get("icon", ""),
                    category=item.get("category", "Favoritos")
                ))
        except Exception as e:
            print("Erro config:", e)

    def load_flatpaks(self):
        if not shutil.which("flatpak"):
            return
        try:
            r = subprocess.run(
                ["flatpak", "list", "--app", "--columns=application,name"],
                capture_output=True, text=True, timeout=10
            )
            if r.returncode != 0:
                return
            for line in r.stdout.strip().splitlines():
                parts = line.split("	")
                app_id = parts[0].strip()
                name = parts[1].strip() if len(parts) > 1 else app_id.split(".")[-1]
                if any(a.command == app_id and a.app_type == "flatpak" for a in self.apps):
                    continue
                self.apps.append(AppTile(name, "flatpak", app_id, category="Flatpak"))
        except Exception as e:
            print("Flatpak:", e)

    def load_waydroid_apps(self):
        if not shutil.which("waydroid"):
            return
        try:
            r = subprocess.run(["waydroid", "app", "list"], capture_output=True, text=True, timeout=12)
            if r.returncode != 0:
                return
            for line in r.stdout.strip().splitlines():
                line = line.strip()
                if not line or "Name" in line or "----" in line:
                    continue
                if ":" in line:
                    package = line.split(":", 1)[1].strip()
                    name = package.split(".")[-1].replace("_", " ").title()
                else:
                    package = line
                    name = line.split(".")[-1].replace("_", " ").title()
                if any(a.command == package and a.app_type == "waydroid" for a in self.apps):
                    continue
                self.apps.append(AppTile(name, "waydroid", package, category="Android"))
        except Exception as e:
            print("Waydroid:", e)

    def apply_filter(self):
        q = self.search_input.text().strip().lower()
        cat = self.current_category

        if cat == "Todos":
            base = self.apps
        elif cat == "Web App":
            base = [a for a in self.apps if a.app_type == "web" or a.category == "Web App"]
        elif cat == "Android":
            base = [a for a in self.apps if a.app_type == "waydroid" or a.category == "Android"]
        elif cat == "Flatpak":
            base = [a for a in self.apps if a.app_type == "flatpak" or a.category == "Flatpak"]
        else:
            base = [a for a in self.apps if a.category == cat]

        self.filtered_apps = (
            [a for a in base if q in a.name.lower() or q in a.app_type.lower()]
            if q else base
        )
        self.selected_index = 0
        self.render_grid()

    def render_grid(self):
        while self.grid_layout.count():
            item = self.grid_layout.takeAt(0)
            if item.widget():
                item.widget().deleteLater()
        self.cards.clear()

        if not self.filtered_apps:
            empty = QLabel("Nenhum app encontrado nesta categoria.")
            empty.setFont(QFont("Sans", 13))
            empty.setStyleSheet("color: #94a3b8;")
            self.grid_layout.addWidget(empty, 0, 0)
            self.update_status()
            return

        for i, app in enumerate(self.filtered_apps):
            r, c = divmod(i, GRID_COLS)
            card = CardWidget(app, i)
            card.clicked.connect(self.select_and_launch)
            self.grid_layout.addWidget(card, r, c)
            self.cards.append(card)

        self.highlight_selected()
        self.update_status()

    def highlight_selected(self):
        for i, card in enumerate(self.cards):
            card.set_selected(i == self.selected_index)
        if self.cards and 0 <= self.selected_index < len(self.cards):
            self.scroll_area.ensureWidgetVisible(self.cards[self.selected_index])

    def move_selection(self, delta: int):
        if not self.filtered_apps:
            return
        self.selected_index = (self.selected_index + delta) % len(self.filtered_apps)
        self.highlight_selected()

    def select_and_launch(self, index: int):
        self.selected_index = index
        self.highlight_selected()
        self.launch_selected()

    def launch_selected(self):
        if not self.filtered_apps:
            return
        app = self.filtered_apps[self.selected_index]
        self.status_label.setText(f"Abrindo {app.name}…")
        try:
            if app.app_type == "flatpak":
                subprocess.Popen(["flatpak", "run", app.command],
                                 stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            elif app.app_type == "waydroid":
                st = subprocess.run(["waydroid", "status"], capture_output=True, text=True)
                if "RUNNING" not in st.stdout.upper():
                    subprocess.Popen(["waydroid", "session", "start"],
                                     stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
                    subprocess.Popen(["waydroid", "app", "launch", app.command],
                                     stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
                else:
                    subprocess.Popen(["waydroid", "app", "launch", app.command],
                                     stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            elif app.app_type == "appimage":
                path = Path(app.command).expanduser()
                if path.exists():
                    os.chmod(path, 0o755)
                    subprocess.Popen([str(path)], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
                else:
                    QMessageBox.critical(self, "Erro", f"Não encontrado:\n{path}")
            elif app.app_type == "web":
                if not shutil.which("xdg-open"):
                    raise RuntimeError("xdg-open não está instalado.")

                subprocess.Popen(
                    ["xdg-open", app.command],
                    stdout=subprocess.DEVNULL,
                    stderr=subprocess.DEVNULL,
                    start_new_session=True
                )
            elif app.app_type == "command":
                subprocess.Popen(app.command, shell=True,
                                 stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        except Exception as e:
            QMessageBox.critical(self, "Erro", str(e))
        finally:
            self.update_status()

    def toggle_fullscreen(self):
        if self.isFullScreen():
            self.showNormal()
        else:
            self.showFullScreen()

    def reload_apps(self):
        self.status_label.setText("Recarregando…")
        self.load_apps()

    def on_back(self):
        if self.search_input.hasFocus():
            self.search_input.clear()
            self.setFocus()
        elif self.isFullScreen():
            self.showNormal()
        else:
            self.close()

    def keyPressEvent(self, event):
        key = event.key()
        if key == Qt.Key.Key_Left and not self.search_input.hasFocus():
            self.move_selection(-1)
        elif key == Qt.Key.Key_Right and not self.search_input.hasFocus():
            self.move_selection(1)
        elif key == Qt.Key.Key_Up and not self.search_input.hasFocus():
            self.move_selection(-GRID_COLS)
        elif key == Qt.Key.Key_Down and not self.search_input.hasFocus():
            self.move_selection(GRID_COLS)
        elif key in (Qt.Key.Key_Return, Qt.Key.Key_Enter, Qt.Key.Key_Space) and not self.search_input.hasFocus():
            self.launch_selected()
        elif key == Qt.Key.Key_F and not self.search_input.hasFocus():
            self.toggle_fullscreen()
        elif key == Qt.Key.Key_R and not self.search_input.hasFocus():
            self.reload_apps()
        elif key == Qt.Key.Key_Escape:
            self.on_back()
        else:
            super().keyPressEvent(event)

    def cycle_category(self, direction):
        categories = [name for name, _ in MENU_TABS]

        if not categories:
            return

        try:
            current = categories.index(self.current_category)
        except ValueError:
            current = 0

        next_index = (current + direction) % len(categories)
        self.select_category(categories[next_index])

    def start_inputs(self):
        self.gp_thread = GamepadThread(GRID_COLS)
        self.gp_thread.move_signal.connect(self.move_selection)
        self.gp_thread.launch_signal.connect(self.launch_selected)
        self.gp_thread.back_signal.connect(self.on_back)
        self.gp_thread.category_signal.connect(self.cycle_category)
        self.gp_thread.fullscreen_signal.connect(self.toggle_fullscreen)
        self.gp_thread.reload_signal.connect(self.reload_apps)
        self.gp_thread.status_signal.connect(self.set_gp_status)
        self.gp_thread.start()

        self.cec_thread = CecThread(GRID_COLS)
        self.cec_thread.move_signal.connect(self.move_selection)
        self.cec_thread.launch_signal.connect(self.launch_selected)
        self.cec_thread.back_signal.connect(self.on_back)
        self.cec_thread.fullscreen_signal.connect(self.toggle_fullscreen)
        self.cec_thread.status_signal.connect(self.set_cec_status)
        self.cec_thread.start()

    def set_gp_status(self, active: bool):
        self.gamepad_active = active
        self.update_status()

    def set_cec_status(self, active: bool):
        self.cec_active = active
        self.update_status()

    def update_status(self):
        flat = sum(1 for a in self.apps if a.app_type == "flatpak")
        way = sum(1 for a in self.apps if a.app_type == "waydroid")
        gp = "  🎮" if self.gamepad_active else ""
        cec = "  📺" if self.cec_active else ""
        self.status_label.setText(
            f"{len(self.apps)} apps  •  {flat} Flatpak  •  {way} Android{gp}{cec}"
        )

    def closeEvent(self, event):
        if hasattr(self, "gp_thread"):
            self.gp_thread.stop()
        if hasattr(self, "cec_thread"):
            self.cec_thread.stop()
        super().closeEvent(event)


if __name__ == "__main__":
    app = QApplication(sys.argv)
    win = TVLauncherWindow()
    win.show()
    sys.exit(app.exec())
