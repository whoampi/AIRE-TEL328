"""
AIRE - T2.1.5: Calibración automática con marcadores ArUco
Detecta 4 marcadores ArUco proyectados en las esquinas (T2.1.4), calcula la
homografía con HomographyCalibrator y guarda calibracion.json.
Si no se detectan los 4 marcadores, recurre a la selección manual de T2.1.2
(calibrar_esquinas.py) como respaldo.
"""

import argparse
import sys
from pathlib import Path
from typing import Dict, List, Optional, Tuple

import cv2
import numpy as np

CARPETA = Path(__file__).resolve().parent
sys.path.insert(0, str(CARPETA))
sys.path.insert(0, str(CARPETA.parent / "captura"))

from homography import HomographyCalibrator

DICCIONARIOS_ARUCO = {
    "DICT_4X4_50": cv2.aruco.DICT_4X4_50,
    "DICT_4X4_100": cv2.aruco.DICT_4X4_100,
    "DICT_5X5_50": cv2.aruco.DICT_5X5_50,
    "DICT_6X6_50": cv2.aruco.DICT_6X6_50,
}

# Orden esperado por HomographyCalibrator: Sup. Izq, Sup. Der, Inf. Der, Inf. Izq
IDS_POR_DEFECTO = (0, 1, 2, 3)


def detectar_esquinas_aruco(
    imagen: np.ndarray,
    diccionario_nombre: str = "DICT_4X4_50",
    ids_esquinas: Tuple[int, int, int, int] = IDS_POR_DEFECTO,
) -> Tuple[Optional[List[Tuple[float, float]]], Dict[int, np.ndarray]]:
    """
    Detecta los 4 marcadores ArUco en `imagen` y devuelve sus esquinas exteriores
    en el orden [Sup. Izq, Sup. Der, Inf. Der, Inf. Izq].

    Retorna:
        (puntos, detectados): `puntos` es la lista de 4 tuplas (x, y) si se
        encontraron los 4 IDs esperados, o None si falta alguno. `detectados`
        mapea cada ID encontrado a sus 4 esquinas (4, 2).
    """
    if diccionario_nombre not in DICCIONARIOS_ARUCO:
        raise ValueError(f"Diccionario ArUco no soportado: {diccionario_nombre}")

    diccionario = cv2.aruco.getPredefinedDictionary(DICCIONARIOS_ARUCO[diccionario_nombre])
    gris = cv2.cvtColor(imagen, cv2.COLOR_BGR2GRAY) if imagen.ndim == 3 else imagen

    # Primer intento con parámetros estándar; si faltan marcadores (ej. bajo contraste o
    # reflejos de proyector), segundo intento con parámetros tolerantes.
    params_tolerantes = cv2.aruco.DetectorParameters()
    params_tolerantes.adaptiveThreshWinSizeMin = 5
    params_tolerantes.adaptiveThreshWinSizeMax = 45
    params_tolerantes.adaptiveThreshWinSizeStep = 5
    params_tolerantes.polygonalApproxAccuracyRate = 0.08
    params_tolerantes.perspectiveRemoveIgnoredMarginPerCell = 0.2
    params_tolerantes.errorCorrectionRate = 0.8

    detectados: Dict[int, np.ndarray] = {}
    for params in (cv2.aruco.DetectorParameters(), params_tolerantes):
        detector = cv2.aruco.ArucoDetector(diccionario, params)
        esquinas, ids, _ = detector.detectMarkers(gris)
        if ids is not None:
            for marker_corners, marker_id in zip(esquinas, ids.flatten()):
                detectados.setdefault(int(marker_id), marker_corners[0])
        if all(mid in detectados for mid in ids_esquinas):
            break

    if not all(mid in detectados for mid in ids_esquinas):
        return None, detectados

    # En OpenCV ArUco, las 4 esquinas de cada marcador vienen en orden:
    # 0: Sup. Izq, 1: Sup. Der, 2: Inf. Der, 3: Inf. Izq.
    # Tomamos la esquina exterior correspondiente a cada posición de la pantalla.
    puntos: List[Tuple[float, float]] = []
    for idx_esquina, mid in enumerate(ids_esquinas):
        pt = detectados[mid][idx_esquina]
        puntos.append((float(pt[0]), float(pt[1])))

    return puntos, detectados


def completar_esquinas_parciales(
    detectados: Dict[int, np.ndarray],
    ids_esquinas: Tuple[int, int, int, int] = IDS_POR_DEFECTO,
) -> Optional[Tuple[List[Tuple[float, float]], int]]:
    """
    Si se detectaron exactamente 3 de los 4 marcadores, conserva las 3 esquinas
    exactas y estima la esquina faltante por paralelogramo (p_adj1 + p_adj2 - p_opuesta)
    para pre-ubicar el respaldo manual T2.1.2.

    Retorna (puntos, indice_estimado) o None si faltan más de 1 marcador.
    """
    presentes = [i for i, mid in enumerate(ids_esquinas) if mid in detectados]
    if len(presentes) != 3:
        return None

    faltante = next(i for i in range(4) if i not in presentes)
    pts: List[Optional[Tuple[float, float]]] = [None] * 4
    for i in presentes:
        pt = detectados[ids_esquinas[i]][i]
        pts[i] = (float(pt[0]), float(pt[1]))

    adj1 = pts[(faltante - 1) % 4]
    adj2 = pts[(faltante + 1) % 4]
    opuesto = pts[(faltante + 2) % 4]
    pts[faltante] = (
        adj1[0] + adj2[0] - opuesto[0],
        adj1[1] + adj2[1] - opuesto[1],
    )
    return [p for p in pts if p is not None], faltante


