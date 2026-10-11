#!/usr/bin/env python3
"""
=============================================================================
PROYECTO AIRE - SISTEMA DE CONTROL GESTUAL PARA PRESENTACIONES
PROGRAMA PRINCIPAL: DEMOSTRACIÓN INTEGRADA (MÓDULO 1 + EXTRACTOR LANDMARKS)
=============================================================================
Responsable (Tarea T1.1.1): Alonso
Propósito:
  - Demostrar la integración completa del Módulo 1 (Captura a 30 FPS no-bloqueante)
    con la extracción precisa de los 21 landmarks de la mano (MediaPipe BlazeHand).
  - Visualización interactiva en tiempo real con identificación de dedos abiertos.
  - Generación de grabaciones de prueba (.mp4) y capturas (.png).
=============================================================================
"""

import os
import sys
import time
import argparse
import threading
from datetime import datetime
import cv2
import numpy as np
import tempfile

# Configuración de rutas para paquetes locales y variables de entorno
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
PKG_DIR = os.path.join(BASE_DIR, "packages")
if os.path.exists(PKG_DIR) and PKG_DIR not in sys.path:
    sys.path.insert(0, PKG_DIR)

os.environ.setdefault("MPLCONFIGDIR", tempfile.gettempdir())
os.environ.setdefault("QT_LOGGING_RULES", "*=false")
os.environ.setdefault("OPENCV_LOG_LEVEL", "ERROR")
os.environ.setdefault("GLOG_minloglevel", "2")

# Importación de los módulos oficiales de AIRE
from modulo1_cap import Modulo1Captura, PaqueteFotograma
from extraccion_landmarks import ExtractorLandmarks, DatosMano, PuntoLandmark
from grabar_camara import GrabadorVideoAsincrono

# Alias para mantener retrocompatibilidad total con el resto del proyecto
DetectorPalma = ExtractorLandmarks


