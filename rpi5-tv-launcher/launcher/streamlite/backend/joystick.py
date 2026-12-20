"""Joystick thread otimizado para baixo uso de CPU no RPi5.

Mudanças de performance:
- Sleep adaptativo (mais longo quando idle)
- Menos prints em produção
- Debounce mais agressivo no analógico

Fase 2 — navegação do sofá:
- Hot-plug: varre controles a cada loop quando nenhum está ativo;
  se o controle cair/dormir, reconecta sozinho sem reiniciar o app.
- Repetição por segurar: emite na hora ao pressionar, espera ~400 ms
  e depois repete a cada ~120 ms (sem rajada de cliques nem martelar).
"""

import pygame
import time
from PyQt6.QtCore import QThread, pyqtSignal

# Ritmo da repetição ao segurar o direcional/stick
REPEAT_INITIAL_DELAY = 0.40   # seg antes da primeira repetição
REPEAT_INTERVAL = 0.12        # seg entre repetições seguintes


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

    # -- helpers ---------------------------------------------------------
    @staticmethod
    def _try_connect():
        """Tenta abrir o primeiro controle disponível. None se não há."""
        try:
            pygame.joystick.init()
            if pygame.joystick.get_count() == 0:
                return None
            joystick = pygame.joystick.Joystick(0)
            joystick.init()
            print("Joystick conectado:", joystick.get_name())
            return joystick
        except Exception as exc:
            print("[joystick] falha ao conectar:", exc)
            return None

    @staticmethod
    def _read_direction(joystick):
        """Direção atual (hat primeiro, senão analógico). Lança pygame.error
        se o controle sumiu — o chamador trata como desconexão."""
        if joystick.get_numhats() > 0:
            hat_x, hat_y = joystick.get_hat(0)
            if hat_x == 1:
                return "right"
            if hat_x == -1:
                return "left"
            if hat_y == 1:
                return "up"
            if hat_y == -1:
                return "down"

        if joystick.get_numaxes() >= 2:
            x = joystick.get_axis(0)
            y = joystick.get_axis(1)
            # Threshold um pouco mais alto = menos jitter e menos eventos
            if abs(x) > 0.60 or abs(y) > 0.60:
                if abs(x) > abs(y):
                    return "right" if x > 0 else "left"
                return "down" if y > 0 else "up"
        return None

    # -- loop ------------------------------------------------------------
    def run(self):
        pygame.init()

        joystick = self._try_connect()
        if joystick is None:
            print("Nenhum controle conectado — aguardando hot-plug…")

        last_direction = None
        press_start = 0.0      # quando a direção atual começou
        last_emit = 0.0        # última vez que emitimos essa direção
        idle_loops = 0

        try:
            while self.running:
                pygame.event.pump()

                for event in pygame.event.get():
                    if event.type == pygame.JOYBUTTONDOWN:
                        command = self.BUTTON_ACTIONS.get(event.button)
                        if command and joystick is not None:
                            self.command.emit(command)
                            idle_loops = 0
                    elif event.type == getattr(pygame, "JOYDEVICEREMOVED", -1):
                        print("[joystick] controle removido — reconectando…")
                        joystick = None
                        last_direction = None

                if joystick is None:
                    # Sem controle: varre de novo e descansa um pouco mais.
                    joystick = self._try_connect()
                    if joystick is None:
                        time.sleep(0.2)
                    continue

                try:
                    direction = self._read_direction(joystick)
                except Exception as exc:
                    # Controle caiu no meio da leitura (dormiu / USB solto)
                    print("[joystick] leitura falhou, reconectando:", exc)
                    joystick = None
                    last_direction = None
                    time.sleep(0.2)
                    continue

                now = time.monotonic()

                if direction and direction != last_direction:
                    # Pressione nova direção: emite na hora
                    self.command.emit(direction)
                    last_direction = direction
                    press_start = now
                    last_emit = now
                    idle_loops = 0
                elif direction == last_direction and last_direction is not None:
                    # Segurando a mesma direção: repete após o delay inicial
                    if (now - press_start >= REPEAT_INITIAL_DELAY
                            and now - last_emit >= REPEAT_INTERVAL):
                        self.command.emit(direction)
                        last_emit = now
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
