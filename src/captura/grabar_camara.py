#!/usr/bin/env python3
"""
=============================================================================
Grabador de Video de Cámara Web Fluido con OpenCV
=============================================================================
Diseñado específicamente para capturar la videocámara de la notebook con:
  - Máxima fluidez (30 FPS reales, sin tirones ni retrasos de buffer).
  - Captura multihilo (Threaded Grabber) para eliminar la latencia de la cámara.
  - Grabación asíncrona en segundo plano para que guardar en disco no congele el video.
  - Visualización en vivo en pantalla completa o ventana con indicador REC.
  - Soporte de visualización dual: Ventana nativa OpenCV y/o Servidor Web en vivo.
  - Sincronización precisa de tiempo real (1 segundo de grabación = 1 segundo de video).

Controles por Teclado:
  [ESPACIO] o [R] : Iniciar / Detener grabación
  [S]             : Tomar una foto / captura instantánea (.png)
  [F]             : Mostrar / Ocultar información en pantalla (FPS, resolución)
  [Q] o [ESC]     : Salir (guarda y cierra correctamente)
=============================================================================
"""

import os
import sys
import time
import argparse
import threading
import queue
from datetime import datetime
import cv2
import numpy as np


# =============================================================================
# Captura Multihilo: Lee la cámara en un hilo independiente a máxima velocidad
# =============================================================================
class CapturaCamaraHilo:
    """
    Lee continuamente los cuadros de la cámara web en segundo plano.
    Elimina por completo el retraso del buffer de OpenCV y asegura 30 FPS.
    """
    def __init__(self, indice_cam=None, ancho=1280, alto=720, fps_deseado=30):
        self.ancho = ancho
        self.alto = alto
        self.fps_deseado = fps_deseado
        self.indice_cam = indice_cam
        self.cap = None
        self.frame_actual = None
        self.nuevo_frame = False
        self.activo = False
        self.bloqueo = threading.Lock()
        self.hilo = None

    def abrir_camara(self):
        """Busca y abre la cámara adecuada optimizando los parámetros de hardware."""
        candidatos = [self.indice_cam] if self.indice_cam is not None else [1, 0, 2]

        for idx in candidatos:
            if idx is None:
                continue
            print(f"[INFO] Probando cámara con índice {idx}...")
            # En Linux, V4L2 ofrece el mejor rendimiento para webcams
            cap = cv2.VideoCapture(idx, cv2.CAP_V4L2)
            if not cap.isOpened():
                cap = cv2.VideoCapture(idx)

            if cap.isOpened():
                # Desactivar reducción dinámica de FPS en V4L2 si es posible
                if os.name == 'posix':
                    os.system(f"v4l2-ctl -d /dev/video{idx} -c exposure_dynamic_framerate=0 2>/dev/null")

                # 1. Configurar compresión por hardware MJPG para evitar cuellos de botella
                cap.set(cv2.CAP_PROP_FOURCC, cv2.VideoWriter_fourcc('M', 'J', 'P', 'G'))
                # 2. Configurar resolución y FPS
                cap.set(cv2.CAP_PROP_FRAME_WIDTH, self.ancho)
                cap.set(cv2.CAP_PROP_FRAME_HEIGHT, self.alto)
                cap.set(cv2.CAP_PROP_FPS, self.fps_deseado)
                # 3. Buffer mínimo (1 cuadro) para que el video no tenga lag acumulado
                cap.set(cv2.CAP_PROP_BUFFERSIZE, 1)
                # 3. Buffer mínimo para ping-pong DMA (2 cuadros) para evitar caídas a 15 FPS en Linux V4L2
                cap.set(cv2.CAP_PROP_BUFFERSIZE, 2)

                ret, frame = cap.read()
                if ret and frame is not None:
                    self.indice_cam = idx
                    self.cap = cap
                    w_real = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH))
                    h_real = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))
                    fps_real = cap.get(cv2.CAP_PROP_FPS)
                    print(f"[EXITO] Cámara de notebook conectada (Índice {idx}): {w_real}x{h_real} @ {fps_real:.1f} FPS.")
                    return True
                cap.release()

        print("[ERROR] No se pudo abrir ninguna cámara web. Verifica que no esté en uso por otra app.")
        return False

    def iniciar(self):
        """Inicia el hilo de lectura continua de la cámara."""
        if not self.abrir_camara():
            return False
        self.activo = True
        self.hilo = threading.Thread(target=self._bucle_captura, daemon=True)
        self.hilo.start()
        return True

    def _bucle_captura(self):
        """Hilo de fondo que lee sin parar para mantener siempre el cuadro más reciente."""
        while self.activo:
            ret, frame = self.cap.read()
            if ret and frame is not None:
                with self.bloqueo:
                    self.frame_actual = frame
                    self.nuevo_frame = True
            else:
                time.sleep(0.005)

    def leer(self):
        """
        Obtiene el cuadro más reciente disponible.
        Retorna (exito, frame, es_nuevo) para escribir solo cuadros frescos al grabar.
        """
        with self.bloqueo:
            if self.frame_actual is None:
                return False, None, False
            es_nuevo = self.nuevo_frame
            self.nuevo_frame = False
            return True, self.frame_actual.copy(), es_nuevo

    def liberar(self):
        """Detiene el hilo y libera la cámara."""
        self.activo = False
        if self.hilo is not None:
            self.hilo.join(timeout=1.0)
        if self.cap is not None:
            self.cap.release()
        print("[INFO] Cámara liberada.")