# =============================================================================
# Función Principal de Ejecución Interactiva (Máxima Fluidez y FPS)
# =============================================================================
def ejecutar_modulo_palma(indice_cam=None, ancho=1280, alto=720, grabar_al_inicio=False,
                           salida_custom=None):
    """
    Ejecuta el pipeline de adquisición e inferencia en tiempo real.
    """
    print("\n" + "=" * 65)
    print(" AIRE - CAPTURA Y LANDMARKS MEDIAPIPE (TAREA T1.1.1 - ALONSO)")
    print("=" * 65)

    print("[INFO] Inicializando Extractor de Landmarks (MediaPipe BlazeHand)...")
    try:
        extractor = ExtractorLandmarks()
    except Exception as e:
        print(f"[ERROR] Error al inicializar extractor de landmarks: {e}")
        return

    print("[INFO] Conectando hardware de cámara mediante Módulo 1 (CAP)...")
    captura = Modulo1Captura(indice_cam=indice_cam, ancho=ancho, alto=alto, fps_objetivo=30)
    if not captura.iniciar():
        print("[ERROR] No se pudo inicializar el Módulo 1 de Captura.")
        extractor.cerrar()
        return

    ancho_real = captura.ancho_real
    alto_real = captura.alto_real
    fps_guardado = captura.fps_hardware if (10.0 <= captura.fps_hardware <= 60.0) else 30.0

    estado = {
        'grabando': False,
        'grabador': None,
        'mostrar_info': True,
        'ejecutando': True
    }

    def alternar_grabacion():
        if not estado['grabando']:
            nombre_vid = salida_custom or f"captura_landmarks_{datetime.now().strftime('%Y%m%d_%H%M%S')}.mp4"
            g = GrabadorVideoAsincrono(nombre_vid, ancho_real, alto_real, fps=fps_guardado)
            if g.iniciar():
                estado['grabador'] = g
                estado['grabando'] = True
        else:
            estado['grabando'] = False
            if estado['grabador'] is not None:
                estado['grabador'].detener()
                estado['grabador'] = None

    def tomar_foto(frame):
        nombre_foto = f"foto_landmarks_{datetime.now().strftime('%Y%m%d_%H%M%S')}.png"
        cv2.imwrite(nombre_foto, frame)
        print(f"[FOTO] Guardada en: {nombre_foto}")
    nombre_ventana = "AIRE - Extraccion de Landmarks (T1.1.1 Alonso)"
    modo_gui = True
    try:
        cv2.namedWindow(nombre_ventana, cv2.WINDOW_NORMAL)
        cv2.resizeWindow(nombre_ventana, min(1280, ancho_real), min(720, alto_real))
    except Exception as e:
        print(f"[AVISO] Modo GUI no disponible ({e}).")
        modo_gui = False

    print(" Salida del sistema:")
    print("   - Módulo 1 (CAP): Matrices RGB y BGR entregadas a 30 FPS sin lag")
    print("   - Extracción de Landmarks: 21 puntos anatómicos + detección de dedos")
    print(" Controles en vivo:")
    print("   [ESPACIO] / [R]: Iniciar / Detener grabación de video (.mp4)")
    print("   [S]            : Guardar captura instantánea (.png)")
    print("   [F]            : Alternar barra de FPS y métricas")
    print("   [Q] / [ESC]    : Salir")
    print("=" * 65 + "\n")

    if grabar_al_inicio:
        alternar_grabacion()

    fps_medido = 0.0
    conteo_cuadros = 0
    t_ultimo_fps = time.time()

    # Hilo de inferencia asíncrona para garantizar >30 FPS de visualización
    lock_inf = threading.Lock()
    frame_para_inf = None
    manos_compartidas: list[DatosMano] = []
    hilo_inf_activo = True

    def bucle_inferencia():
        nonlocal manos_compartidas, frame_para_inf
        while hilo_inf_activo and estado['ejecutando']:
            f_rgb = None
            with lock_inf:
                if frame_para_inf is not None:
                    f_rgb = frame_para_inf
                    frame_para_inf = None

            if f_rgb is not None:
                # El Módulo 1 ya entrega la matriz en RGB; evitamos conversiones repetidas
                res = extractor.procesar(f_rgb, es_rgb=True)
                with lock_inf:
                    manos_compartidas = res
            else:
                time.sleep(0.001)

    t_hilo = threading.Thread(target=bucle_inferencia, daemon=True, name="Hilo-Inferencia-MediaPipe")
    t_hilo.start()

    ultimo_id_cuadro = -1

    try:
        while estado['ejecutando']:
            # Obtener el fotograma más reciente desde Módulo 1
            paquete = captura.obtener_fotograma()
            if paquete is None or paquete.id_cuadro == ultimo_id_cuadro:
                time.sleep(0.001)
                continue

            ultimo_id_cuadro = paquete.id_cuadro
            conteo_cuadros += 1

            with lock_inf:
                frame_para_inf = paquete.frame_rgb
                manos = list(manos_compartidas)

            # Matriz BGR para visualización gráfica
            frame_vista = paquete.frame_bgr.copy()

            # Renderizar esqueleto, articulaciones y nombres de dedos
            extractor.dibujar(frame_vista, manos)

            # Grabación asíncrona en disco si está activa
            if estado['grabando'] and estado['grabador'] is not None:
                estado['grabador'].escribir(frame_vista)

            # Medición de FPS en tiempo real
            t_act = time.time()
            if t_act - t_ultimo_fps >= 0.5:
                fps_medido = conteo_cuadros / (t_act - t_ultimo_fps)
                conteo_cuadros = 0
                t_ultimo_fps = t_act

            # Barra superior HUD minimalista
            if estado['mostrar_info']:
                h_v, w_v = frame_vista.shape[:2]
                cv2.rectangle(frame_vista, (0, 0), (w_v, 36), (20, 20, 20), -1)

                if estado['grabando'] and estado['grabador'] is not None:
                    col_rec = (0, 0, 255) if int(time.time() * 2) % 2 == 0 else (60, 60, 180)
                    cv2.circle(frame_vista, (18, 18), 7, col_rec, -1, cv2.LINE_AA)
                    segs = int(time.time() - estado['grabador'].tiempo_inicio)
                    m, s = divmod(segs, 60)
                    cv2.putText(frame_vista, f"REC {m:02d}:{s:02d}", (32, 23),
                                cv2.FONT_HERSHEY_SIMPLEX, 0.55, (0, 0, 255), 2, cv2.LINE_AA)
                else:
                    cv2.circle(frame_vista, (18, 18), 6, (0, 255, 0), -1, cv2.LINE_AA)
                    cv2.putText(frame_vista, "VIVO", (32, 23),
                                cv2.FONT_HERSHEY_SIMPLEX, 0.55, (0, 255, 0), 1, cv2.LINE_AA)

                n_m = len(manos)
                txt_m = f"Manos: {n_m}" if n_m > 0 else "Buscando manos..."
                cv2.putText(frame_vista, txt_m, (140, 23),
                            cv2.FONT_HERSHEY_SIMPLEX, 0.52, (200, 200, 200), 1, cv2.LINE_AA)

                txt_fps = f"{ancho_real}x{alto_real} | {fps_medido:.1f} FPS"
                cv2.putText(frame_vista, txt_fps, (w_v - 220, 23),
                            cv2.FONT_HERSHEY_SIMPLEX, 0.52, (0, 255, 200), 1, cv2.LINE_AA)

            tecla = -1
            if modo_gui:
                try:
                    cv2.imshow(nombre_ventana, frame_vista)
                    tecla = cv2.waitKey(1) & 0xFF
                except Exception:
                    modo_gui = False
            else:
                time.sleep(0.005)

            if tecla != 255 and tecla != -1:
                if tecla in [ord('q'), ord('Q'), 27]:
                    break
                elif tecla in [ord(' '), ord('r'), ord('R')]:
                    alternar_grabacion()
                elif tecla in [ord('s'), ord('S')]:
                    tomar_foto(frame_vista)
                elif tecla in [ord('f'), ord('F')]:
                    estado['mostrar_info'] = not estado['mostrar_info']

    except KeyboardInterrupt:
        pass
    finally:
        estado['ejecutando'] = False
        hilo_inf_activo = False
        if estado['grabando'] and estado['grabador'] is not None:
            estado['grabador'].detener()
        captura.detener()
        extractor.cerrar()
        if modo_gui:
            try:
                cv2.destroyAllWindows()
            except Exception:
                pass
        print("[INFO] Recursos liberados correctamente.")


def main():
    parser = argparse.ArgumentParser(
        description="AIRE T1.1.1: Demostración integrada de Módulo 1 (CAP) y Extractor de Landmarks (Alonso)."
    )
    parser.add_argument("--cam", type=int, default=None, help="Índice de cámara web.")
    parser.add_argument("--res", type=str, default="720p", choices=["480p", "720p", "1080p"], help="Resolución.")
    parser.add_argument("--grabar", action="store_true", help="Grabar video al iniciar.")
    parser.add_argument("--salida", type=str, default=None, help="Nombre del archivo de video.")
    args = parser.parse_args()

    resoluciones = {"480p": (640, 480), "720p": (1280, 720), "1080p": (1920, 1080)}
    ancho, alto = resoluciones[args.res]

    ejecutar_modulo_palma(
        indice_cam=args.cam,
        ancho=ancho,
        alto=alto,
        grabar_al_inicio=args.grabar,
        salida_custom=args.salida
    )


if __name__ == "__main__":
    main()
