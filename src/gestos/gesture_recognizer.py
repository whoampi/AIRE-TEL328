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
        swipe_min_velocity_px_s: float = 240.0,
        swipe_min_displacement_px: float = 75.0,
        swipe_buffer_duration_s: float = 0.45,
        swipe_cooldown_s: float = 0.8,
        swipe_horizontal_ratio: float = 1.5,
        max_frame_jump_px: float = 260.0,
    ):
        """
        :param swipe_min_velocity_px_s: Velocidad horizontal mínima para considerar un barrido intencional.
        :param swipe_min_displacement_px: Desplazamiento horizontal mínimo en la ventana temporal.
        :param swipe_buffer_duration_s: Duración máxima de la ventana de análisis cinemático.
        :param swipe_cooldown_s: Período de enfriamiento tras un barrido para evitar dobles disparos.
        :param swipe_horizontal_ratio: Razón mínima |dx| / |dy| para asegurar movimiento horizontal.
        :param max_frame_jump_px: Salto máximo permitido entre fotogramas consecutivos antes de reiniciar buffer.
        """
        self.swipe_min_velocity = swipe_min_velocity_px_s
        self.swipe_min_displacement = swipe_min_displacement_px
        self.swipe_buffer_duration = swipe_buffer_duration_s
        self.swipe_cooldown = swipe_cooldown_s
        self.swipe_horizontal_ratio = swipe_horizontal_ratio
        self.max_frame_jump_px = max_frame_jump_px

        # Historial de posiciones: (timestamp, x, y, postura)
        self._motion_buffer: Deque[Tuple[float, float, float, str]] = collections.deque()
        self._last_swipe_time: float = -100.0

    @staticmethod
    def _euclidean_dist(p1: Tuple[float, float], p2: Tuple[float, float]) -> float:
        return math.hypot(p1[0] - p2[0], p1[1] - p2[1])

    def _is_finger_extended(
        self, landmarks_px: list, tip_idx: int, pip_idx: int, mcp_idx: int, wrist_idx: int = 0
    ) -> bool:
        """
        Determina si un dedo está extendido mediante un doble criterio geométrico:
        1. Distancia de la punta (TIP) a la muñeca (Wrist) respecto a la falange intermedia (PIP).
        2. Distancia de la punta al nudillo base (MCP).
        Este método es invariante a la flexión de la muñeca y a ligeras inclinaciones.
        """
        wrist = landmarks_px[wrist_idx]
        mcp = landmarks_px[mcp_idx]
        pip = landmarks_px[pip_idx]
        tip = landmarks_px[tip_idx]

        dist_tip_wrist = self._euclidean_dist(tip, wrist)
        dist_pip_wrist = self._euclidean_dist(pip, wrist)
        dist_tip_mcp = self._euclidean_dist(tip, mcp)
        dist_pip_mcp = self._euclidean_dist(pip, mcp)

        # Cuando el dedo está estirado, la punta está mucho más lejos del MCP y de la muñeca
        return (dist_tip_wrist > (dist_pip_wrist * 1.05)) and (dist_tip_mcp > (dist_pip_mcp * 1.15))

    def classify_posture(self, hand: HandData) -> Tuple[str, Optional[Tuple[int, int]]]:
        """
        Evalúa el vector de estado de los dedos para identificar la postura estática:
        - PUNTERO: Dedo índice aislado extendido, demás claramente contraídos.
        - MANO_ABIERTA: Palma abierta (al menos 3 dedos extendidos, permitiendo soltura natural).
        - REPOSO: Puño cerrado o postura de descanso.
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

        # Regla 2: MANO ABIERTA (Al menos 3 dedos extendidos, permitiendo flexibilidad natural)
        extended_count = sum([index_ext, middle_ext, ring_ext, pinky_ext])
        if extended_count >= 3:
            return "MANO_ABIERTA", None

        # Regla 3: En cualquier otro caso (puño cerrado, mano relajada/caída) es REPOSO
        return "REPOSO", None

    def detect_swipe(self, current_time: float) -> Optional[str]:
        """
        Analiza la inercia del movimiento horizontal reciente buscando un trazo
        activo (stroke) entre el fotograma actual y los fotogramas previos de la ventana.
        Evita la dilución de velocidad causada por periodos estáticos previos y exige
        coherencia de postura (MANO_ABIERTA) y dirección durante todo el trazo.
        """
        if (current_time - self._last_swipe_time) < self.swipe_cooldown:
            return None

        # Limpiar muestras antiguas fuera de la ventana temporal máxima
        while self._motion_buffer and (current_time - self._motion_buffer[0][0]) > self.swipe_buffer_duration:
            self._motion_buffer.popleft()

        if len(self._motion_buffer) < 4:
            return None

        samples = list(self._motion_buffer)
        latest_t, latest_x, latest_y, latest_p = samples[-1]

        # La mano debe estar abierta en el momento del barrido
        if latest_p != "MANO_ABIERTA":
            return None

        # Evaluar trazos que finalizan en el fotograma más reciente
        best_direction: Optional[str] = None
        max_valid_velocity: float = 0.0

        for idx, (past_t, past_x, past_y, past_p) in enumerate(samples[:-1]):
            # El inicio del trazo debe haber ocurrido también con MANO_ABIERTA
            if past_p != "MANO_ABIERTA":
                continue

            dt = latest_t - past_t
            if not (0.08 <= dt <= 0.40):
                continue

            stroke_samples = samples[idx:]
            if len(stroke_samples) < 3:
                continue

            # Verificar coherencia de postura a lo largo del trazo:
            # No puede provenir de modo PUNTERO y al menos el 75% del trazo debe ser MANO_ABIERTA
            if any(s[3] == "PUNTERO" for s in stroke_samples):
                continue
            open_ratio = sum(1 for s in stroke_samples if s[3] == "MANO_ABIERTA") / len(stroke_samples)
            if open_ratio < 0.75:
                continue

            dx = latest_x - past_x
            dy = abs(latest_y - past_y)
            abs_dx = abs(dx)

            # Requisitos cinemáticos del trazo:
            # 1. Desplazamiento mínimo alcanzado
            if abs_dx < self.swipe_min_displacement:
                continue

            # 2. Predominancia horizontal (no elevar ni bajar el brazo diagonalmente)
            if abs_dx < (self.swipe_horizontal_ratio * dy):
                continue

            # 3. Coherencia direccional (evitar movimientos erráticos de ida y vuelta)
            direction_sign = 1.0 if dx > 0 else -1.0
            is_monotonic = True
            for k in range(idx + 1, len(samples)):
                step_dx = samples[k][1] - samples[k - 1][1]
                if (step_dx * direction_sign) < -5.0:
                    is_monotonic = False
                    break
            if not is_monotonic:
                continue

            # 4. Velocidad horizontal mínima
            velocity = abs_dx / dt
            if velocity < self.swipe_min_velocity:
                continue

            # Trazo válido encontrado: buscar la mayor velocidad representativa
            if velocity > max_valid_velocity:
                max_valid_velocity = velocity
                best_direction = "SWIPE_DERECHO" if dx > 0 else "SWIPE_IZQUIERDO"

        if best_direction is not None:
            # Gesto exitoso confirmado: activar enfriamiento y vaciar buffer
            self._last_swipe_time = current_time
            self._motion_buffer.clear()
            return best_direction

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
        cx, cy = hand.center_px

        # Durante el período de cooldown tras un swipe, no acumular el movimiento de
        # retorno de la mano para evitar que dispare un swipe inverso al expirar el cooldown.
        if (now - self._last_swipe_time) < self.swipe_cooldown:
            self._motion_buffer.clear()
            return GestureResult(
                posture=posture,
                pointer_tip_px=tip_coord,
                dynamic_gesture=None,
                confidence=hand.score,
            )

        # Si hubo un salto espacial brusco entre fotogramas (ej. cambio de mano o pérdida
        # momentánea de tracking), reiniciar el buffer para evitar un falso swipe.
        if self._motion_buffer:
            prev_t, prev_x, prev_y, _ = self._motion_buffer[-1]
            step_dist = self._euclidean_dist((cx, cy), (prev_x, prev_y))
            if (now - prev_t) > self.swipe_buffer_duration or step_dist > self.max_frame_jump_px:
                self._motion_buffer.clear()

        # Registrar posición de la palma para cálculo de inercia
        self._motion_buffer.append((now, float(cx), float(cy), posture))

        # Analizar swipe si la mano registra movimiento
        dynamic_gesture = self.detect_swipe(now)

        return GestureResult(
            posture=posture,
            pointer_tip_px=tip_coord,
            dynamic_gesture=dynamic_gesture,
            confidence=hand.score,
        )