def calibrar_desde_imagen(
    imagen: np.ndarray,
    ancho: int = 1920,
    alto: int = 1080,
    diccionario_nombre: str = "DICT_4X4_50",
    ids_esquinas: Tuple[int, int, int, int] = IDS_POR_DEFECTO,
) -> Optional[HomographyCalibrator]:
    """
    Intenta calibrar la homografía automáticamente desde una imagen usando ArUco.
    Retorna el HomographyCalibrator calibrado o None si no se detectaron los 4 marcadores.
    """
    puntos, _ = detectar_esquinas_aruco(
        imagen, diccionario_nombre=diccionario_nombre, ids_esquinas=ids_esquinas
    )
    if puntos is None:
        return None

    calib = HomographyCalibrator(target_width=ancho, target_height=alto)
    calib.camera_height, calib.camera_width = imagen.shape[:2]
    if not calib.set_points(puntos):
        return None
    return calib


def lanzar_respaldo_manual(ancho: int, alto: int, camara: Optional[int], imagen: Optional[str], salida: str) -> None:
    """Ejecuta la calibración manual de T2.1.2 como respaldo."""
    import calibrar_esquinas

    argv_original = sys.argv
    try:
        args = ["calibrar_esquinas.py", "--ancho", str(ancho), "--alto", str(alto), "--salida", salida]
        if camara is not None:
            args.extend(["--camara", str(camara)])
        if imagen is not None:
            args.extend(["--imagen", imagen])
        sys.argv = args
        calibrar_esquinas.main()
    finally:
        sys.argv = argv_original


def main() -> None:
    parser = argparse.ArgumentParser(description="Calibración automática con ArUco (T2.1.5)")
    parser.add_argument("--ancho", type=int, default=1920, help="Ancho de la pantalla de presentación")
    parser.add_argument("--alto", type=int, default=1080, help="Alto de la pantalla de presentación")
    parser.add_argument("--camara", type=int, default=None, help="Índice de cámara")
    parser.add_argument("--imagen", type=str, default=None, help="Imagen fija en vez de cámara")
    parser.add_argument("--diccionario", type=str, default="DICT_4X4_50", choices=list(DICCIONARIOS_ARUCO.keys()))
    parser.add_argument("--ids", type=int, nargs=4, default=list(IDS_POR_DEFECTO),
                        metavar=("TL", "TR", "BR", "BL"), help="IDs ArUco de las 4 esquinas")
    parser.add_argument("--salida", type=str, default=str(CARPETA / "calibracion.json"))
    args = parser.parse_args()

    ids_esquinas = tuple(args.ids)

    if args.imagen:
        frame = cv2.imread(args.imagen)
        if frame is None:
            print(f"ERROR: no se pudo leer la imagen {args.imagen}")
            return
        calib = calibrar_desde_imagen(
            frame, ancho=args.ancho, alto=args.alto,
            diccionario_nombre=args.diccionario, ids_esquinas=ids_esquinas
        )
        if calib is not None:
            calib.save_to_file(args.salida)
            print(f"[T2.1.5] Calibración ArUco exitosa. Guardada en {args.salida}")
            return
        print("[T2.1.5] No se detectaron los 4 marcadores ArUco. Pasando a respaldo manual (T2.1.2)...")
        lanzar_respaldo_manual(args.ancho, args.alto, args.camara, args.imagen, args.salida)
        return

    from modulo1_cap import Modulo1Captura
    captura = Modulo1Captura(indice_cam=args.camara)
    if not captura.iniciar():
        print("ERROR: no se pudo abrir la cámara")
        return

    print("[T2.1.5] Buscando 4 marcadores ArUco... Presiona 'm' para respaldo manual (T2.1.2) o 'q' para salir.")
    usar_manual = False
    ultimo_id = -1
    try:
        while True:
            nuevo, paquete = captura.leer(ultimo_id)
            if not nuevo or paquete is None:
                cv2.waitKey(5)
                continue
            ultimo_id, frame = paquete.id_cuadro, paquete.frame_bgr

            puntos, detectados = detectar_esquinas_aruco(
                frame, diccionario_nombre=args.diccionario, ids_esquinas=ids_esquinas
            )
            vista = frame.copy()
            cv2.putText(
                vista,
                f"ArUco detectados: {len(detectados)}/4  (m=manual T2.1.2, q=salir)",
                (10, 30), cv2.FONT_HERSHEY_SIMPLEX, 0.7, (0, 255, 255), 2, cv2.LINE_AA
            )
            cv2.imshow("AIRE - Calibracion ArUco T2.1.5", vista)

            if puntos is not None:
                calib = HomographyCalibrator(target_width=args.ancho, target_height=args.alto)
                calib.camera_height, calib.camera_width = frame.shape[:2]
                if calib.set_points(puntos):
                    calib.save_to_file(args.salida)
                    print(f"[T2.1.5] Calibración ArUco exitosa. Guardada en {args.salida}")
                    break

            tecla = cv2.waitKey(1) & 0xFF
            if tecla == ord("m"):
                usar_manual = True
                break
            if tecla in (ord("q"), 27):
                break
    finally:
        captura.detener()
        cv2.destroyAllWindows()

    if usar_manual:
        lanzar_respaldo_manual(args.ancho, args.alto, args.camara, None, args.salida)


if __name__ == "__main__":
    main()
