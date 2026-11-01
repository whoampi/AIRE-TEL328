"""
Pruebas unitarias para Calibración y Homografía (RF3 y Módulo 3).
"""

import os
import pytest
from src.calibracion.homography import HomographyCalibrator


def test_homography_exact_mapping():
    """Valida la precisión del mapeo proyectivo con 4 esquinas conocidas."""
    calib = HomographyCalibrator(target_width=1920, target_height=1080)

    # Coordenadas en la cámara (un trapecio proyectivo típico)
    cam_points = [
        (100.0, 100.0),   # Esquina sup izq
        (700.0, 120.0),   # Esquina sup der
        (750.0, 500.0),   # Esquina inf der
        (80.0, 480.0),    # Esquina inf izq
    ]

    ok = calib.set_points(cam_points)
    assert ok is True
    assert calib.is_calibrated is True

    # Los 4 puntos de origen deben mapear exactamente a las esquinas de la pantalla
    pt0 = calib.transform_point(100.0, 100.0)
    pt1 = calib.transform_point(700.0, 120.0)
    pt2 = calib.transform_point(750.0, 500.0)
    pt3 = calib.transform_point(80.0, 480.0)

    assert abs(pt0[0] - 0.0) < 1e-3 and abs(pt0[1] - 0.0) < 1e-3
    assert abs(pt1[0] - 1920.0) < 1e-3 and abs(pt1[1] - 0.0) < 1e-3
    assert abs(pt2[0] - 1920.0) < 1e-3 and abs(pt2[1] - 1080.0) < 1e-3
    assert abs(pt3[0] - 0.0) < 1e-3 and abs(pt3[1] - 1080.0) < 1e-3


def test_homography_save_and_load(tmp_path):
    """Valida que la calibración se guarde y cargue correctamente desde JSON."""
    json_path = str(tmp_path / "test_calib.json")
    calib1 = HomographyCalibrator(target_width=1920, target_height=1080)
    calib1.set_points([(50, 50), (500, 50), (500, 400), (50, 400)])

    assert calib1.save_to_file(json_path) is True

    calib2 = HomographyCalibrator()
    assert calib2.load_from_file(json_path) is True
    assert calib2.is_calibrated is True
    assert calib2.target_width == 1920
    assert len(calib2.camera_points) == 4
