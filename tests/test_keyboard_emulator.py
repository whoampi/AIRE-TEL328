"""
Pruebas unitarias para KeyboardEmulator (cooldown y despacho de eventos).
"""

import time
from src.acciones.keyboard_emulator import KeyboardEmulator


def test_keyboard_emulator_cooldown():
    """Valida que el emulador respete el período de enfriamiento (cooldown)."""
    dispatched = []

    def on_action(action):
        dispatched.append(action)

    emu = KeyboardEmulator(cooldown_seconds=0.2, on_action_callback=on_action)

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
