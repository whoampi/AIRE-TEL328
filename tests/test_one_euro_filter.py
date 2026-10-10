"""
Pruebas unitarias para One Euro Filter (RNF2: Reducción de oscilación < ±5 px).
"""

import math
import random
import pytest
from src.calibracion.one_euro_filter import Point2DOneEuroFilter, OneEuroFilter


def test_one_euro_filter_reduces_static_jitter():
    """Valida que el filtro suprima el temblor involuntario de alta frecuencia."""
    filter_2d = Point2DOneEuroFilter(min_cutoff=1.0, beta=0.005)

    base_x = 500.0
    base_y = 500.0
    fps = 30.0
    dt = 1.0 / fps

    random.seed(42)
    raw_jitter_x = []
    filtered_jitter_x = []

    current_time = 0.0
    for i in range(120):  # 4 segundos de señal estática con ruido
        noise_x = random.uniform(-10.0, 10.0)  # Ruido de ±10 píxeles
        noise_y = random.uniform(-10.0, 10.0)
        noisy_x = base_x + noise_x
        noisy_y = base_y + noise_y

        fx, fy = filter_2d.filter(noisy_x, noisy_y, timestamp=current_time)
        current_time += dt

        if i > 30:  # Después del calentamiento inicial
            raw_jitter_x.append(abs(noisy_x - base_x))
            filtered_jitter_x.append(abs(fx - base_x))

    max_raw_error = max(raw_jitter_x)
    max_filtered_error = max(filtered_jitter_x)

    # El filtro debe reducir la oscilación por debajo de 5 píxeles (RNF2)
    assert max_raw_error > 8.0
    assert max_filtered_error < 4.5, f"La oscilación máxima filtrada fue {max_filtered_error} px"


def test_one_euro_filter_responds_to_fast_movement():
    """Valida que no haya retraso excesivo ante cambios bruscos de posición."""
    filter_1d = OneEuroFilter(min_cutoff=1.0, beta=0.02)

    # Empezar en 0
    t = 0.0
    for _ in range(30):
        filter_1d.filter(0.0, timestamp=t)
        t += 0.033

    # Salto brusco a 1000
    for _ in range(5):
        val = filter_1d.filter(1000.0, timestamp=t)
        t += 0.033

    # A alta velocidad el valor debe converger rápidamente hacia 1000
    assert val > 800.0
