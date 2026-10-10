"""
Pruebas unitarias para GestureRecognizer y HandData (RF1, RF2 y Módulo 2).
"""

import time
import pytest
from src.gestos.hand_detector import HandData
from src.gestos.gesture_recognizer import GestureRecognizer


def create_synthetic_hand(index_extended: bool, others_extended: bool) -> HandData:
    """Crea landmarks sintéticos de una mano en 2D."""
    wrist = (300, 500)
    px_list = [wrist] * 21

    # Pulgar neutro
    px_list[1] = (270, 480)
    px_list[2] = (250, 460)
    px_list[3] = (240, 440)
    px_list[4] = (235, 420)

    # Índice (5: MCP, 6: PIP, 7: DIP, 8: TIP)
    px_list[5] = (280, 400)
    px_list[6] = (280, 330)
    px_list[7] = (280, 260)
    if index_extended:
        px_list[8] = (280, 180)  # Punta estirada hacia arriba lejos de la muñeca
    else:
        px_list[8] = (280, 390)  # Punta doblada hacia la palma

    # Medio (9, 10, 11, 12)
    px_list[9] = (300, 390)
    px_list[10] = (300, 320)
    px_list[11] = (300, 250)
    px_list[12] = (300, 170) if others_extended else (300, 380)

    # Anular (13, 14, 15, 16)
    px_list[13] = (320, 400)
    px_list[14] = (320, 330)
    px_list[15] = (320, 265)
    px_list[16] = (320, 185) if others_extended else (320, 390)

    # Meñique (17, 18, 19, 20)
    px_list[17] = (340, 420)
    px_list[18] = (340, 360)
    px_list[19] = (340, 300)
    px_list[20] = (340, 230) if others_extended else (340, 410)

    norm_list = [(x / 640.0, y / 480.0, 0.0) for x, y in px_list]

    return HandData(
        landmarks_norm=norm_list,
        landmarks_px=px_list,
        handedness="Right",
        score=0.95,
        bbox=(200, 150, 180, 360),
        center_px=(300, 400),
    )


def test_classify_pointer_posture():
    """Valida que sólo el índice extendido active el modo PUNTERO."""
    rec = GestureRecognizer()
    hand_pointer = create_synthetic_hand(index_extended=True, others_extended=False)
    res = rec.analyze(hand_pointer)

    assert res.posture == "PUNTERO"
    assert res.pointer_tip_px == (280, 180)


def test_classify_open_hand_posture():
    """Valida la detección de MANO_ABIERTA cuando todos los dedos están extendidos."""
    rec = GestureRecognizer()
    hand_open = create_synthetic_hand(index_extended=True, others_extended=True)
    res = rec.analyze(hand_open)

    assert res.posture == "MANO_ABIERTA"
    assert res.pointer_tip_px is None


def test_classify_repose_posture():
    """Valida la detección de REPOSO cuando ningún dedo está extendido."""
    rec = GestureRecognizer()
    hand_fist = create_synthetic_hand(index_extended=False, others_extended=False)
    res = rec.analyze(hand_fist)

    assert res.posture == "REPOSO"
    assert res.pointer_tip_px is None


def test_swipe_right_detection():
    """Valida la detección cinemática de un barrido hacia la derecha."""
    rec = GestureRecognizer(
        swipe_min_velocity_px_s=400.0,
        swipe_min_displacement_px=60.0,
        swipe_buffer_duration_s=0.35,
        swipe_cooldown_s=0.5,
    )

    t = 1.0
    detected = None

    # Simular una mano abierta moviéndose rápidamente hacia la derecha
    for step in range(8):
        x_pos = 100 + step * 25  # Desplazamiento total: 175 px en ~0.14 s
        synthetic_hand = create_synthetic_hand(index_extended=True, others_extended=True)
        # Sobrescribir centro para inercia
        synthetic_hand = synthetic_hand._replace(center_px=(x_pos, 250))

        res = rec.analyze(synthetic_hand, timestamp=t)
        if res.dynamic_gesture:
            detected = res.dynamic_gesture
            break
        t += 0.02

    assert detected == "SWIPE_DERECHO"
