"""Pruebas unitarias para T2.1.5 (calibración automática con ArUco)."""

import sys
import unittest
from pathlib import Path

import cv2
import numpy as np

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ / "src" / "calibracion"))

from calibrar_aruco import calibrar_desde_imagen, completar_esquinas_parciales, detectar_esquinas_aruco


def _crear_imagen_con_arucos(ids=(0, 1, 2, 3), ancho=1280, alto=720, tam_marker=100):
    """Genera una imagen sintética blanca con marcadores ArUco en las 4 esquinas."""
    img = np.full((alto, ancho, 3), 255, dtype=np.uint8)
    diccionario = cv2.aruco.getPredefinedDictionary(cv2.aruco.DICT_4X4_50)
    margen = 40
    posiciones = [
        (margen, margen),
        (ancho - margen - tam_marker, margen),
        (ancho - margen - tam_marker, alto - margen - tam_marker),
        (margen, alto - margen - tam_marker),
    ]
    for marker_id, (x, y) in zip(ids, posiciones):
        if marker_id is None:
            continue
        marker = cv2.aruco.generateImageMarker(diccionario, marker_id, tam_marker)
        marker_bgr = cv2.cvtColor(marker, cv2.COLOR_GRAY2BGR)
        img[y : y + tam_marker, x : x + tam_marker] = marker_bgr
    return img


class TestCalibrarAruco(unittest.TestCase):
    def test_detecta_cuatro_marcadores_y_calcula_homografia(self):
        img = _crear_imagen_con_arucos(ids=(0, 1, 2, 3))
        puntos, detectados = detectar_esquinas_aruco(img)
        self.assertIsNotNone(puntos)
        self.assertEqual(len(puntos), 4)
        self.assertEqual(set(detectados.keys()), {0, 1, 2, 3})

        calib = calibrar_desde_imagen(img, ancho=1920, alto=1080)
        self.assertIsNotNone(calib)
        self.assertTrue(calib.is_calibrated)
        # La esquina superior izquierda del marcador 0 está en (40, 40) -> debe mapear cerca de (0, 0)
        x_p, y_p = calib.transform_point(40.0, 40.0)
        self.assertAlmostEqual(x_p, 0.0, delta=2.0)
        self.assertAlmostEqual(y_p, 0.0, delta=2.0)

    def test_retorna_none_si_falta_un_marcador(self):
        img = _crear_imagen_con_arucos(ids=(0, 1, None, 3))
        puntos, detectados = detectar_esquinas_aruco(img)
        self.assertIsNone(puntos)
        self.assertEqual(set(detectados.keys()), {0, 1, 3})
        self.assertIsNone(calibrar_desde_imagen(img))

        parcial = completar_esquinas_parciales(detectados)
        self.assertIsNotNone(parcial)
        pts_est, idx_est = parcial
        self.assertEqual(idx_est, 2)
        # Esquina Inf. Der estimada debe estar cerca de (1280 - 40, 720 - 40) = (1240, 680)
        self.assertAlmostEqual(pts_est[2][0], 1240.0, delta=3.0)
        self.assertAlmostEqual(pts_est[2][1], 680.0, delta=3.0)


if __name__ == "__main__":
    unittest.main()
