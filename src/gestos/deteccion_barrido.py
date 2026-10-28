"""
AIRE - T1.2.2: Detección del barrido lateral a izquierda y derecha
Responsable: Benjamín Abde

Detecta gestos dinámicos de barrido horizontal (BARRIDO_DERECHA y BARRIDO_IZQUIERDA)
a partir del seguimiento cinemático del centro de la palma entregado por el
módulo de extracción de landmarks (DatosMano de T1.1.1) y la postura reconocida (T1.2.1).
"""

import collections
import math
import time
from typing import Deque, Optional, Tuple

from reconocimiento_posturas import reconocer_postura


class DetectorBarrido:
    """
    Analizador cinemático de movimiento horizontal de la mano para detectar
    barridos laterales intencionales hacia la izquierda o la derecha.
    """

    def __init__(
        self,
        velocidad_min_px_s: float = 240.0,
        desplazamiento_min_px: float = 75.0,
        ventana_buffer_s: float = 0.45,
        cooldown_s: float = 0.8,
        razon_horizontal_min: float = 1.5,
        salto_max_px: float = 260.0,
    ):
        """
        :param velocidad_min_px_s: Velocidad horizontal mínima para considerar un barrido.
        :param desplazamiento_min_px: Desplazamiento horizontal mínimo en la ventana activa.
        :param ventana_buffer_s: Duración máxima de la ventana temporal de análisis (segundos).
        :param cooldown_s: Tiempo de enfriamiento tras detectar un barrido (segundos).
        :param razon_horizontal_min: Relación mínima |dx| / |dy| para exigir predominancia horizontal.
        :param salto_max_px: Distancia máxima entre cuadros consecutivos antes de reiniciar el buffer.
        """
        self.velocidad_min = velocidad_min_px_s
        self.desplazamiento_min = desplazamiento_min_px
        self.ventana_buffer = ventana_buffer_s
        self.cooldown = cooldown_s
        self.razon_horizontal = razon_horizontal_min
        self.salto_max = salto_max_px

        # Historial de muestras: (timestamp_s, x_px, y_px, postura)
        self._buffer: Deque[Tuple[float, float, float, str]] = collections.deque()
        self._ultimo_barrido_t: float = -100.0

    @staticmethod
    def _distancia(p1: Tuple[float, float], p2: Tuple[float, float]) -> float:
        return math.hypot(p1[0] - p2[0], p1[1] - p2[1])

    @staticmethod
    def _extraer_centro_palma(mano) -> Tuple[float, float]:
        """Obtiene (cx, cy) desde un objeto DatosMano (T1.1.1) o estructura equivalente."""
        if hasattr(mano, "centro_palma"):
            cx, cy = mano.centro_palma
            return float(cx), float(cy)
        if hasattr(mano, "center_px"):
            cx, cy = mano.center_px
            return float(cx), float(cy)
        if isinstance(mano, dict) and "centro_palma" in mano:
            cx, cy = mano["centro_palma"]
            return float(cx), float(cy)
        raise AttributeError("El objeto mano no contiene el atributo 'centro_palma'.")

    def reiniciar(self):
        """Vacía el historial de posiciones."""
        self._buffer.clear()

    def actualizar(
        self,
        mano,
        postura: Optional[str] = None,
        timestamp: Optional[float] = None,
    ) -> Optional[str]:
        """
        Registra la posición actual de la mano y evalúa si se completó un barrido lateral.

        :param mano: Objeto DatosMano entregado por ExtractorLandmarks (o None si no hay mano).
        :param postura: Postura actual ('MANO_ABIERTA', 'PUNTERO', 'REPOSO', 'TRANSICION').
                        Si es None, se calcula con reconocer_postura(mano).
        :param timestamp: Tiempo en segundos (por defecto time.monotonic()).
        :return: 'BARRIDO_DERECHA', 'BARRIDO_IZQUIERDA' o None.
        """
        ahora = timestamp if timestamp is not None else time.monotonic()

        if mano is None:
            self._buffer.clear()
            return None

        if postura is None:
            postura = reconocer_postura(mano)

        cx, cy = self._extraer_centro_palma(mano)

        # Durante el período de cooldown tras un barrido, no acumular el movimiento
        # de retorno de la mano hacia el centro para evitar disparar el barrido inverso.
        if (ahora - self._ultimo_barrido_t) < self.cooldown:
            self._buffer.clear()
            return None

        # Si ocurre un salto espacial brusco entre cuadros (ej. cambio de mano o pérdida
        # momentánea de detección), reiniciar el buffer para evitar un falso positivo.
        if self._buffer:
            prev_t, prev_x, prev_y, _ = self._buffer[-1]
            dist_paso = self._distancia((cx, cy), (prev_x, prev_y))
            if (ahora - prev_t) > self.ventana_buffer or dist_paso > self.salto_max:
                self._buffer.clear()

        self._buffer.append((ahora, cx, cy, postura))
        return self._evaluar_trazo(ahora)

    def _evaluar_trazo(self, ahora: float) -> Optional[str]:
        """
        Evalúa sub-trazos dentro de la ventana temporal activa que finalicen en el
        fotograma actual, evitando la dilución de velocidad por reposo previo.
        """
        while self._buffer and (ahora - self._buffer[0][0]) > self.ventana_buffer:
            self._buffer.popleft()

        if len(self._buffer) < 4:
            return None

        muestras = list(self._buffer)
        t_actual, x_actual, y_actual, p_actual = muestras[-1]

        # El barrido debe finalizar con la mano abierta
        if p_actual != "MANO_ABIERTA":
            return None

        mejor_evento: Optional[str] = None
        max_velocidad: float = 0.0

        for idx, (t_ini, x_ini, y_ini, p_ini) in enumerate(muestras[:-1]):
            # El inicio del trazo también debe haberse realizado con MANO_ABIERTA
            if p_ini != "MANO_ABIERTA":
                continue

            dt = t_actual - t_ini
            if not (0.08 <= dt <= 0.40):
                continue

            trazo = muestras[idx:]
            if len(trazo) < 3:
                continue

            # Coherencia de postura durante el trazo:
            # No puede incluir cuadros en modo PUNTERO y al menos el 75% debe ser MANO_ABIERTA
            if any(m[3] == "PUNTERO" for m in trazo):
                continue
            proporcion_abierta = sum(1 for m in trazo if m[3] == "MANO_ABIERTA") / len(trazo)
            if proporcion_abierta < 0.75:
                continue

            dx = x_actual - x_ini
            dy = abs(y_actual - y_ini)
            abs_dx = abs(dx)

            # 1. Desplazamiento horizontal mínimo
            if abs_dx < self.desplazamiento_min:
                continue

            # 2. Predominancia horizontal (descartar movimientos verticales o diagonales)
            if abs_dx < (self.razon_horizontal * dy):
                continue

            # 3. Monotonía direccional (descartar movimientos erráticos de ida y vuelta)
            signo_dir = 1.0 if dx > 0 else -1.0
            es_monotono = True
            for k in range(idx + 1, len(muestras)):
                paso_dx = muestras[k][1] - muestras[k - 1][1]
                if (paso_dx * signo_dir) < -5.0:
                    es_monotono = False
                    break
            if not es_monotono:
                continue

            # 4. Velocidad horizontal mínima
            velocidad = abs_dx / dt
            if velocidad < self.velocidad_min:
                continue

            if velocidad > max_velocidad:
                max_velocidad = velocidad
                mejor_evento = "BARRIDO_DERECHA" if dx > 0 else "BARRIDO_IZQUIERDA"

        if mejor_evento is not None:
            self._ultimo_barrido_t = ahora
            self._buffer.clear()
            return mejor_evento

        return None

    def obtener_estela(self):
        """Retorna la lista de puntos recientes (x, y, postura) para visualización."""
        return [(int(x), int(y), p) for _, x, y, p in self._buffer]


def detectar_barrido(
    mano,
    detector: DetectorBarrido,
    postura: Optional[str] = None,
    timestamp: Optional[float] = None,
) -> Optional[str]:
    """
    Función de interfaz directa para detectar un barrido lateral en el fotograma actual.
    Retorna 'BARRIDO_DERECHA', 'BARRIDO_IZQUIERDA' o None.
    """
    return detector.actualizar(mano, postura=postura, timestamp=timestamp)
