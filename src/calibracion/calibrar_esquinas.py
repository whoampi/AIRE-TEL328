"""
AIRE - T2.1.2: Calibración de la proyección con 4 esquinas
Responsable: Juan Pablo Prieto

Muestra la imagen de la cámara y permite marcar con el mouse las 4 esquinas
de la proyección. Con ellas calcula la homografía (HomographyCalibrator de
Benjamín) y la guarda en un JSON que luego usa T2.1.3 para llevar la punta
del índice a coordenadas de pantalla.

Controles:
  clic izquierdo  marcar esquina (en cualquier orden, se ordenan solas)
  z               deshacer la última esquina
  r               borrar todas las esquinas
  s               guardar la calibración
  q / Esc         salir

Ejemplos (desde la raíz del repo):
  python src/calibracion/calibrar_esquinas.py
  python src/calibracion/calibrar_esquinas.py --ancho 1366 --alto 768
  python src/calibracion/calibrar_esquinas.py --imagen foto_proyeccion.jpg
"""

import argparse
import sys
import time
from pathlib import Path

import cv2
import numpy as np

CARPETA = Path(__file__).resolve().parent
sys.path.insert(0, str(CARPETA))
sys.path.insert(0, str(CARPETA.parent / "captura"))  # módulo de captura de Alonso

from homography import HomographyCalibrator

VENTANA = "AIRE - Calibracion T2.1.2"
VENTANA_VISTA = "Vista rectificada"
NOMBRES = ["Sup. Izq", "Sup. Der", "Inf. Der", "Inf. Izq"]


def ordenar_esquinas(puntos):
    """
    Ordena 4 puntos como espera HomographyCalibrator:
    superior izquierda, superior derecha, inferior derecha, inferior izquierda.
    Se ordenan por ángulo alrededor del centro, empezando por la esquina
    más cercana al origen (x + y mínimo).
    """
    pts = np.array(puntos, dtype=np.float32)
    centro = pts.mean(axis=0)
    angulos = np.arctan2(pts[:, 1] - centro[1], pts[:, 0] - centro[0])
    pts = pts[np.argsort(angulos)]  # sentido horario en la imagen (y hacia abajo)
    inicio = int(np.argmin(pts.sum(axis=1)))
    pts = np.roll(pts, -inicio, axis=0)
    return [(float(x), float(y)) for x, y in pts]


def dibujar(imagen, puntos, calibrado):
    """Dibuja las esquinas marcadas, el contorno y la ayuda en pantalla."""
    salida = imagen.copy()
    color = (0, 200, 0) if calibrado else (0, 200, 255)

    if len(puntos) >= 2:
        poly = np.array(puntos, dtype=np.int32)
        cv2.polylines(salida, [poly], len(puntos) == 4, color, 2, cv2.LINE_AA)

    for i, (x, y) in enumerate(puntos):
        p = (int(x), int(y))
        cv2.circle(salida, p, 7, color, -1)
        cv2.circle(salida, p, 7, (255, 255, 255), 1)
        texto = NOMBRES[i] if calibrado else str(i + 1)
        cv2.putText(salida, texto, (p[0] + 10, p[1] - 10),
                    cv2.FONT_HERSHEY_SIMPLEX, 0.6, color, 2, cv2.LINE_AA)

    if calibrado:
        ayuda = "Listo: s=guardar  z=deshacer  r=borrar  q=salir"
    else:
        ayuda = f"Marca las 4 esquinas de la proyeccion ({len(puntos)}/4)  z=deshacer  q=salir"
    # Banda de fondo solida en vez de un contorno negro grueso: con FONT_HERSHEY_SIMPLEX
    # a esta escala, un trazo negro mas grueso que el blanco funde letras contiguas entre
    # si y el texto queda ilegible. La banda se lee igual con cualquier fondo de camara.
    fuente, escala, grosor = cv2.FONT_HERSHEY_SIMPLEX, 0.6, 1
    (ancho_texto, alto_texto), base = cv2.getTextSize(ayuda, fuente, escala, grosor)
    x, y = 10, 25
    cv2.rectangle(salida, (x - 5, y - alto_texto - 7), (x + ancho_texto + 5, y + base + 4),
                  (0, 0, 0), -1)
    cv2.putText(salida, ayuda, (x, y), fuente, escala, (255, 255, 255), grosor, cv2.LINE_AA)
    return salida


