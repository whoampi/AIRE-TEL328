"""
Módulo 1: Captura y Adquisición de Video (CAP)
Gestiona la conexión con la cámara física o fuente de video mediante un hilo
independiente en segundo plano para garantizar 30 FPS sin bloquear la interfaz.
"""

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
    ):
        """
        :param source: Índice de la cámara (ej. 0) o ruta a archivo de video para pruebas.
        :param width: Ancho deseado de la imagen capturada.
        :param height: Alto deseado de la imagen capturada.
        :param target_fps: Frecuencia de captura objetivo.
        """
        self.source = source
        self.width = width
        self.height = height
        self.target_fps = target_fps

        self.cap: Optional[cv2.VideoCapture] = None
        self._thread: Optional[threading.Thread] = None
        self._running: bool = False
        self._lock = threading.Lock()

        # Almacenamiento del fotograma más reciente (BGR y RGB)
        self._latest_frame_bgr: Optional[np.ndarray] = None
        self._latest_frame_rgb: Optional[np.ndarray] = None
        self._frame_timestamp: float = 0.0

        # Métricas de rendimiento
        self._fps_counter: int = 0
        self._fps_start_time: float = time.time()
        self.actual_fps: float = 0.0

    def start(self) -> bool:
        """Inicializa el dispositivo de captura e inicia el hilo de adquisición."""
        if self._running:
            return True

        if isinstance(self.source, int):
            # En Windows cv2.CAP_DSHOW suele ser más rápido y confiable
            self.cap = cv2.VideoCapture(self.source, cv2.CAP_DSHOW)
            if not self.cap.isOpened():
                self.cap = cv2.VideoCapture(self.source)
        else:
            self.cap = cv2.VideoCapture(self.source)

        if not self.cap or not self.cap.isOpened():
            print(f"[CameraCapture] No se pudo abrir la fuente de video: {self.source}")
            return False

        # Configurar resolución solicitada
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
                time.sleep(0.01)
                continue

            # Conversión BGR a RGB estandarizada
            frame_rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)

            with self._lock:
                self._latest_frame_bgr = frame
                self._latest_frame_rgb = frame_rgb
                self._frame_timestamp = time.time()

            # Cálculo de FPS reales observados
            self._fps_counter += 1
            elapsed = time.time() - self._fps_start_time
            if elapsed >= 1.0:
                self.actual_fps = self._fps_counter / elapsed
                self._fps_counter = 0
                self._fps_start_time = time.time()

            # Pequeña pausa para no sobrecargar CPU más allá de target_fps
            time.sleep(0.001)

    def read(self) -> Tuple[bool, Optional[np.ndarray], Optional[np.ndarray]]:
        """
        Retorna (exito, frame_bgr, frame_rgb) del fotograma más reciente.
        """
        with self._lock:
            if self._latest_frame_bgr is None:
                return False, None, None
            return True, self._latest_frame_bgr.copy(), self._latest_frame_rgb.copy()

    def get_fps(self) -> float:
        """Retorna la tasa de fotogramas por segundo real."""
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
