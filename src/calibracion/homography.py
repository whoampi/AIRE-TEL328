"""
Módulo 3: Calibración Proyectiva y Homografía (EST)
Calcula la matriz de transformación proyectiva 3x3 (H) entre el espacio capturado
por la cámara y la superficie de proyección / pantalla principal del monitor.
"""

import json
import os
from typing import List, Optional, Tuple
import cv2
import numpy as np


class HomographyCalibrator:
    """
    Gestiona los 4 puntos de calibración en la cámara y calcula la homografía
    hacia la resolución nativa de la pantalla de presentación.
    """

    def __init__(self, target_width: int = 1920, target_height: int = 1080):
        self.target_width = target_width
        self.target_height = target_height
        self.camera_points: List[Tuple[float, float]] = []
        self.homography_matrix: Optional[np.ndarray] = None
        self.is_calibrated: bool = False
        # Resolución de la imagen de cámara usada al calibrar (la H solo vale para ella)
        self.camera_width: Optional[int] = None
        self.camera_height: Optional[int] = None

    def reset(self):
        """Reinicia los puntos de calibración y la matriz."""
        self.camera_points = []
        self.homography_matrix = None
        self.is_calibrated = False

    def add_point(self, x: float, y: float) -> bool:
        """
        Agrega un punto seleccionado por el usuario en la imagen de la cámara.
        Retorna True si se completaron los 4 puntos y se calculó la calibración.
        """
        if len(self.camera_points) < 4:
            self.camera_points.append((float(x), float(y)))

        if len(self.camera_points) == 4:
            return self.compute_homography()
        return False

    def set_points(self, points: List[Tuple[float, float]]) -> bool:
        """Establece directamente los 4 puntos."""
        if len(points) != 4:
            raise ValueError("Se requieren exactamente 4 puntos para la homografía.")
        self.camera_points = [(float(p[0]), float(p[1])) for p in points]
        return self.compute_homography()

    def compute_homography(self) -> bool:
        """
        Calcula la matriz H 3x3 usando cv2.getPerspectiveTransform.
        Puntos destino ordenados:
        0: Superior Izquierda (0, 0)
        1: Superior Derecha (W, 0)
        2: Inferior Derecha (W, H)
        3: Inferior Izquierda (0, H)
        """
        if len(self.camera_points) != 4:
            self.is_calibrated = False
            return False

        src_pts = np.array(self.camera_points, dtype=np.float32)
        dst_pts = np.array([
            [0.0, 0.0],
            [float(self.target_width), 0.0],
            [float(self.target_width), float(self.target_height)],
            [0.0, float(self.target_height)]
        ], dtype=np.float32)

        try:
            self.homography_matrix = cv2.getPerspectiveTransform(src_pts, dst_pts)
            self.is_calibrated = True
            return True
        except cv2.error as e:
            self.homography_matrix = None
            self.is_calibrated = False
            return False

    def transform_point(self, x: float, y: float) -> Optional[Tuple[float, float]]:
        """
        Aplica la homografía H a un punto (x, y) de la cámara para obtener
        las coordenadas proyectadas en la pantalla (X_pantalla, Y_pantalla).
        """
        if not self.is_calibrated or self.homography_matrix is None:
            return None

        src_pt = np.array([[[float(x), float(y)]]], dtype=np.float32)
        dst_pt = cv2.perspectiveTransform(src_pt, self.homography_matrix)
        mapped_x = float(dst_pt[0][0][0])
        mapped_y = float(dst_pt[0][0][1])

        return mapped_x, mapped_y

    def is_inside_projection(self, x: float, y: float) -> bool:
        """
        Verifica si el punto (x, y) en la cámara cae dentro del polígono delimitado
        por las 4 esquinas seleccionadas.
        """
        if len(self.camera_points) < 4:
            return False

        poly = np.array(self.camera_points, dtype=np.int32)
        res = cv2.pointPolygonTest(poly, (float(x), float(y)), False)
        return res >= 0

    def save_to_file(self, file_path: str = "calibracion.json") -> bool:
        """Guarda los puntos y la matriz calculada en formato JSON."""
        if not self.is_calibrated or self.homography_matrix is None:
            return False

        data = {
            "target_width": self.target_width,
            "target_height": self.target_height,
            "camera_width": self.camera_width,
            "camera_height": self.camera_height,
            "camera_points": self.camera_points,
            "homography_matrix": self.homography_matrix.tolist()
        }

        try:
            with open(file_path, "w", encoding="utf-8") as f:
                json.dump(data, f, indent=4)
            return True
        except IOError:
            return False

    def load_from_file(self, file_path: str = "calibracion.json") -> bool:
        """Carga la calibración previa desde un archivo JSON."""
        if not os.path.exists(file_path):
            return False

        try:
            with open(file_path, "r", encoding="utf-8") as f:
                data = json.load(f)

            self.target_width = data.get("target_width", 1920)
            self.target_height = data.get("target_height", 1080)
            self.camera_width = data.get("camera_width")
            self.camera_height = data.get("camera_height")
            self.camera_points = [tuple(p) for p in data["camera_points"]]
            self.homography_matrix = np.array(data["homography_matrix"], dtype=np.float64)
            self.is_calibrated = True
            return True
        except (KeyError, ValueError, IOError):
            return False
