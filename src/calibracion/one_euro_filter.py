"""
Módulo de Filtrado Adaptativo Espacio-Temporal: One Euro Filter (1€ Filter)
Referencia: G. Casiez, N. Roussel, and D. Vogel (CHI 2012)
Objetivo: Cumplir RNF2 (oscilación < ±5 píxeles en reposo sin latencia perceptible en movimiento).
"""

import math
import time
from typing import Optional, Tuple


class LowPassFilter:
    """Filtro de paso bajo de primer orden exponencial."""

    def __init__(self, alpha: float = 0.5):
        self._y: Optional[float] = None
        self._alpha = alpha

    def set_alpha(self, alpha: float):
        self._alpha = max(0.0, min(1.0, alpha))

    def filter(self, value: float, alpha: Optional[float] = None) -> float:
        if alpha is not None:
            self.set_alpha(alpha)
        if self._y is None:
            self._y = value
        else:
            self._y = self._alpha * value + (1.0 - self._alpha) * self._y
        return self._y

    def reset(self):
        self._y = None

    @property
    def value(self) -> Optional[float]:
        return self._y


class OneEuroFilter:
    """
    Filtro One Euro para una dimensión escalar.
    Adapta la frecuencia de corte según la velocidad del movimiento:
    - Bajas velocidades: fc baja -> elimina el ruido de alta frecuencia (jitter / temblor).
    - Altas velocidades: fc alta -> minimiza el retardo/lag temporal.
    """

    def __init__(
        self,
        min_cutoff: float = 1.0,
        beta: float = 0.007,
        d_cutoff: float = 1.0,
    ):
        """
        :param min_cutoff: Frecuencia de corte mínima (Hz) para velocidades bajas (suavizado).
        :param beta: Coeficiente de velocidad; aumenta la frecuencia de corte al moverse rápido.
        :param d_cutoff: Frecuencia de corte (Hz) para el cálculo de la derivada (velocidad).
        """
        self.min_cutoff = min_cutoff
        self.beta = beta
        self.d_cutoff = d_cutoff

        self._x_filter = LowPassFilter()
        self._dx_filter = LowPassFilter()
        self._last_time: Optional[float] = None

    def _alpha(self, cutoff: float, dt: float) -> float:
        tau = 1.0 / (2.0 * math.pi * cutoff)
        return 1.0 / (1.0 + tau / dt)

    def filter(self, value: float, timestamp: Optional[float] = None) -> float:
        """
        Filtra un valor con respecto al tiempo actual o timestamp provisto.
        """
        now = timestamp if timestamp is not None else time.time()

        if self._last_time is None:
            self._last_time = now
            return self._x_filter.filter(value, 1.0)

        dt = now - self._last_time
        self._last_time = now

        # Evitar dt anómalo (menor a 0 o excesivamente grande por pausas)
        if dt <= 1e-5:
            dt = 1.0 / 30.0
        elif dt > 1.0:
            self.reset()
            self._last_time = now
            return self._x_filter.filter(value, 1.0)

        # 1. Estimar velocidad (derivada discreta)
        prev_x = self._x_filter.value if self._x_filter.value is not None else value
        dx = (value - prev_x) / dt

        # 2. Filtrar derivada
        alpha_d = self._alpha(self.d_cutoff, dt)
        edx = self._dx_filter.filter(dx, alpha_d)

        # 3. Calcular frecuencia de corte dinámica y filtrar valor
        cutoff = self.min_cutoff + self.beta * abs(edx)
        alpha = self._alpha(cutoff, dt)
        return self._x_filter.filter(value, alpha)

    def reset(self):
        self._x_filter.reset()
        self._dx_filter.reset()
        self._last_time = None


class Point2DOneEuroFilter:
    """
    Filtro One Euro para coordenadas 2D (x, y) del puntero en pantalla.
    """

    def __init__(
        self,
        min_cutoff: float = 1.2,
        beta: float = 0.015,
        d_cutoff: float = 1.0,
    ):
        self.x_filter = OneEuroFilter(min_cutoff, beta, d_cutoff)
        self.y_filter = OneEuroFilter(min_cutoff, beta, d_cutoff)

    def set_parameters(self, min_cutoff: float, beta: float):
        self.x_filter.min_cutoff = min_cutoff
        self.x_filter.beta = beta
        self.y_filter.min_cutoff = min_cutoff
        self.y_filter.beta = beta

    def filter(self, x: float, y: float, timestamp: Optional[float] = None) -> Tuple[float, float]:
        now = timestamp if timestamp is not None else time.time()
        fx = self.x_filter.filter(x, now)
        fy = self.y_filter.filter(y, now)
        return fx, fy

    def reset(self):
        self.x_filter.reset()
        self.y_filter.reset()