def main():
    parser = argparse.ArgumentParser(description="Calibración de 4 esquinas (T2.1.2)")
    parser.add_argument("--ancho", type=int, default=1920, help="Ancho de la pantalla de presentación")
    parser.add_argument("--alto", type=int, default=1080, help="Alto de la pantalla de presentación")
    parser.add_argument("--camara", type=int, default=None, help="Índice de cámara (por defecto, automático)")
    parser.add_argument("--imagen", type=str, default=None, help="Calibrar sobre una imagen fija en vez de la cámara")
    parser.add_argument("--salida", type=str, default=str(CARPETA / "calibracion.json"),
                        help="Archivo JSON donde se guarda la calibración")
    args = parser.parse_args()

    calib = HomographyCalibrator(target_width=args.ancho, target_height=args.alto)
    puntos = []

    # Si ya existe una calibración, se muestra para revisarla o rehacerla.
    previa = HomographyCalibrator()
    if previa.load_from_file(args.salida) and (previa.target_width, previa.target_height) == (args.ancho, args.alto):
        puntos = list(previa.camera_points)
        print(f"[CALIB] Calibración previa cargada desde {args.salida}")

    # Fuente de imagen: foto fija o cámara (Modulo1Captura de Alonso).
    captura = None
    if args.imagen:
        imagen_fija = cv2.imread(args.imagen)
        if imagen_fija is None:
            print(f"ERROR: no se pudo leer la imagen {args.imagen}")
            return
    else:
        from modulo1_cap import Modulo1Captura
        captura = Modulo1Captura(indice_cam=args.camara)
        if not captura.iniciar():
            print("ERROR: no se pudo iniciar la cámara.")
            return

    def al_hacer_clic(evento, x, y, flags, param):
        if evento == cv2.EVENT_LBUTTONDOWN and len(puntos) < 4:
            puntos.append((float(x), float(y)))
            if len(puntos) == 4:
                puntos[:] = ordenar_esquinas(puntos)

    # WINDOW_AUTOSIZE: las coordenadas del clic coinciden con los píxeles de la imagen.
    cv2.namedWindow(VENTANA, cv2.WINDOW_AUTOSIZE)
    cv2.setMouseCallback(VENTANA, al_hacer_clic)

    ultimo_id, cuadro = -1, None
    vista_abierta = False
    try:
        while True:
            if captura is None:
                cuadro = imagen_fija
            else:
                nuevo, paquete = captura.leer(ultimo_id)
                if nuevo and paquete is not None:
                    ultimo_id, cuadro = paquete.id_cuadro, paquete.frame_bgr
            if cuadro is None:
                time.sleep(0.01)
                continue

            calibrado = len(puntos) == 4 and calib.set_points(puntos)
            cv2.imshow(VENTANA, dibujar(cuadro, puntos, calibrado))

            # Vista rectificada: cómo queda la proyección "vista de frente" con la H calculada.
            if calibrado:
                rect = cv2.warpPerspective(cuadro, calib.homography_matrix, (args.ancho, args.alto))
                cv2.imshow(VENTANA_VISTA, cv2.resize(rect, (640, int(640 * args.alto / args.ancho))))
                vista_abierta = True
            elif vista_abierta:
                cv2.destroyWindow(VENTANA_VISTA)
                vista_abierta = False

            tecla = cv2.waitKey(15) & 0xFF
            if tecla in (ord("q"), 27):
                break
            elif tecla == ord("z") and puntos:
                puntos.pop()
            elif tecla == ord("r"):
                puntos.clear()
            elif tecla == ord("s"):
                if not calibrado:
                    print("[CALIB] Faltan esquinas: marca las 4 antes de guardar.")
                    continue
                calib.camera_height, calib.camera_width = cuadro.shape[:2]
                if calib.save_to_file(args.salida):
                    print(f"[CALIB] Calibración guardada en {args.salida}")
                    print(np.array2string(calib.homography_matrix, precision=4))
                else:
                    print("[CALIB] ERROR: no se pudo guardar la calibración.")
    finally:
        if captura is not None:
            captura.detener()
        cv2.destroyAllWindows()


if __name__ == "__main__":
    main()
