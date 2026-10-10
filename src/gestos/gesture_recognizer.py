"""
Módulo 2: Reconocimiento Geométrico de Gestos (GES)
Clasifica posturas estáticas (Puntero, Mano Abierta, Reposo) mediante geometría
euclidiana y detecta gestos dinámicos de barrido lateral (Swipe Izq / Der) con inercia.
"""

import collections
import math
import time
from typing import Deque, Optional, Tuple, NamedTuple
from .hand_detector import HandData


class GestureResult(NamedTuple):
    """Resultado del análisis gestual por fotograma."""
    posture: str                           # 'PUNTERO', 'MANO_ABIERTA', 'REPOSO'
    pointer_tip_px: Optional[Tuple[int, int]]  # Coordenada (x, y) del dedo índice si está en PUNTERO
    dynamic_gesture: Optional[str]         # 'SWIPE_DERECHO', 'SWIPE_IZQUIERDO' o None
    confidence: float                      # Puntuación del análisis


class GestureRecognizer:
    """
    Clasificador geométrico y cinemático de gestos de la mano.
    """

    def __init__(
        self,
        swipe_min_velocity_px_s: float = 600.0,
        swipe_min_displacement_px: float = 80.0,
        swipe_buffer_duration_s: float = 0.35,
        swipe_cooldown_s: float = 0.8,
    ):
        """
        :param swipe_min_velocity_px_s: Velocidad mínima para considerar un barrido intencional.
        :param swipe_min_displacement_px: Desplazamiento horizontal mínimo en la ventana temporal.
        :param swipe_buffer_duration_s: Duración de la ventana de análisis cinemático.
        :param swipe_cooldown_s: Período de enfriamiento tras un barrido para evitar dobles disparos.
        """
        self.swipe_min_velocity = swipe_min_velocity_px_s
        self.swipe_min_displacement = swipe_min_displacement_px
        self.swipe_buffer_duration = swipe_buffer_duration_s
        self.swipe_cooldown = swipe_cooldown_s

        # Historial de posiciones: (timestamp, x, y, postura)
        self._motion_buffer: Deque[Tuple[float, float, float, str]] = collections.deque()
        self._last_swipe_time: float = 0.0

    @staticmethod
    def _euclidean_dist(p1: Tuple[float, float], p2: Tuple[float, float]) -> float:
        return math.hypot(p1[0] - p2[0], p1[1] - p2[1])

    def _is_finger_extended(
        self, landmarks_px: list, tip_idx: int, pip_idx: int, mcp_idx: int, wrist_idx: int = 0
    ) -> bool:
        """
        Determina si un dedo está extendido comparando distancias con la muñeca
        y la alineación angular de las articulaciones.
        """
        wrist = landmarks_px[wrist_idx]
        mcp = landmarks_px[mcp_idx]
        pip = landmarks_px[pip_idx]
        tip = landmarks_px[tip_idx]

        dist_tip_wrist = self._euclidean_dist(tip, wrist)
        dist_pip_wrist = self._euclidean_dist(pip, wrist)

        # Si la punta está significativamente más lejos de la muñeca que la articulación intermedia
        return dist_tip_wrist > (dist_pip_wrist * 1.12)

    def classify_posture(self, hand: HandData) -> Tuple[str, Optional[Tuple[int, int]]]:
        """
        Evalúa el vector de estado de los dedos para identificar la postura estática:
        - PUNTERO: Índice extendido, medio/anular/meñique contraídos.
        - MANO_ABIERTA: Todos los dedos principales extendidos.
        - REPOSO: Puño cerrado o postura no intencional.
        """
        lms = hand.landmarks_px

        # Evaluación de los 4 dedos principales:
        index_ext = self._is_finger_extended(lms, tip_idx=8, pip_idx=6, mcp_idx=5)
        middle_ext = self._is_finger_extended(lms, tip_idx=12, pip_idx=10, mcp_idx=9)
        ring_ext = self._is_finger_extended(lms, tip_idx=16, pip_idx=14, mcp_idx=13)
        pinky_ext = self._is_finger_extended(lms, tip_idx=20, pip_idx=18, mcp_idx=17)

        # Regla 1: MODO PUNTERO (Índice aislado extendido, demás doblados)
        if index_ext and not middle_ext and not ring_ext and not pinky_ext:
            pointer_coord = lms[8]  # Landmark 8: INDEX_FINGER_TIP
            return "PUNTERO", pointer_coord

        # Regla 2: MANO ABIERTA (Índice, medio, anular y meñique extendidos)
        if index_ext and middle_ext and ring_ext and pinky_ext:
            return "MANO_ABIERTA", None

        # Regla 3: En cualquier otro caso (puño cerrado, mano a medio doblar) es REPOSO
        return "REPOSO", None

    def detect_swipe(self, current_time: float) -> Optional[str]:
        """
        Analiza la inercia del movimiento horizontal en la ventana de tiempo
        para detectar un gesto intencional de barrido lateral (Swipe).
        """
        if (current_time - self._last_swipe_time) < self.swipe_cooldown:
            return None

        # Limpiar muestras antiguas fuera de la ventana temporal
        while self._motion_buffer and (current_time - self._motion_buffer[0][0]) > self.swipe_buffer_duration:
            self._motion_buffer.popleft()

        if len(self._motion_buffer) < 4:
            return None

        t_start, x_start, y_start, post_start = self._motion_buffer[0]
        t_end, x_end, y_end, post_end = self._motion_buffer[-1]

        dt = t_end - t_start
        if dt < 0.08:  # Mínimo de tiempo para estimar velocidad
            return None

        dx = x_end - x_start
        dy = y_end - y_start

        # El movimiento debe ser predominantemente horizontal (|dx| > 1.4 * |dy|)
        if abs(dx) < (1.3 * abs(dy)):
            return None

        velocity_x = dx / dt

        # Verificar si la mano estuvo abierta durante el movimiento
        open_hand_samples = sum(1 for m in self._motion_buffer if m[3] == "MANO_ABIERTA")
        if open_hand_samples / len(self._motion_buffer) < 0.5:
            return None

        # Evaluación de umbrales
        if abs(dx) >= self.swipe_min_displacement and abs(velocity_x) >= self.swipe_min_velocity:
            self._last_swipe_time = current_time
            self._motion_buffer.clear()

            # En cámara espejada (selfie):
            # Mover la mano física hacia la derecha del usuario:
            # Si el video está normal, hacia la derecha es dx > 0.
            if velocity_x > 0:
                return "SWIPE_DERECHO"
            else:
                return "SWIPE_IZQUIERDO"

        return None

    def analyze(self, hand: Optional[HandData], timestamp: Optional[float] = None) -> GestureResult:
        """
        Ejecuta el pipeline completo de análisis gestual sobre la mano entregada.
        """
        now = timestamp if timestamp is not None else time.time()

        if hand is None:
            # Si no hay mano en escena, vaciamos buffer y estamos en reposo absoluto
            self._motion_buffer.clear()
            return GestureResult(
                posture="REPOSO",
                pointer_tip_px=None,
                dynamic_gesture=None,
                confidence=1.0,
            )

        posture, tip_coord = self.classify_posture(hand)

        # Registrar posición de la palma para cálculo de inercia
        cx, cy = hand.center_px
        self._motion_buffer.append((now, float(cx), float(cy), posture))

        # Analizar swipe si la postura fue mano abierta
        dynamic_gesture = self.detect_swipe(now)

        return GestureResult(
            posture=posture,
            pointer_tip_px=tip_coord,
            dynamic_gesture=dynamic_gesture,
            confidence=hand.score,
        )
