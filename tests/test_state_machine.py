"""
Pruebas unitarias para GestureStateMachine (histéresis y estabilidad de control).
"""

from src.gestos.gesture_recognizer import GestureResult
from src.gestos.state_machine import GestureStateMachine


def test_state_machine_pointer_hysteresis():
    """Valida que se requieran al menos 2 frames para activar PUNTERO (evita parpadeo)."""
    actions = []

    def on_action(action, params):
        actions.append((action, params))

    sm = GestureStateMachine(pointer_enter_frames=2, pointer_exit_frames=2, on_action=on_action)

    assert sm.current_state == "REPOSO"

    # Frame 1 con puntero: aún no debe cambiar a PUNTERO
    res_pointer = GestureResult(
        posture="PUNTERO",
        pointer_tip_px=(200, 300),
        dynamic_gesture=None,
        confidence=0.9,
    )
    sm.update(res_pointer)
    assert sm.current_state == "REPOSO"

    # Frame 2 con puntero: ahora sí se consolida la transición
    sm.update(res_pointer)
    assert sm.current_state == "PUNTERO"
    assert len(actions) == 1
    assert actions[0][0] == "UPDATE_POINTER"

    # Frame 3 con reposo: se requieren 2 frames para salir
    res_repose = GestureResult(
        posture="REPOSO",
        pointer_tip_px=None,
        dynamic_gesture=None,
        confidence=0.9,
    )
    sm.update(res_repose)
    assert sm.current_state == "PUNTERO"

    # Frame 4 con reposo: transición efectiva a REPOSO
    sm.update(res_repose)
    assert sm.current_state == "REPOSO"
    assert actions[-1][0] == "HIDE_POINTER"
