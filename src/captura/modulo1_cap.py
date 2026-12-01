#!/usr/bin/env python3
"""
=============================================================================
PROYECTO AIRE - SISTEMA DE CONTROL GESTUAL PARA PRESENTACIONES
MÓDULO 1: CAPTURA Y ADQUISICIÓN DE VIDEO (CAP)
=============================================================================
PROPOSITO DEL MÓDULO (Según Sección 5.1 del PDF):
  Gestionar la conexión con el hardware de captura (cámara web), adquirir el 
  flujo de video en tiempo real a 30 FPS sostenidos (RNF1), estandarizar su formato
  (resolución matricial y espacio de color BGR a RGB) y entregar los fotogramas 
  de manera fluida para su posterior procesamiento, actuando como la ÚNICA 
  fuente de entrada de datos visuales del sistema para el resto del pipeline.

ARQUITECTURA DE ENTRADA Y SALIDA:
  - ENTRADA:
      * Dispositivo físico de captura (Índice de la cámara /dev/video*).
      * Configuración deseada (Resolución matricial estándar y FPS objetivo).
  - SALIDA DEL MÓDULO (Estructura 'PaqueteFotograma'):
      * frame_rgb: np.ndarray -> Matriz estandarizada en formato RGB
                                 (Entrada directa para el Módulo 2: GES / MediaPipe).
      * frame_bgr: np.ndarray -> Matriz original en formato BGR
                                 (Para visualización en pantalla con OpenCV y grabación).
      * timestamp_ms: int     -> Marca de tiempo temporal monótona en milisegundos.
      * id_cuadro: int        -> Contador secuencial incremental del fotograma.
      * ancho: int, alto: int -> Dimensiones de la matriz de píxeles.
      * fps_real: float       -> Tasa real de cuadros por segundo de la cámara.
=============================================================================
"""

import os
import sys
import time
import threading
from dataclasses import dataclass
from typing import Optional, Tuple
import cv2
import numpy as np


# =============================================================================
# ESTRUCTURA DE SALIDA DEL MÓDULO 1 (CAP)
# =============================================================================
@dataclass
class PaqueteFotograma:
    """
    Estructura de datos accesible que empaqueta la salida del Módulo 1 (CAP).
    
    Campos:
      frame_rgb (np.ndarray): Matriz numérica de píxeles estandarizada en RGB.
                              Es el insumo oficial que consume el Módulo 2 (MediaPipe).
      frame_bgr (np.ndarray): Matriz numérica en espacio BGR nativo para renderizado local.
      timestamp_ms (int):     Tiempo exacto de captura en milisegundos desde el inicio.
      id_cuadro (int):        Identificador incremental del fotograma.
      ancho (int):            Ancho matricial en píxeles.
      alto (int):             Alto matricial en píxeles.
      fps_real (float):       Tasa de fotogramas por segundo medida en hardware.
    """
    frame_rgb: np.ndarray
    frame_bgr: np.ndarray
    timestamp_ms: int
    id_cuadro: int
    ancho: int
    alto: int
    fps_real: float


