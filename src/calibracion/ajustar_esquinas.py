"""
AIRE - Editor interactivo de 4 esquinas (arrastrar con el mouse)
Inicializa las 4 esquinas automáticamente si detecta ArUco (T2.1.5) o con un
rectángulo por defecto, y permite arrastrar cada esquina con el mouse para
ajustar la homografía en tiempo real y guardarla en calibracion.json.

Controles:
  clic + arrastrar  mover la esquina más cercana
  s                 guardar calibracion.json
  r                 reiniciar esquinas
  q / Esc           salir
"""

import argparse
import sys
from pathlib import Path

import cv2
import numpy as np

CARPETA = Path(__file__).resolve().parent
sys.path.insert(0, str(CARPETA))

from calibrar_aruco import detectar_esquinas_aruco
from homography import HomographyCalibrator

VENTANA = "AIRE - Ajustar 4 esquinas (arrastrar)"
NOMBRES = ["Sup. Izq", "Sup. Der", "Inf. Der", "Inf. Izq"]
RADIO_AGARRE = 22


def esquinas_iniciales(imagen: np.ndarray):
    """Intenta detectar ArUco; si no, crea un rectángulo centrado por defecto."""
    puntos, _ = detectar_esquinas_aruco(imagen)
    if puntos is not None:
        return [list(p) for p in puntos], "ArUco detectado"

    h, w = imagen.shape[:2]
    mx, my = int(w * 0.2), int(h * 0.15)
    return [
        [float(mx), float(my)],
        [float(w - mx), float(my)],
        [float(w - mx), float(h - my)],
        [float(mx), float(h - my)],
    ], "Manual (arrastra las esquinas)"


def dibujar(imagen: np.ndarray, puntos, activo: int, estado: str) -> np.ndarray:
    salida = imagen.copy()
    poly = np.array(puntos, dtype=np.int32)
    cv2.polylines(salida, [poly], True, (0, 220, 0), 2, cv2.LINE_AA)

    for i, (x, y) in enumerate(puntos):
        p = (int(x), int(y))
        color = (0, 140, 255) if i == activo else (0, 220, 0)
        cv2.circle(salida, p, 9, color, -1)
        cv2.circle(salida, p, 9, (255, 255, 255), 2)
        cv2.putText(salida, NOMBRES[i], (p[0] + 12, p[1] - 10),
                    cv2.FONT_HERSHEY_SIMPLEX, 0.55, color, 2, cv2.LINE_AA)

    ayuda = f"{estado} | Arrastra esquinas | s=guardar  r=reiniciar  q=salir"
    cv2.rectangle(salida, (5, 5), (min(salida.shape[1] - 5, 760), 34), (0, 0, 0), -1)
    cv2.putText(salida, ayuda, (10, 26), cv2.FONT_HERSHEY_SIMPLEX, 0.55,
                (255, 255, 255), 1, cv2.LINE_AA)
    return salida


def main() -> None:
    parser = argparse.ArgumentParser(description="Editor interactivo de 4 esquinas")
    parser.add_argument("--imagen", required=True, help="Ruta a la imagen de prueba")
    parser.add_argument("--ancho", type=int, default=1920)
    parser.add_argument("--alto", type=int, default=1080)
    parser.add_argument("--salida", type=str, default=str(CARPETA / "calibracion.json"))
    args = parser.parse_args()

    imagen = cv2.imread(args.imagen)
    if imagen is None:
        print(f"ERROR: no se pudo leer {args.imagen}")
        return

    puntos, estado = esquinas_iniciales(imagen)
    calib = HomographyCalibrator(target_width=args.ancho, target_height=args.alto)
    calib.camera_height, calib.camera_width = imagen.shape[:2]
    calib.set_points([tuple(p) for p in puntos])

    arrastrando = -1

    def on_mouse(event, x, y, flags, param):
        nonlocal arrastrando
        if event == cv2.EVENT_LBUTTONDOWN:
            dists = [np.hypot(x - px, y - py) for px, py in puntos]
            idx = int(np.argmin(dists))
            if dists[idx] <= RADIO_AGARRE:
                arrastrando = idx
        elif event == cv2.EVENT_MOUSEMOVE and arrastrando != -1:
            puntos[arrastrando] = [float(x), float(y)]
            calib.set_points([tuple(p) for p in puntos])
        elif event == cv2.EVENT_LBUTTONUP:
            arrastrando = -1

    cv2.namedWindow(VENTANA, cv2.WINDOW_NORMAL)
    cv2.setMouseCallback(VENTANA, on_mouse)

    while True:
        cv2.imshow(VENTANA, dibujar(imagen, puntos, arrastrando, estado))
        tecla = cv2.waitKey(20) & 0xFF
        if tecla == ord("s"):
            calib.save_to_file(args.salida)
            print(f"[OK] Calibración guardada en {args.salida}")
        elif tecla == ord("r"):
            puntos, estado = esquinas_iniciales(imagen)
            calib.set_points([tuple(p) for p in puntos])
        elif tecla in (ord("q"), 27):
            break

    cv2.destroyAllWindows()


if __name__ == "__main__":
    main()
