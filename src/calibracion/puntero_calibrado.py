"""T2.1.3: índice (landmark 8) -> homografía -> estabilizador -> overlay."""

import argparse
import math
from pathlib import Path
import sys
import time

import numpy as np

try:
    from .homography import HomographyCalibrator
    from .estabilizacion_puntero import EstabilizadorPuntero
except ImportError:
    from homography import HomographyCalibrator
    from estabilizacion_puntero import EstabilizadorPuntero


CARPETA = Path(__file__).resolve().parent


def cargar_calibracion(ruta):
    """Lee el formato de T2.1.2 y rechaza matrices/dimensiones inválidas."""
    calib = HomographyCalibrator()
    try:
        if not calib.load_from_file(str(ruta)):
            raise ValueError("No se pudo leer la calibración; ejecuta calibrar_esquinas.py.")
        dimensiones = (calib.target_width, calib.target_height,
                       calib.camera_width, calib.camera_height)
        if any(type(v) is not int or v <= 1 for v in dimensiones):
            raise ValueError("La calibración debe incluir dimensiones de cámara y pantalla.")
        puntos = np.asarray(calib.camera_points, dtype=float)
        matriz = calib.homography_matrix
        if (puntos.shape != (4, 2) or not np.isfinite(puntos).all()
                or matriz.shape != (3, 3) or not np.isfinite(matriz).all()
                or np.linalg.matrix_rank(matriz) != 3):
            raise ValueError("Puntos o matriz de homografía inválidos.")
    except (TypeError, KeyError, OverflowError) as exc:
        raise ValueError("Formato de calibración inválido.") from exc
    return calib


class PunteroCalibrado:
    """Integración sin cámara ni GUI: entrada en píxeles de la cámara original."""

    def __init__(self, calibracion, pegar_bordes=False):
        """pegar_bordes=True: fuera de la zona calibrada el puntero queda en el borde
        de la pantalla (como el mouse) en vez de ocultarse."""
        self.calibracion = calibracion
        self.pegar_bordes = pegar_bordes
        self.estabilizador = EstabilizadorPuntero()

    def _proyectar_al_borde(self, punto):
        """Proyecta un punto fuera del polígono y lo recorta a la pantalla.
        Descarta puntos al otro lado de la línea de fuga de la homografía,
        donde la transformación se invierte."""
        calib = self.calibracion
        H = np.asarray(calib.homography_matrix, dtype=float)
        centro = np.mean(np.asarray(calib.camera_points, dtype=float), axis=0)
        w_centro = H[2] @ np.array([centro[0], centro[1], 1.0])
        v = H @ np.array([punto[0], punto[1], 1.0])
        if v[2] * w_centro <= 0 or abs(v[2]) < 1e-9 * abs(w_centro):
            return None
        return (min(calib.target_width - 1.0, max(0.0, v[0] / v[2])),
                min(calib.target_height - 1.0, max(0.0, v[1] / v[2])))

    def actualizar(self, punto, tam_camara, timestamp, activo=True, identidad=None):
        calib = self.calibracion
        if tuple(tam_camara) != (calib.camera_width, calib.camera_height):
            self.estabilizador.reiniciar()
            raise ValueError("Resolución de cámara distinta de la calibración; vuelve a calibrar.")
        proyectado = None
        if activo and punto is not None and all(math.isfinite(v) for v in punto):
            if calib.is_inside_projection(*punto):
                proyectado = calib.transform_point(*punto)
            elif self.pegar_bordes:
                proyectado = self._proyectar_al_borde(punto)
        estable = self.estabilizador.actualizar(
            proyectado, timestamp, activo=activo, identidad=identidad)
        if estable is None:
            return None
        # La H usa W/H en sus esquinas; el último píxel visible es W-1/H-1.
        return (min(calib.target_width - 1, max(0, estable[0])),
                min(calib.target_height - 1, max(0, estable[1])))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--calibracion', type=Path, default=CARPETA / 'calibracion.json')
    parser.add_argument('--cam', type=int, default=None)
    parser.add_argument('--modelo', type=Path, default=CARPETA.parent / 'captura/hand_landmarker.task')
    args = parser.parse_args()
    try:
        calib = cargar_calibracion(args.calibracion)
        if not args.modelo.is_file():
            raise ValueError(f'Falta el modelo: {args.modelo}')
    except ValueError as exc:
        parser.error(str(exc))
    for carpeta in ('captura', 'gestos', 'acciones'):
        sys.path.insert(0, str(CARPETA.parent / carpeta))
    import cv2
    from modulo1_cap import Modulo1Captura
    from extraccion_landmarks import ExtractorLandmarks
    from reconocimiento_posturas import reconocer_postura
    from puntero_virtual import PunteroVirtual, detectar_resolucion_pantalla

    if detectar_resolucion_pantalla() != (calib.target_width, calib.target_height):
        parser.error('La pantalla principal no coincide con el JSON. Calibra con su resolución actual.')
    captura = Modulo1Captura(indice_cam=args.cam, ancho=calib.camera_width, alto=calib.camera_height)
    extractor = None
    puntero = None
    flujo = PunteroCalibrado(calib)
    ultimo_id = -1
    ultimo_frame = time.monotonic()
    ventana = 'AIRE T2.1.3 - Indice a pantalla | Q: salir'
    try:
        extractor = ExtractorLandmarks(ruta_modelo=str(args.modelo), max_manos=1)
        puntero = PunteroVirtual(radio=12)
        if not puntero.iniciar():
            raise RuntimeError('No se pudo iniciar el puntero transparente.')
        if not captura.iniciar():
            raise RuntimeError('No se pudo iniciar la cámara; prueba --cam 0 o --cam 1.')
        cv2.namedWindow(ventana, cv2.WINDOW_NORMAL)
        while True:
            nuevo, paquete = captura.leer(ultimo_id)
            ahora = time.monotonic()
            if nuevo and paquete is not None:
                ultimo_id = paquete.id_cuadro
                ultimo_frame = ahora
                manos = extractor.procesar(paquete.frame_rgb, timestamp_ms=paquete.timestamp_ms)
                mano = manos[0] if manos else None
                postura = reconocer_postura(mano)
                salida = flujo.actualizar(
                    mano.punta_indice if mano else None, (paquete.ancho, paquete.alto),
                    ahora, activo=postura == 'PUNTERO', identidad=mano.tipo_mano if mano else None)
                if salida is None:
                    puntero.ocultar()
                else:
                    puntero.mover(round(salida[0]), round(salida[1]))
                    puntero.mostrar()
                imagen = paquete.frame_bgr.copy()
                extractor.dibujar(imagen, manos)
                cv2.polylines(imagen, [np.asarray(calib.camera_points, dtype=np.int32)],
                              True, (0, 200, 255), 2)
                texto = f'{postura} | Homografia + One Euro | {salida or "OCULTO"}'
                cv2.putText(imagen, texto, (10, 25), cv2.FONT_HERSHEY_SIMPLEX,
                            0.5, (0, 255, 0), 1)
                cv2.imshow(ventana, imagen)
            elif ahora - ultimo_frame > flujo.estabilizador.pausa_max_s:
                flujo.estabilizador.reiniciar()
                puntero.ocultar()
            else:
                time.sleep(0.002)
            if cv2.waitKey(1) & 0xFF in (ord('q'), 27):
                break
            if cv2.getWindowProperty(ventana, cv2.WND_PROP_VISIBLE) < 1:
                break
    finally:
        captura.detener()
        if extractor is not None:
            extractor.cerrar()
        if puntero is not None:
            puntero.cerrar()
        cv2.destroyAllWindows()


if __name__ == '__main__':
    main()