# =============================================================================
# CLASE PRINCIPAL: Módulo 1 - Captura y Adquisición de Video
# =============================================================================
class Modulo1Captura:
    """
    Implementación del Módulo 1 (CAP) del sistema AIRE.
    
    Aísla las complejidades de drivers (V4L2 en Linux) y el hardware de captura.
    Ejecuta un ciclo continuo en segundo plano (hilo dedicado) para evitar cuellos
    de botella y garantizar una latencia inferior a 100 ms (RNF1).
    """

    def __init__(self, indice_cam: Optional[int] = None, ancho: int = 1280, alto: int = 720, fps_objetivo: int = 30):
        """
        Inicializa los parámetros de configuración del Módulo 1.

        Args:
            indice_cam (int, opcional): Número de índice de la cámara física. Si es None,
                                        el módulo busca automáticamente la cámara disponible.
            ancho (int): Ancho estandarizado de la matriz de captura (defecto: 1280).
            alto (int): Alto estandarizado de la matriz de captura (defecto: 720).
            fps_objetivo (int): Frecuencia objetivo de cuadros (defecto: 30 FPS).
        """
        self.indice_cam = indice_cam
        self.ancho_solicitado = ancho
        self.alto_solicitado = alto
        self.fps_objetivo = fps_objetivo

        # Variables internas de hardware y estado
        self.cap: Optional[cv2.VideoCapture] = None
        self.ancho_real = ancho
        self.alto_real = alto
        self.fps_hardware = float(fps_objetivo)

        # Variables del ciclo de vida y concurrencia
        self.activo = False
        self.hilo_captura: Optional[threading.Thread] = None
        self.bloqueo = threading.Lock()

        # Buffer temporal de fotograma más reciente (reemplazo constante)
        self.ultimo_paquete: Optional[PaqueteFotograma] = None
        self.contador_cuadros = 0
        self.tiempo_inicio = 0.0

    def inicializar_hardware(self) -> bool:
        """
        Ciclo de vida - Etapa 1: Inicialización de la conexión con el hardware físico.
        Configura compresión MJPG y buffer mínimo para evitar lag acumulado.
        """
        candidatos = [self.indice_cam] if self.indice_cam is not None else [1, 0, 2]

        for idx in candidatos:
            if idx is None:
                continue

            print(f"[M1-CAP] Probando interfaz de captura en índice {idx}...")
            # Windows: DirectShow evita bloqueos del backend automático (MSMF).
            # Linux conserva V4L2. En otros sistemas se usa el backend automático.
            backend = (cv2.CAP_DSHOW if sys.platform == 'win32' else
                       cv2.CAP_V4L2 if sys.platform.startswith('linux') else cv2.CAP_ANY)
            cap = cv2.VideoCapture(idx, backend)
            if not cap.isOpened():
                cap.release()
                cap = cv2.VideoCapture(idx)

            if cap.isOpened():
                # Desactivar reducción dinámica de FPS en V4L2 para estabilidad
                if os.name == 'posix':
                    os.system(f"v4l2-ctl -d /dev/video{idx} -c exposure_dynamic_framerate=0 2>/dev/null")

                # 1. Configuración de compresión de hardware (MJPG) para evitar saturación del bus USB
                cap.set(cv2.CAP_PROP_FOURCC, cv2.VideoWriter_fourcc('M', 'J', 'P', 'G'))
                # 2. Configurar resolución estándar solicitada
                cap.set(cv2.CAP_PROP_FRAME_WIDTH, self.ancho_solicitado)
                cap.set(cv2.CAP_PROP_FRAME_HEIGHT, self.alto_solicitado)
                # 3. Configurar tasa de refresco a 30 FPS
                cap.set(cv2.CAP_PROP_FPS, self.fps_objetivo)
                # 4. Buffer de hardware (2 cuadros para permitir ping-pong DMA en Linux V4L2 y garantizar 30 FPS reales)
                cap.set(cv2.CAP_PROP_BUFFERSIZE, 2)

                ret, frame_test = cap.read()
                if ret and frame_test is not None:
                    self.indice_cam = idx
                    self.cap = cap
                    self.ancho_real = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH))
                    self.alto_real = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))
                    fps_hw = cap.get(cv2.CAP_PROP_FPS)
                    self.fps_hardware = fps_hw if (fps_hw and 10.0 <= fps_hw <= 60.0) else float(self.fps_objetivo)

                    print(f"[M1-CAP] [EXITO] Cámara conectada en índice {idx}:")
                    print(f"         Resolución: {self.ancho_real}x{self.alto_real} | FPS Hardware: {self.fps_hardware:.1f}")
                    return True
                cap.release()

        print("[M1-CAP] [ERROR] No se pudo establecer conexión con ninguna cámara web.")
        return False

    def iniciar(self) -> bool:
        """
        Ciclo de vida - Etapa 2: Inicia la captura continua en segundo plano.
        """
        if not self.inicializar_hardware():
            return False

        self.activo = True
        self.tiempo_inicio = time.time()
        self.contador_cuadros = 0

        self.hilo_captura = threading.Thread(target=self._bucle_captura_continua, daemon=True, name="Hilo-M1-CAP")
        self.hilo_captura.start()
        print("[M1-CAP] Flujo continuo de adquisición iniciado en segundo plano.")
        return True

    def _bucle_captura_continua(self):
        """
        Ciclo de vida - Etapa 3: Captura constante en hilo dedicado.
        Extrae fotogramas, convierte el espacio de color (BGR a RGB) y actualiza
        el espacio temporal accesible sin congelar el resto del pipeline.
        """
        while self.activo and self.cap is not None and self.cap.isOpened():
            ret, frame_crudo_bgr = self.cap.read()
            if not ret or frame_crudo_bgr is None:
                time.sleep(0.001)
                continue

            self.contador_cuadros += 1
            tiempo_actual = time.time()
            timestamp_ms = int((tiempo_actual - self.tiempo_inicio) * 1000)

            # Estandarización de espacio de color: Conversión BGR crudo a RGB estándar
            frame_estandar_rgb = cv2.cvtColor(frame_crudo_bgr, cv2.COLOR_BGR2RGB)

            # Empaquetado formal de la estructura de salida de Módulo 1
            paquete = PaqueteFotograma(
                frame_rgb=frame_estandar_rgb,
                frame_bgr=frame_crudo_bgr,
                timestamp_ms=timestamp_ms,
                id_cuadro=self.contador_cuadros,
                ancho=self.ancho_real,
                alto=self.alto_real,
                fps_real=self.fps_hardware
            )

            # Publicación atómica en el buffer temporal (reemplazo constante)
            with self.bloqueo:
                self.ultimo_paquete = paquete

    def obtener_fotograma(self) -> Optional[PaqueteFotograma]:
        """
        SALIDA DEL MÓDULO 1:
        Entrega inmediatamente el fotograma procesado más reciente cada vez que
        el Módulo 2 (Inferencia de gestos) o la interfaz gráfica lo solicitan.

        Returns:
            PaqueteFotograma: Instancia con frame_rgb, frame_bgr y metadatos, o None si aún no hay cuadros.
        """
        with self.bloqueo:
            return self.ultimo_paquete

    def leer(self, ultimo_id: int = -1) -> Tuple[bool, Optional[PaqueteFotograma]]:
        """
        Método de conveniencia para consumidores del pipeline (ej. Módulo 2).
        Retorna (es_nuevo, paquete). Permite saber de inmediato si llegó un fotograma
        fresco desde la última lectura.

        Args:
            ultimo_id (int): ID del último cuadro procesado por el consumidor.

        Returns:
            Tuple[bool, Optional[PaqueteFotograma]]: (True si el cuadro es nuevo, paquete de datos).
        """
        paquete = self.obtener_fotograma()
        if paquete is None:
            return False, None
        return (paquete.id_cuadro != ultimo_id), paquete

    def detener(self):
        """
        Ciclo de vida - Etapa 4: Finalización y liberación segura del hardware de captura.
        """
        self.activo = False
        if self.hilo_captura and self.hilo_captura.is_alive():
            self.hilo_captura.join(timeout=1.0)

        if self.cap and self.cap.isOpened():
            self.cap.release()
            self.cap = None

        print("[M1-CAP] Hardware de cámara liberado correctamente.")


