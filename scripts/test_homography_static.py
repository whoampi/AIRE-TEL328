"""
Script de Evaluación y Entregable: Actividad A2.1
"Prueba de homografía con 4 puntos sobre una imagen estática."
Genera una demostración visual del cálculo de la homografía 3x3, proyectando
un punto de puntero virtual y realizando la rectificación de perspectiva.
Guarda el resultado en docs/homografia_prueba_estatica.png
"""

import os
import sys

# Asegurar que la raíz del proyecto esté en sys.path
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

import cv2
import numpy as np

from src.calibracion.homography import HomographyCalibrator


def run_static_homography_test(output_path: str = "docs/homografia_prueba_estatica.png"):
    os.makedirs(os.path.dirname(output_path), exist_ok=True)

    w_cam, h_cam = 1280, 720
    target_w, target_h = 800, 600

    # 1. Crear una imagen estática simulando una cámara apuntando a una pizarra/proyección oblicua
    scene = np.zeros((h_cam, w_cam, 3), dtype=np.uint8)
    scene[:] = (30, 32, 36)  # Fondo oscuro de la sala

    # 4 puntos del área de proyección en la imagen de la cámara (trapecio oblicuo)
    pts_cam = [
        (220.0, 140.0),  # Esquina 1: Sup. Izq
        (980.0, 90.0),   # Esquina 2: Sup. Der
        (1060.0, 580.0), # Esquina 3: Inf. Der
        (160.0, 620.0),  # Esquina 4: Inf. Izq
    ]

    # Rellenar el área de proyección con un fondo blanco/grisáceo y contenido simulado
    poly_pts = np.array(pts_cam, dtype=np.int32)
    cv2.fillPoly(scene, [poly_pts], (235, 240, 245))

    # 2. Inicializar HomographyCalibrator y calcular H
    calibrator = HomographyCalibrator(target_width=target_w, target_height=target_h)
    success = calibrator.set_points(pts_cam)
    assert success, "Fallo al calcular la matriz de homografía"

    # 3. Punto de prueba: Dedo índice apuntando en la cámara
    finger_cam = (580.0, 360.0)

    # Transformar a coordenadas de pantalla de presentación
    screen_point = calibrator.transform_point(finger_cam[0], finger_cam[1])
    assert screen_point is not None

    # 4. Rectificar la proyección a la pantalla destino para visualizar el resultado
    screen_canvas = cv2.warpPerspective(scene, calibrator.homography_matrix, (target_w, target_h))

    # Dibujar láser en la pantalla destino
    sx, sy = int(screen_point[0]), int(screen_point[1])
    cv2.circle(screen_canvas, (sx, sy), 20, (0, 0, 255), 2)
    cv2.circle(screen_canvas, (sx, sy), 8, (0, 0, 255), -1)
    cv2.circle(screen_canvas, (sx, sy), 4, (255, 255, 255), -1)
    cv2.putText(
        screen_canvas,
        f"Puntero Virtual: ({sx}, {sy})",
        (sx + 25, sy - 10),
        cv2.FONT_HERSHEY_SIMPLEX,
        0.6,
        (0, 0, 200),
        2,
        cv2.LINE_AA,
    )

    # 5. Dibujar en la vista de cámara las esquinas, polígono y el dedo
    for i in range(4):
        p1 = (int(pts_cam[i][0]), int(pts_cam[i][1]))
        p2 = (int(pts_cam[(i + 1) % 4][0]), int(pts_cam[(i + 1) % 4][1]))
        cv2.line(scene, p1, p2, (0, 200, 50), 3, cv2.LINE_AA)

    for idx, (px, py) in enumerate(pts_cam):
        pt = (int(px), int(py))
        cv2.circle(scene, pt, 16, (0, 220, 100), -1)
        cv2.circle(scene, pt, 16, (255, 255, 255), 2)
        cv2.putText(scene, str(idx + 1), (pt[0] - 6, pt[1] + 6), cv2.FONT_HERSHEY_SIMPLEX, 0.6, (0, 0, 0), 2)

    fx, fy = int(finger_cam[0]), int(finger_cam[1])
    cv2.circle(scene, (fx, fy), 12, (255, 50, 50), -1)
    cv2.circle(scene, (fx, fy), 12, (255, 255, 255), 2)
    cv2.putText(
        scene,
        f"Dedo en Camara: ({fx}, {fy})",
        (fx + 18, fy - 10),
        cv2.FONT_HERSHEY_SIMPLEX,
        0.65,
        (255, 255, 255),
        2,
        cv2.LINE_AA,
    )

    # 6. Combinar ambas vistas en un panel comparativo de presentación
    scene_resized = cv2.resize(scene, (640, 360))
    screen_resized = cv2.resize(screen_canvas, (480, 360))

    panel = np.zeros((460, 640 + 480 + 40, 3), dtype=np.uint8)
    panel[:] = (20, 24, 30)

    # Insertar títulos
    cv2.putText(panel, "1. Vista de Camara (4 esquinas seleccionadas)", (20, 40), cv2.FONT_HERSHEY_SIMPLEX, 0.7, (240, 240, 240), 2)
    cv2.putText(panel, "2. Mapeo a Pantalla Proyectada (Rectificada)", (680, 40), cv2.FONT_HERSHEY_SIMPLEX, 0.7, (240, 240, 240), 2)

    panel[60:420, 20:660] = scene_resized
    panel[60:420, 680:1160] = screen_resized

    cv2.imwrite(output_path, panel)

    print("=" * 60)
    print("ACTIVIDAD A2.1: PRUEBA DE HOMOGRAFÍA ESTÁTICA")
    print("=" * 60)
    print("Puntos de cámara:")
    for idx, p in enumerate(pts_cam):
        print(f"  Esquina {idx+1}: {p}")
    print("\nMatriz de Homografía H (3x3):")
    print(calibrator.homography_matrix)
    print(f"\nDedo en cámara: ({fx}, {fy}) -> Mapeado en pantalla: ({sx}, {sy})")
    print(f"Entregable guardado en: {output_path}")
    print("=" * 60)


if __name__ == "__main__":
    run_static_homography_test()