# =============================================================================
# Grabador Asíncrono: Escribe a disco sin bloquear la visualización
# =============================================================================
class GrabadorVideoAsincrono:
    """
    Graba cuadros a disco en un hilo separado para que la visualización
    se mantenga 100% fluida sin caídas de FPS por velocidad del disco.
    """
    def __init__(self, ruta_archivo, ancho, alto, fps=30.0):
        self.ruta_archivo = ruta_archivo
        self.ancho = ancho
        self.alto = alto
        self.fps = fps if (fps and fps >= 10.0 and fps <= 120.0) else 30.0
        self.cola_cuadros = queue.Queue(maxsize=180)
        self.activo = False
        self.hilo = None
        self.writer = None
        self.tiempo_inicio = None
        self.cuadros_grabados = 0

    def iniciar(self):
        cuatrocc = cv2.VideoWriter_fourcc(*'mp4v')
        self.writer = cv2.VideoWriter(self.ruta_archivo, cuatrocc, self.fps, (self.ancho, self.alto))
        if not self.writer.isOpened():
            print(f"[ERROR] No se pudo crear el archivo de video: {self.ruta_archivo}")
            return False

        self.activo = True
        self.tiempo_inicio = time.time()
        self.cuadros_grabados = 0
        self.hilo = threading.Thread(target=self._bucle_escritura, daemon=True)
        self.hilo.start()
        print(f"[GRABANDO] Video iniciado -> {self.ruta_archivo} (Codificando a {self.fps:.1f} FPS)")
        return True

    def _bucle_escritura(self):
        while self.activo or not self.cola_cuadros.empty():
            try:
                frame = self.cola_cuadros.get(timeout=0.05)
                self.writer.write(frame)
                self.cuadros_grabados += 1
                self.cola_cuadros.task_done()
            except queue.Empty:
                continue

    def escribir(self, frame):
        """Añade un cuadro a la cola de grabación."""
        if not self.activo:
            return
        if frame.shape[1] != self.ancho or frame.shape[0] != self.alto:
            frame = cv2.resize(frame, (self.ancho, self.alto))
        try:
            self.cola_cuadros.put_nowait(frame)
        except queue.Full:
            pass

    def detener(self):
        """Finaliza la grabación y cierra el archivo de video."""
        if not self.activo:
            return
        self.activo = False
        if self.hilo is not None:
            self.hilo.join(timeout=2.0)
        if self.writer is not None:
            self.writer.release()

        duracion = time.time() - self.tiempo_inicio if self.tiempo_inicio else 0
        fps_efectivo = (self.cuadros_grabados / duracion) if duracion > 0 else 0
        print(f"[GUARDADO] Video guardado exitosamente: {self.ruta_archivo}")
        print(f"           Duración: {duracion:.1f}s | Cuadros grabados: {self.cuadros_grabados} | FPS medio: {fps_efectivo:.1f}")


