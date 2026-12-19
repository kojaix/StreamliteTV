"""Joystick thread otimizado para baixo uso de CPU no RPi5.

Mudanças de performance:
- Sleep adaptativo (mais longo quando idle)
- Menos prints em produção
- Debounce mais agressivo no analógico
"""

import pygame
import time
from PyQt6.QtCore import QThread, pyqtSignal


class JoystickThread(QThread):
    command = pyqtSignal(str)

    # Mapeamento comum (ShanWan / clones PS3 / muitos gamepads USB)
    # Layout estilo PlayStation:
    #   0 = X (Cross)     → abrir
    #   1 = O (Circle)    → voltar
    #   2 = □ (Square)    → reordenar
    #   3 = △ (Triangle)  → reordenar (alternativa)
    #  10 = Select        → reordenar
    #  11 = Start         → salvar ordem / menu rápido
    BUTTON_ACTIONS = {
        0: "confirm",             # X / Cross
        1: "back",                # O / Circle
        2: "reorder",             # □ / Square
        3: "reorder",             # △ / Triangle
        4: "previous_category",   # L1
        5: "next_category",       # R1
        6: "previous_category",   # L1 alternativo
        7: "next_category",       # R1 alternativo
        8: "enter_fullscreen",    # L2
        9: "exit_fullscreen",     # R2
        10: "reorder",            # Select
        11: "quickmenu",          # Start (salva ordem se estiver reordenando)
    }

    def __init__(self):
        super().__init__()
        self.running = True

    def run(self):
        pygame.init()
        pygame.joystick.init()

        if pygame.joystick.get_count() == 0:
            print("Nenhum controle conectado.")
            return

        joystick = pygame.joystick.Joystick(0)
        joystick.init()
        print("Joystick conectado:", joystick.get_name())

        last_direction = None
        last_time = 0.0
        idle_loops = 0

        try:
            while self.running:
                pygame.event.pump()

                for event in pygame.event.get():
                    if event.type == pygame.JOYBUTTONDOWN:
                        command = self.BUTTON_ACTIONS.get(event.button)
                        if command:
                            self.command.emit(command)
                            idle_loops = 0

                direction = None

                if joystick.get_numhats() > 0:
                    hat_x, hat_y = joystick.get_hat(0)
                    if hat_x == 1:
                        direction = "right"
                    elif hat_x == -1:
                        direction = "left"
                    elif hat_y == 1:
                        direction = "up"
                    elif hat_y == -1:
                        direction = "down"

                if direction is None and joystick.get_numaxes() >= 2:
                    x = joystick.get_axis(0)
                    y = joystick.get_axis(1)
                    # Threshold um pouco mais alto = menos jitter e menos eventos
                    if abs(x) > 0.60 or abs(y) > 0.60:
                        if abs(x) > abs(y):
                            direction = "right" if x > 0 else "left"
                        else:
                            direction = "down" if y > 0 else "up"

                now = time.monotonic()

                if direction:
                    # Debounce: 160ms entre movimentos repetidos
                    if direction != last_direction or now - last_time > 0.16:
                        self.command.emit(direction)
                        last_time = now
                        last_direction = direction
                        idle_loops = 0
                else:
                    last_direction = None
                    idle_loops += 1

                # Sleep adaptativo: mais longo quando o stick está parado
                if idle_loops > 30:
                    time.sleep(0.025)   # ~40 Hz quando idle
                else:
                    time.sleep(0.012)   # ~80 Hz quando ativo

        finally:
            pygame.quit()

    def stop(self):
        self.running = False
        self.wait(1500)
