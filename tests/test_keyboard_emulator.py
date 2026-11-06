"""
Pruebas unitarias para KeyboardEmulator (cooldown y despacho de eventos).
Usan un teclado falso para no enviar teclas reales a la ventana activa.
"""

import time
from src.acciones.keyboard_emulator import KeyboardEmulator


class TecladoFalso:
    def __init__(self):
        self.teclas = []

    def tecla_derecha(self):
        self.teclas.append("DERECHA")

    def tecla_izquierda(self):
        self.teclas.append("IZQUIERDA")


def test_keyboard_emulator_cooldown():
    """Valida que el emulador respete el período de enfriamiento (cooldown)."""
    dispatched = []

    def on_action(action):
        dispatched.append(action)

    emu = KeyboardEmulator(cooldown_seconds=0.2, on_action_callback=on_action, keyboard=TecladoFalso())

    # Primer disparo: debe ser exitoso
    ok1 = emu.next_slide()
    assert ok1 is True
    assert len(dispatched) == 1

    # Disparo inmediato (sin esperar 0.2s): debe ser ignorado
    ok2 = emu.next_slide()
    assert ok2 is False
    assert len(dispatched) == 1

    # Esperar que expire el cooldown
    time.sleep(0.25)
    ok3 = emu.previous_slide()
    assert ok3 is True
    assert len(dispatched) == 2
    assert dispatched[1] == "PREV_SLIDE"


def test_ejecutar_acciones_maquina_estados():
    """T1.3.1: las acciones de la máquina de estados se traducen a flechas."""
    teclado = TecladoFalso()
    emu = KeyboardEmulator(cooldown_seconds=0.0, keyboard=teclado)

    assert emu.ejecutar("BARRIDO_DERECHA") is True
    assert emu.ejecutar("BARRIDO_IZQUIERDA") is True
    assert emu.ejecutar(None) is False
    assert emu.ejecutar("PUNTERO") is False
    assert teclado.teclas == ["DERECHA", "IZQUIERDA"]
