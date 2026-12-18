import pygame
import time
from PyQt6.QtCore import QThread, pyqtSignal


class JoystickThread(QThread):
    command = pyqtSignal(str)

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
        last_time = 0

        while self.running:
            pygame.event.pump()

            for event in pygame.event.get():
                if event.type == pygame.JOYBUTTONDOWN:
                    buttons = {
                        0: "confirm",
                        1: "back",
                        10: "settings",
                        11: "quickmenu",
                        6: "previous_category",
                        7: "next_category",
                    }

                    command = buttons.get(event.button)

                    if command:
                        self.command.emit(command)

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

            if direction is None:
                x = joystick.get_axis(0)
                y = joystick.get_axis(1)

                if abs(x) > 0.55 or abs(y) > 0.55:
                    if abs(x) > abs(y):
                        direction = "right" if x > 0 else "left"
                    else:
                        direction = "down" if y > 0 else "up"

            now = time.time()

            if direction:
                if direction != last_direction or now - last_time > 0.18:
                    self.command.emit(direction)
                    last_time = now
            else:
                last_direction = None

            if direction:
                last_direction = direction

            time.sleep(0.01)

        pygame.quit()

    def stop(self):
        self.running = False
        self.wait()
