"""T2.1.1 - Paulo: conexión del filtro de Benjamín con el puntero en vivo.

Recibe coordenadas de pantalla, después del mapeo o futura homografía.
No depende de cámara ni de la interfaz gráfica.
"""

import math

try:
    from .filtro_one_euro import FiltroOneEuro2D
except ImportError:
    from filtro_one_euro import FiltroOneEuro2D


class EstabilizadorPuntero:
    def __init__(self, min_cutoff=1.2, beta=0.015, d_cutoff=1.0,
                 pausa_max_s=0.25):
        valores = (min_cutoff, beta, d_cutoff, pausa_max_s)
        if not all(math.isfinite(v) for v in valores):
            raise ValueError("Los parámetros deben ser finitos.")
        if min_cutoff <= 0 or d_cutoff <= 0 or beta < 0 or pausa_max_s <= 0:
            raise ValueError("Frecuencias y pausa positivas; beta no negativo.")
        self.filtro = FiltroOneEuro2D(min_cutoff, beta, d_cutoff)
        self.pausa_max_s = pausa_max_s
        self.reiniciar()

    def reiniciar(self):
        self.filtro.reiniciar()
        self.ultimo_t = None
        self.identidad = None

    def actualizar(self, punto, timestamp, activo=True, identidad=None):
        """Devuelve (x, y) estable o None para ocultar el puntero.

        Reinicia al salir de PUNTERO, perder la mano, cambiar su lateralidad
        o recibir una muestra luego de una pausa. No une trayectorias viejas.
        La lateralidad no identifica personas; la demo requiere un expositor.
        """
        if not activo or punto is None:
            self.reiniciar()
            return None
        x, y = punto
        if not all(math.isfinite(v) for v in (x, y, timestamp)):
            self.reiniciar()
            return None
        if self.ultimo_t is not None:
            dt = timestamp - self.ultimo_t
            if dt <= 0 or dt > self.pausa_max_s or identidad != self.identidad:
                self.reiniciar()
        self.ultimo_t = timestamp
        self.identidad = identidad
        return self.filtro.filtrar(x, y, timestamp=timestamp)


def mapear_a_pantalla(punto, tam_camara, tam_pantalla, espejo=True):
    """Mapeo proporcional de demostración, sin calibración proyectiva."""
    cw, ch = tam_camara
    sw, sh = tam_pantalla
    if min(cw, ch, sw, sh) <= 1:
        raise ValueError("Las dimensiones deben ser mayores que uno.")
    nx = min(1.0, max(0.0, punto[0] / (cw - 1)))
    ny = min(1.0, max(0.0, punto[1] / (ch - 1)))
    if espejo:
        nx = 1.0 - nx
    return nx * (sw - 1), ny * (sh - 1)