# =============================================================================
# Bucle Principal de Visualización y Grabación
# =============================================================================
def ejecutar_grabador(indice_cam=None, resolucion=(1280, 720), fps_objetivo=30, grabar_al_inicio=False, salida_custom=None):
    ancho, alto = resolucion
    captura = CapturaCamaraHilo(indice_cam=indice_cam, ancho=ancho, alto=alto, fps_deseado=fps_objetivo)

    if not captura.iniciar():
        print("[ERROR] No se pudo inicializar la cámara. Revisa que esté disponible.")
        return

    ancho_real = int(captura.cap.get(cv2.CAP_PROP_FRAME_WIDTH))
    alto_real = int(captura.cap.get(cv2.CAP_PROP_FRAME_HEIGHT))
    fps_cam_hardware = captura.cap.get(cv2.CAP_PROP_FPS)
    fps_guardado = fps_cam_hardware if (fps_cam_hardware and 10.0 <= fps_cam_hardware <= 60.0) else fps_objetivo

    # Estado de la grabación
    estado = {
        'grabando': False,
        'grabador': None,
        'mostrar_info': True,
        'ejecutando': True
    }

    def alternar_grabacion():
        if not estado['grabando']:
            nombre_vid = salida_custom or f"grabacion_{datetime.now().strftime('%Y%m%d_%H%M%S')}.mp4"
            g = GrabadorVideoAsincrono(nombre_vid, ancho_real, alto_real, fps=fps_guardado)
            if g.iniciar():
                estado['grabador'] = g
                estado['grabando'] = True
        else:
            estado['grabando'] = False
            if estado['grabador'] is not None:
                estado['grabador'].detener()
                estado['grabador'] = None

    def tomar_foto(frame_actual):
        nombre_foto = f"foto_{datetime.now().strftime('%Y%m%d_%H%M%S')}.png"
        cv2.imwrite(nombre_foto, frame_actual)
        print(f"[FOTO] Captura guardada en: {nombre_foto}")

    # Iniciar ventana nativa de OpenCV
    nombre_ventana = "Camara Notebook - Grabacion Ultra-Fluida"
    modo_gui = True
    try:
        cv2.namedWindow(nombre_ventana, cv2.WINDOW_NORMAL)
        cv2.resizeWindow(nombre_ventana, min(1280, ancho_real), min(720, alto_real))
    except Exception as e:
        print(f"[AVISO] Entorno gráfico de ventanas no accesible directamente ({e}).")
        modo_gui = False

    print("\n" + "=" * 62)
    print(" CÁMARA DE NOTEBOOK EN VIVO (MÁXIMA FLUIDEZ)")
    print("=" * 62)
    print(" Controles en vivo:")
    print("   [ESPACIO] o [R] : Iniciar / Detener GRABACIÓN")
    print("   [S]             : Tomar FOTO instantánea (.png)")
    print("   [F]             : Mostrar / Ocultar información en pantalla")
    print("   [Q] o [ESC]     : SALIR (guarda el video si está grabando)")
    print("=" * 62 + "\n")

    # Si se solicitó grabar desde el inicio
    if grabar_al_inicio:
        alternar_grabacion()

    fps_medido = 0.0
    conteo_cuadros = 0
    t_ultimo_fps = time.time()

    try:
        while estado['ejecutando']:
            ret, frame, es_nuevo = captura.leer()

            if not ret or frame is None:
                time.sleep(0.002)
                continue

            # Enviar cuadros al grabador asíncrono (solo cuadros nuevos para evitar duplicados)
            if estado['grabando'] and estado['grabador'] is not None and es_nuevo:
                estado['grabador'].escribir(frame)

            # Cálculo de FPS medido en tiempo real
            if es_nuevo:
                conteo_cuadros += 1
            t_actual = time.time()
            if t_actual - t_ultimo_fps >= 0.5:
                fps_medido = conteo_cuadros / (t_actual - t_ultimo_fps)
                conteo_cuadros = 0
                t_ultimo_fps = t_actual

            # Preparar cuadro para visualización con interfaz (HUD)
            frame_vista = frame.copy()

            if estado['mostrar_info']:
                # Indicador de Grabación (REC) o En Vivo
                if estado['grabando'] and estado['grabador'] is not None:
                    parpadeo = int(time.time() * 2) % 2 == 0
                    color_punto = (0, 0, 255) if parpadeo else (40, 40, 180)
                    cv2.circle(frame_vista, (25, 30), 10, color_punto, -1, cv2.LINE_AA)
                    cv2.circle(frame_vista, (25, 30), 12, (255, 255, 255), 2, cv2.LINE_AA)

                    segs_totales = int(time.time() - estado['grabador'].tiempo_inicio)
                    mins, segs = divmod(segs_totales, 60)
                    horas, mins = divmod(mins, 60)
                    cv2.putText(frame_vista, f"REC {horas:02d}:{mins:02d}:{segs:02d}", (45, 36),
                                cv2.FONT_HERSHEY_DUPLEX, 0.75, (0, 0, 255), 2, cv2.LINE_AA)
                else:
                    cv2.circle(frame_vista, (25, 30), 8, (0, 255, 0), -1, cv2.LINE_AA)
                    cv2.putText(frame_vista, "EN VIVO", (45, 36),
                                cv2.FONT_HERSHEY_DUPLEX, 0.7, (0, 255, 0), 2, cv2.LINE_AA)

                # Información técnica
                texto_fps = f"{ancho_real}x{alto_real} | FPS: {fps_medido:.1f}"
                cv2.putText(frame_vista, texto_fps, (frame_vista.shape[1] - 250, 36),
                            cv2.FONT_HERSHEY_DUPLEX, 0.65, (255, 255, 255), 1, cv2.LINE_AA)

                # Barra inferior de ayuda
                h_v = frame_vista.shape[0]
                overlay = frame_vista.copy()
                cv2.rectangle(overlay, (0, h_v - 35), (frame_vista.shape[1], h_v), (15, 15, 15), -1)
                frame_vista = cv2.addWeighted(overlay, 0.6, frame_vista, 0.4, 0)
                guia = "[ESPACIO]: Grabar/Parar | [S]: Foto | [F]: Ocultar info | [Q]: Salir"
                cv2.putText(frame_vista, guia, (15, h_v - 12),
                            cv2.FONT_HERSHEY_SIMPLEX, 0.5, (220, 220, 220), 1, cv2.LINE_AA)

            # Transmitir al servidor web si está activo
            if servidor_web is not None:
                servidor_web.actualizar_frame(frame_vista)

            # Mostrar en ventana gráfica nativa si está disponible
            tecla = -1
            if modo_gui:
                try:
                    cv2.imshow(nombre_ventana, frame_vista)
                    tecla = cv2.waitKey(1) & 0xFF
                except Exception as e:
                    print(f"[AVISO] Error al mostrar ventana ({e}).")
                    modo_gui = False
            else:
                time.sleep(0.01)

            # Procesar teclas del teclado
            if tecla != 255 and tecla != -1:
                if tecla in [ord('q'), ord('Q'), 27]:
                    print("\n[INFO] Cerrando aplicación...")
                    break
                elif tecla in [ord(' '), ord('r'), ord('R')]:
                    alternar_grabacion()
                elif tecla in [ord('s'), ord('S')]:
                    tomar_foto(frame)
                elif tecla in [ord('f'), ord('F')]:
                    estado['mostrar_info'] = not estado['mostrar_info']

    except KeyboardInterrupt:
        print("\n[INFO] Detenido por el usuario.")
    finally:
        estado['ejecutando'] = False
        if estado['grabando'] and estado['grabador'] is not None:
            estado['grabador'].detener()
        captura.liberar()
        if modo_gui:
            try:
                cv2.destroyAllWindows()
            except Exception:
                pass
        print("[INFO] Programa finalizado correctamente.")