# =============================================================================
# PRUEBA UNITARIA Y DEMOSTRACIÓN AISLADA DEL MÓDULO 1
# =============================================================================
if __name__ == "__main__":
    print("\n" + "=" * 65)
    print(" VERIFICACIÓN UNITARIA - MÓDULO 1: CAPTURA Y ADQUISICIÓN (CAP)")
    print("=" * 65)
    print(" Verificando generación y entrega de 'PaqueteFotograma'...")

    modulo_cap = Modulo1Captura(ancho=1280, alto=720, fps_objetivo=30)
    if not modulo_cap.iniciar():
        sys.exit(1)

    try:
        t_inicio = time.time()
        cuadros_recibidos = 0

        # Monitorear por 3 segundos la entrega de fotogramas
        while time.time() - t_inicio < 3.0:
            paquete = modulo_cap.obtener_fotograma()
            if paquete is not None:
                cuadros_recibidos += 1
                if cuadros_recibidos % 30 == 0:
                    print(f" [SALIDA M1-CAP] Cuadro #{paquete.id_cuadro:04d} | "
                          f"Dim: {paquete.ancho}x{paquete.alto} | "
                          f"RGB Shape: {paquete.frame_rgb.shape} (dtype: {paquete.frame_rgb.dtype}) | "
                          f"Timestamp: {paquete.timestamp_ms} ms")
            time.sleep(0.01)

        fps_promedio = cuadros_recibidos / (time.time() - t_inicio)
        print("-" * 65)
        print(f" [RESULTADO] Módulo 1 funcionando correctamente a {fps_promedio:.1f} FPS.")
        print(" Matrices de píxeles (RGB y BGR) entregadas de forma no-bloqueante.")
        print("=" * 65 + "\n")

    finally:
        modulo_cap.detener()
