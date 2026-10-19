"""
Módulo 1: Captura y Adquisición de Video (CAP)
Gestiona la conexión con la cámara física o fuente de video mediante un hilo
independiente en segundo plano para garantizar 30 FPS sin bloquear la interfaz.
"""

import sys
import threading
import time
from typing import Optional, Tuple, Union
import cv2
import numpy as np


class CameraCapture:
    """
    Captura continua y desacoplada de fotogramas de video con OpenCV.
    Almacena siempre el fotograma más reciente en memoria para evitar latencia de buffer.
    """

    def __init__(
        self,
        source: Union[int, str] = 0,
        width: int = 1280,
        height: int = 720,
        target_fps: int = 30,
        flip_horizontal: bool = True,
    ):
        """
        :param source: Índice de la cámara (ej. 0) o ruta a archivo de video para pruebas.
        :param width: Ancho deseado de la imagen capturada.
        :param height: Alto deseado de la imagen capturada.
        :param target_fps: Frecuencia de captura objetivo (30 FPS según especificación).
        :param flip_horizontal: Espejar horizontalmente para experiencia natural de interacción frontal.
        """
        self.source = source
        self.width = width
        self.height = height
        self.target_fps = target_fps
        self.flip_horizontal = flip_horizontal

        self.cap: Optional[cv2.VideoCapture] = None
        self._thread: Optional[threading.Thread] = None
        self._running: bool = False
        self._lock = threading.Lock()

        # Almacenamiento del fotograma más reciente (BGR y RGB) y su ID secuencial
        self._latest_frame_bgr: Optional[np.ndarray] = None
        self._latest_frame_rgb: Optional[np.ndarray] = None
        self._frame_timestamp: float = 0.0
        self._frame_id: int = 0

        # Métricas de rendimiento
        self._fps_counter: int = 0
        self._fps_start_time: float = time.time()
        self.actual_fps: float = 0.0

    def start(self) -> bool:
        """Inicializa el dispositivo de captura con backend optimizado e inicia el hilo."""
        if self._running:
            return True

        if isinstance(self.source, int):
            # En Windows 10/11:
            # 1. El backend predeterminado (MSMF) con compresión MJPG permite 30 FPS a 720p.
            #    El backend DirectShow (CAP_DSHOW) por defecto degrada a YUY2 no comprimido
            #    limitando el hardware a ~9-10 FPS por ancho de banda USB.
            self.cap = cv2.VideoCapture(self.source)
            if not self.cap or not self.cap.isOpened():
                # Fallback a DirectShow si MSMF falla
                self.cap = cv2.VideoCapture(self.source, cv2.CAP_DSHOW)

            if self.cap and self.cap.isOpened():
                # Solicitar códec MJPG para desbloquear 30 FPS a resoluciones altas
                try:
                    self.cap.set(cv2.CAP_PROP_FOURCC, cv2.VideoWriter_fourcc(*"MJPG"))
                except Exception:
                    pass
        else:
            self.cap = cv2.VideoCapture(self.source)

        if not self.cap or not self.cap.isOpened():
            print(f"[CameraCapture] No se pudo abrir la fuente de video: {self.source}")
            return False

        # Configurar resolución y tasa de refresco
        self.cap.set(cv2.CAP_PROP_FRAME_WIDTH, self.width)
        self.cap.set(cv2.CAP_PROP_FRAME_HEIGHT, self.height)
        self.cap.set(cv2.CAP_PROP_FPS, self.target_fps)

        self._running = True
        self._fps_start_time = time.time()
        self._fps_counter = 0

        self._thread = threading.Thread(target=self._capture_loop, daemon=True)
        self._thread.start()
        return True

    def _capture_loop(self):
        """Ciclo continuo de lectura en segundo plano."""
        while self._running and self.cap and self.cap.isOpened():
            ret, frame = self.cap.read()
            if not ret or frame is None:
                # Si es un video en bucle para pruebas, rebobinar
                if isinstance(self.source, str):
                    self.cap.set(cv2.CAP_PROP_POS_FRAMES, 0)
                    continue
                time.sleep(0.005)
                continue

            if self.flip_horizontal:
                frame = cv2.flip(frame, 1)

            # Conversión BGR a RGB estandarizada
            frame_rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)

            with self._lock:
                self._latest_frame_bgr = frame
                self._latest_frame_rgb = frame_rgb
                self._frame_timestamp = time.time()
                self._frame_id += 1

            # Cálculo de FPS reales de adquisición de la cámara
            self._fps_counter += 1
            elapsed = time.time() - self._fps_start_time
            if elapsed >= 1.0:
                self.actual_fps = self._fps_counter / elapsed
                self._fps_counter = 0
                self._fps_start_time = time.time()

            # Breve respiro para ceder el procesador
            time.sleep(0.001)

    def read(self) -> Tuple[bool, Optional[np.ndarray], Optional[np.ndarray]]:
        """
        Retorna (exito, frame_bgr, frame_rgb) del fotograma más reciente.
        Mantiene compatibilidad con scripts existentes.
        """
        with self._lock:
            if self._latest_frame_bgr is None:
                return False, None, None
            return True, self._latest_frame_bgr.copy(), self._latest_frame_rgb.copy()

    def read_latest(
        self, last_id: int = -1
    ) -> Tuple[bool, Optional[np.ndarray], Optional[np.ndarray], int]:
        """
        Retorna (exito, frame_bgr, frame_rgb, frame_id).
        Permite al consumidor saber si el fotograma es nuevo para evitar
        procesar fotogramas repetidos y saturar la CPU.
        """
        with self._lock:
            if self._latest_frame_bgr is None or self._frame_id == last_id:
                return False, None, None, self._frame_id
            return True, self._latest_frame_bgr.copy(), self._latest_frame_rgb.copy(), self._frame_id

    def get_frame_id(self) -> int:
        """Retorna el contador de fotogramas capturados."""
        return self._frame_id

    def get_fps(self) -> float:
        """Retorna la tasa de fotogramas por segundo real de la cámara."""
        return self.actual_fps

    def stop(self):
        """Detiene el hilo y libera los recursos de la cámara."""
        self._running = False
        if self._thread and self._thread.is_alive():
            self._thread.join(timeout=1.0)
        if self.cap:
            self.cap.release()
            self.cap = None

    def is_running(self) -> bool:
        return self._running
