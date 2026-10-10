"""
Módulo 2: Detección y Seguimiento de Manos con MediaPipe (GES)
Extrae los 21 puntos anatómicos (landmarks) en 3D e implementa la selección
y aislamiento del expositor principal (RF4) ante múltiples personas en la escena.
"""

from typing import List, Optional, Tuple, NamedTuple
import cv2
import mediapipe as mp
import numpy as np


class HandData(NamedTuple):
    """Estructura de datos para una mano detectada."""
    landmarks_norm: List[Tuple[float, float, float]]  # (x, y, z) normalizados [0.0, 1.0]
    landmarks_px: List[Tuple[int, int]]               # (x, y) en píxeles
    handedness: str                                    # 'Left' o 'Right'
    score: float                                       # Confianza [0.0, 1.0]
    bbox: Tuple[int, int, int, int]                    # (x_min, y_min, w, h) en píxeles
    center_px: Tuple[int, int]                         # (cx, cy) de la palma


class HandDetector:
    """
    Detector de manos basado en MediaPipe Hands.
    Soporta aislamiento del expositor (seguimiento continuo de la mano principal).
    """

    def __init__(
        self,
        max_num_hands: int = 2,
        min_detection_confidence: float = 0.65,
        min_tracking_confidence: float = 0.65,
    ):
        self.mp_hands = mp.solutions.hands
        self.mp_drawing = mp.solutions.drawing_utils
        self.mp_drawing_styles = mp.solutions.drawing_styles

        self.hands = self.mp_hands.Hands(
            static_image_mode=False,
            max_num_hands=max_num_hands,
            min_detection_confidence=min_detection_confidence,
            min_tracking_confidence=min_tracking_confidence,
        )

        # Historial para seguimiento temporal del expositor (RF4)
        self.last_presenter_center: Optional[Tuple[int, int]] = None

    def find_hands(
        self, frame_rgb: np.ndarray, draw: bool = False, frame_to_draw: Optional[np.ndarray] = None
    ) -> List[HandData]:
        """
        Procesa el fotograma RGB y retorna la lista de manos detectadas.
        """
        h, w, _ = frame_rgb.shape
        results = self.hands.process(frame_rgb)

        detected_hands: List[HandData] = []

        if not results.multi_hand_landmarks:
            return detected_hands

        for idx, hand_lms in enumerate(results.multi_hand_landmarks):
            norm_list: List[Tuple[float, float, float]] = []
            px_list: List[Tuple[int, int]] = []

            x_coords = []
            y_coords = []

            for lm in hand_lms.landmark:
                norm_list.append((lm.x, lm.y, lm.z))
                px_x = int(lm.x * w)
                px_y = int(lm.y * h)
                px_list.append((px_x, px_y))
                x_coords.append(px_x)
                y_coords.append(px_y)

            # Bounding box
            x_min, x_max = max(0, min(x_coords)), min(w, max(x_coords))
            y_min, y_max = max(0, min(y_coords)), min(h, max(y_coords))
            bbox = (x_min, y_min, x_max - x_min, y_max - y_min)

            # Centro aproximado de la palma (promedio de muñeca 0 y bases de dedos 5, 9, 17)
            cx = int((px_list[0][0] + px_list[5][0] + px_list[9][0] + px_list[17][0]) / 4)
            cy = int((px_list[0][1] + px_list[5][1] + px_list[9][1] + px_list[17][1]) / 4)

            handedness = "Right"
            score = 0.9
            if results.multi_handedness and idx < len(results.multi_handedness):
                handedness = results.multi_handedness[idx].classification[0].label
                score = results.multi_handedness[idx].classification[0].score

            detected_hands.append(
                HandData(
                    landmarks_norm=norm_list,
                    landmarks_px=px_list,
                    handedness=handedness,
                    score=score,
                    bbox=bbox,
                    center_px=(cx, cy),
                )
            )

            # Dibujado de landmarks sobre el frame si se solicita
            if draw and frame_to_draw is not None:
                self.mp_drawing.draw_landmarks(
                    frame_to_draw,
                    hand_lms,
                    self.mp_hands.HAND_CONNECTIONS,
                    self.mp_drawing_styles.get_default_hand_landmarks_style(),
                    self.mp_drawing_styles.get_default_hand_connections_style(),
                )

        return detected_hands

    def get_presenter_hand(self, detected_hands: List[HandData]) -> Optional[HandData]:
        """
        Aislamiento del expositor (RF4):
        Si hay múltiples manos en escena (ej. público o personas caminando),
        selecciona la mano más probable del expositor mediante coherencia espacial
        o mayor área aparente (más cercano a la cámara).
        """
        if not detected_hands:
            self.last_presenter_center = None
            return None

        if len(detected_hands) == 1:
            hand = detected_hands[0]
            self.last_presenter_center = hand.center_px
            return hand

        # Si tenemos un historial reciente del expositor, buscar la mano más cercana (tracking continuo)
        if self.last_presenter_center is not None:
            last_cx, last_cy = self.last_presenter_center
            best_hand = None
            min_dist = float("inf")

            for hand in detected_hands:
                cx, cy = hand.center_px
                dist = (cx - last_cx) ** 2 + (cy - last_cy) ** 2
                if dist < min_dist:
                    min_dist = dist
                    best_hand = hand

            # Umbral de salto espacial (si se mueve más de 300px bruscamente, reevaluar por área)
            if best_hand and min_dist < (300 ** 2):
                self.last_presenter_center = best_hand.center_px
                return best_hand

        # Si no hay historial o hubo un salto, seleccionar la mano con mayor área (más cercana al lente)
        best_by_area = max(detected_hands, key=lambda h: h.bbox[2] * h.bbox[3])
        self.last_presenter_center = best_by_area.center_px
        return best_by_area

    def close(self):
        """Libera la instancia de MediaPipe."""
        if self.hands:
            self.hands.close()
