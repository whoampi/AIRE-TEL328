"""
AIRE - T2.2.1: Filtro de suavizado del puntero (One Euro Filter y EMA)
Responsable: Benjamín Abde

Implementa el filtro adaptativo de paso bajo One Euro Filter (1€ Filter, Casiez et al. 2012)
y el filtro de Media Móvil Exponencial (EMA) para estabilizar las coordenadas 2D
del puntero virtual, cumpliendo el requisito RNF2 (oscilación < ±5 px en apuntado fijo)
sin introducir retraso perceptible en movimientos rápidos (RNF1).
"""

import math
import time
from typing import Optional, Tuple


class FiltroPasoBajo:
    """Filtro exponencial de primer orden."""

    def __init__(self, alpha: float, valor_inicial: float = 0.0):
        self.y: float = valor_inicial
        self.s: float = valor_inicial
        self.inicializado: bool = False
        self._configurar_alpha(alpha)

    def _configurar_alpha(self, alpha: float):
        self.alpha = max(1e-5, min(1.0, float(alpha)))

    def filtrar(self, valor: float, alpha: Optional[float] = None) -> float:
        if alpha is not None:
            self._configurar_alpha(alpha)

        if not self.inicializado:
            resultado = valor
            self.inicializado = True
        else:
            resultado = self.alpha * valor + (1.0 - self.alpha) * self.s

        self.y = valor
        self.s = resultado
        return resultado

    def ultimo_valor_crudo(self) -> float:
        return self.y


class FiltroOneEuro:
    """
    Filtro adaptativo 1D One Euro.
    Ajusta dinámicamente su frecuencia de corte según la velocidad instantánea:
      fc = min_cutoff + beta * |dx/dt|
    """

    def __init__(
        self,
        min_cutoff: float = 1.2,
        beta: float = 0.015,
        d_cutoff: float = 1.0,
    ):
        """
        :param min_cutoff: Frecuencia de corte mínima (Hz) en reposo. Menor valor = más suavizado.
        :param beta: Coeficiente de velocidad. Mayor valor = menor retraso en movimientos rápidos.
        :param d_cutoff: Frecuencia de corte (Hz) para suavizar la derivada de velocidad.
        """
        self.min_cutoff = float(min_cutoff)
        self.beta = float(beta)
        self.d_cutoff = float(d_cutoff)

        self.filtro_x = FiltroPasoBajo(self._calcular_alpha(self.min_cutoff, 1.0 / 30.0))
        self.filtro_dx = FiltroPasoBajo(self._calcular_alpha(self.d_cutoff, 1.0 / 30.0))
        self.ultimo_tiempo: Optional[float] = None

    @staticmethod
    def _calcular_alpha(cutoff: float, dt: float) -> float:
        tau = 1.0 / (2.0 * math.pi * cutoff)
        return 1.0 / (1.0 + tau / max(dt, 1e-5))

    def filtrar(self, valor: float, timestamp: Optional[float] = None) -> float:
        ahora = timestamp if timestamp is not None else time.monotonic()

        if self.ultimo_tiempo is None:
            dt = 1.0 / 30.0
        else:
            dt = ahora - self.ultimo_tiempo
            if dt <= 0.0:
                dt = 1.0 / 60.0

        self.ultimo_tiempo = ahora

        # Estimar velocidad (derivada discreta)
        if not self.filtro_x.inicializado:
            dx = 0.0
        else:
            dx = (valor - self.filtro_x.ultimo_valor_crudo()) / dt

        edx = self.filtro_dx.filtrar(dx, alpha=self._calcular_alpha(self.d_cutoff, dt))

        # Frecuencia de corte adaptativa según la rapidez del movimiento
        cutoff = self.min_cutoff + self.beta * abs(edx)
        return self.filtro_x.filtrar(valor, alpha=self._calcular_alpha(cutoff, dt))

    # Alias de compatibilidad
    filter = filtrar

    def reiniciar(self):
        self.filtro_x.inicializado = False
        self.filtro_dx.inicializado = False
        self.ultimo_tiempo = None

    reset = reiniciar


class FiltroOneEuro2D:
    """
    Filtro adaptativo bidimensional (X, Y) para las coordenadas del puntero virtual.
    """

    def __init__(
        self,
        min_cutoff: float = 1.2,
        beta: float = 0.015,
        d_cutoff: float = 1.0,
    ):
        self.filtro_x = FiltroOneEuro(min_cutoff=min_cutoff, beta=beta, d_cutoff=d_cutoff)
        self.filtro_y = FiltroOneEuro(min_cutoff=min_cutoff, beta=beta, d_cutoff=d_cutoff)

    def filtrar(
        self, x: float, y: float, timestamp: Optional[float] = None
    ) -> Tuple[float, float]:
        ahora = timestamp if timestamp is not None else time.monotonic()
        fx = self.filtro_x.filtrar(float(x), timestamp=ahora)
        fy = self.filtro_y.filtrar(float(y), timestamp=ahora)
        return fx, fy

    # Alias de compatibilidad
    filter = filtrar

    def reiniciar(self):
        self.filtro_x.reiniciar()
        self.filtro_y.reiniciar()

    reset = reiniciar


class FiltroEMA2D:
    """
    Filtro de Media Móvil Exponencial (EMA) 2D con factor fijo alpha.
    Incluido como línea base de comparación frente al Filtro One Euro.
    """

    def __init__(self, alpha: float = 0.18):
        self.alpha = max(1e-4, min(1.0, float(alpha)))
        self.x_actual: Optional[float] = None
        self.y_actual: Optional[float] = None

    def filtrar(self, x: float, y: float) -> Tuple[float, float]:
        if self.x_actual is None or self.y_actual is None:
            self.x_actual = float(x)
            self.y_actual = float(y)
        else:
            self.x_actual = self.alpha * float(x) + (1.0 - self.alpha) * self.x_actual
            self.y_actual = self.alpha * float(y) + (1.0 - self.alpha) * self.y_actual
        return self.x_actual, self.y_actual

    def reiniciar(self):
        self.x_actual = None
        self.y_actual = None


# Alias de retrocompatibilidad
OneEuroFilter = FiltroOneEuro
Point2DOneEuroFilter = FiltroOneEuro2D