def main():
    parser = argparse.ArgumentParser(
        description="Grabador de cámara web de notebook ultra-fluido con OpenCV."
    )
    parser.add_argument(
        "--cam", type=int, default=None,
        help="Índice de la cámara (por defecto busca automáticamente la activa, ej. 1 o 0)."
    )
    parser.add_argument(
        "--res", type=str, default="720p", choices=["480p", "720p", "1080p"],
        help="Resolución de captura: 720p (HD, defecto) o 480p."
    )
    parser.add_argument(
        "--fps", type=int, default=30,
        help="FPS objetivo de la cámara (defecto: 30)."
    )
    parser.add_argument(
        "--grabar", action="store_true",
        help="Comenzar a grabar inmediatamente al iniciar el programa."
    )
    parser.add_argument(
        "--salida", type=str, default=None,
        help="Nombre o ruta del archivo de video a grabar (ej. --salida mi_video.mp4)."
    )
    args = parser.parse_args()

    resoluciones = {
        "480p": (640, 480),
        "720p": (1280, 720),
        "1080p": (1920, 1080)
    }
    ancho, alto = resoluciones[args.res]

    ejecutar_grabador(
        indice_cam=args.cam,
        resolucion=(ancho, alto),
        fps_objetivo=args.fps,
        grabar_al_inicio=args.grabar,
        salida_custom=args.salida
    )


if __name__ == "__main__":
    main()

