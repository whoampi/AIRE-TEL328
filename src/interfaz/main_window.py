"""
Interfaz Gráfica de Usuario (GUI): Calibración y Control de AIRE
Basada en el prototipo oficial de la especificación (Figura 5).
Permite seleccionar las 4 esquinas de proyección, monitorear el flujo de video,
visualizar landmarks y estado del sistema en tiempo real.
"""

import os
import sys
import time
from typing import Optional, Tuple
import cv2
import mediapipe as mp
import numpy as np

from PyQt5.QtCore import Qt, QTimer, pyqtSignal, QPoint
from PyQt5.QtGui import QImage, QPixmap, QPainter, QPen, QColor, QFont, QBrush
from PyQt5.QtWidgets import (
    QWidget,
    QMainWindow,
    QVBoxLayout,
    QHBoxLayout,
    QGridLayout,
    QLabel,
    QPushButton,
    QGroupBox,
    QFrame,
    QMessageBox,
    QApplication,
)

from ..captura.camera import CameraCapture
from ..gestos.hand_detector import HandDetector
from ..gestos.gesture_recognizer import GestureRecognizer, GestureResult
from ..gestos.state_machine import GestureStateMachine
from ..calibracion.homography import HomographyCalibrator
from ..calibracion.one_euro_filter import Point2DOneEuroFilter
from ..acciones.keyboard_emulator import KeyboardEmulator
from ..acciones.laser_overlay import LaserOverlay


class ClickableVideoLabel(QLabel):
    """
    Etiqueta de video que detecta clics del usuario y transforma
    las coordenadas visuales a coordenadas originales del frame de la cámara.
    """
    point_clicked = pyqtSignal(float, float)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setMinimumSize(640, 360)
        self.setAlignment(Qt.AlignCenter)
        self.setStyleSheet("background-color: #0d1117; border-radius: 8px; border: 1px solid #30363d;")
        self.image_width = 1280
        self.image_height = 720

    def set_native_resolution(self, width: int, height: int):
        self.image_width = max(1, width)
        self.image_height = max(1, height)

    def mousePressEvent(self, event):
        if event.button() == Qt.LeftButton:
            # Calcular correspondencia de píxeles considerando escalado centrado
            pixmap = self.pixmap()
            if pixmap is None:
                return

            pw = pixmap.width()
            ph = pixmap.height()
            lw = self.width()
            lh = self.height()

            # Posición de inicio del pixmap dentro del label
            ox = (lw - pw) / 2.0
            oy = (lh - ph) / 2.0

            click_x = event.pos().x() - ox
            click_y = event.pos().y() - oy

            if 0 <= click_x <= pw and 0 <= click_y <= ph:
                # Escalar a resolución original de la cámara
                norm_x = (click_x / pw) * self.image_width
                norm_y = (click_y / ph) * self.image_height
                self.point_clicked.emit(norm_x, norm_y)


class MainWindow(QMainWindow):
    """
    Ventana principal de calibración y panel de control de AIRE.
    """

    def __init__(self, camera_index: int = 0):
        super().__init__()
        self.setWindowTitle("AIRE · Calibración y control")
        self.resize(1150, 720)

        # 1. Capa gráfica de proyección (Laser Overlay) — se crea primero para
        # obtener las dimensiones lógicas reales de pantalla (compatibles con High-DPI)
        self.overlay = LaserOverlay()
        self.is_control_active: bool = False
        overlay_w = max(1, self.overlay.width())
        overlay_h = max(1, self.overlay.height())

        # 2. Instancias del pipeline
        self.camera = CameraCapture(source=camera_index)
        self.hand_detector = HandDetector()
        self.gesture_recognizer = GestureRecognizer()
        self.calibrator = HomographyCalibrator(target_width=overlay_w, target_height=overlay_h)
        self.filter = Point2DOneEuroFilter(min_cutoff=1.2, beta=0.015)
        self.keyboard_emu = KeyboardEmulator(cooldown_seconds=0.8, on_action_callback=self._on_keyboard_action)
        self.state_machine = GestureStateMachine(on_action=self._on_state_machine_action)

        # Intentar cargar calibración guardada previamente y re-escalar al tamaño actual del overlay
        if os.path.exists("calibracion.json"):
            if self.calibrator.load_from_file("calibracion.json"):
                if (self.calibrator.target_width, self.calibrator.target_height) != (overlay_w, overlay_h):
                    self.calibrator.target_width = overlay_w
                    self.calibrator.target_height = overlay_h
                    self.calibrator.compute_homography()

        # Variables para sincronización y medición de FPS real de la UI
        self._last_processed_frame_id: int = -1
        self._processed_frames: int = 0
        self._fps_calc_time: float = time.time()
        self.pipeline_fps: float = 0.0

        # 3. Construir Interfaz
        self._setup_ui()
        self._apply_styles()

        # 4. Timer principal de procesamiento de frames (~30 FPS)
        self.timer = QTimer(self)
        self.timer.timeout.connect(self._process_frame)

        # Iniciar cámara por defecto
        self._toggle_camera(True)

    def _setup_ui(self):
        main_widget = QWidget()
        self.setCentralWidget(main_widget)
        main_layout = QHBoxLayout(main_widget)
        main_layout.setContentsMargins(18, 18, 18, 18)
        main_layout.setSpacing(18)

        # === PANEL IZQUIERDO: Vista previa de la cámara ===
        left_panel = QVBoxLayout()

        header_label = QLabel("Vista previa de la cámara")
        header_label.setObjectName("panelTitle")
        left_panel.addWidget(header_label)

        self.video_view = ClickableVideoLabel()
        self.video_view.point_clicked.connect(self._on_video_clicked)
        left_panel.addWidget(self.video_view, stretch=1)

        hint_label = QLabel("Haga clic en las cuatro esquinas de la superficie de proyección (1: Sup. Izq, 2: Sup. Der, 3: Inf. Der, 4: Inf. Izq)")
        hint_label.setObjectName("hintLabel")
        left_panel.addWidget(hint_label)

        # Barra inferior de estado de cámara
        cam_bar = QHBoxLayout()
        self.btn_camera = QPushButton("Pausar cámara")
        self.btn_camera.setObjectName("secondaryBtn")
        self.btn_camera.clicked.connect(lambda: self._toggle_camera(not self.camera.is_running()))
        cam_bar.addWidget(self.btn_camera)

        cam_bar.addStretch()

        self.lbl_fps = QLabel("FPS: --")
        self.lbl_fps.setObjectName("statLabel")
        cam_bar.addWidget(self.lbl_fps)

        self.lbl_latency = QLabel("Latencia: -- ms")
        self.lbl_latency.setObjectName("statLabel")
        cam_bar.addWidget(self.lbl_latency)

        left_panel.addLayout(cam_bar)
        main_layout.addLayout(left_panel, stretch=7)

        # === PANEL DERECHO: Calibración y Control ===
        right_panel = QVBoxLayout()
        right_panel.setSpacing(16)

        # 1. Grupo Calibración
        group_calib = QGroupBox("Calibración")
        group_calib.setObjectName("cardBox")
        calib_layout = QVBoxLayout(group_calib)
        calib_layout.setSpacing(12)

        self.lbl_points_count = QLabel("Puntos seleccionados: 0 / 4")
        self.lbl_points_count.setObjectName("infoText")
        calib_layout.addWidget(self.lbl_points_count)

        self.lbl_calib_status = QLabel("● Calibración pendiente")
        self.lbl_calib_status.setObjectName("statusPending")
        calib_layout.addWidget(self.lbl_calib_status)

        self.btn_reset_calib = QPushButton("Reiniciar calibración")
        self.btn_reset_calib.setObjectName("secondaryBtn")
        self.btn_reset_calib.clicked.connect(self._reset_calibration)
        calib_layout.addWidget(self.btn_reset_calib)

        self.btn_save_calib = QPushButton("Guardar calibración actual")
        self.btn_save_calib.setObjectName("secondaryBtn")
        self.btn_save_calib.clicked.connect(self._save_calibration)
        calib_layout.addWidget(self.btn_save_calib)

        right_panel.addWidget(group_calib)

        # 2. Grupo Estado del sistema
        group_state = QGroupBox("Estado del sistema")
        group_state.setObjectName("cardBox")
        state_layout = QVBoxLayout(group_state)

        states_box = QHBoxLayout()
        self.pill_reposo = QLabel("Reposo")
        self.pill_reposo.setObjectName("statePillActive")
        self.pill_puntero = QLabel("Puntero")
        self.pill_puntero.setObjectName("statePill")
        self.pill_navegacion = QLabel("Navegación")
        self.pill_navegacion.setObjectName("statePill")

        for pill in (self.pill_reposo, self.pill_puntero, self.pill_navegacion):
            pill.setAlignment(Qt.AlignCenter)
            pill.setFixedHeight(30)
            states_box.addWidget(pill)

        state_layout.addLayout(states_box)

        self.lbl_last_action = QLabel("Última acción: Ninguna")
        self.lbl_last_action.setObjectName("actionNotice")
        state_layout.addWidget(self.lbl_last_action)

        right_panel.addWidget(group_state)

        # 3. Acciones de Ejecución
        right_panel.addStretch()

        self.btn_start_control = QPushButton("Iniciar control gestual")
        self.btn_start_control.setObjectName("startBtn")
        self.btn_start_control.clicked.connect(self._start_control)
        right_panel.addWidget(self.btn_start_control)

        self.btn_stop_control = QPushButton("Detener control")
        self.btn_stop_control.setObjectName("stopBtn")
        self.btn_stop_control.setEnabled(False)
        self.btn_stop_control.clicked.connect(self._stop_control)
        right_panel.addWidget(self.btn_stop_control)

        self.btn_close = QPushButton("Cerrar sistema")
        self.btn_close.setObjectName("dangerBtn")
        self.btn_close.clicked.connect(self.close)
        right_panel.addWidget(self.btn_close)

        main_layout.addLayout(right_panel, stretch=3)

        self._update_calibration_ui()

    def _apply_styles(self):
        """Aplica un diseño oscuro profesional y moderno."""
        self.setStyleSheet("""
            QMainWindow {
                background-color: #090d16;
                color: #e6edf3;
                font-family: 'Segoe UI', Arial, sans-serif;
            }
            #panelTitle {
                font-size: 16px;
                font-weight: 600;
                color: #f0f6fc;
                margin-bottom: 4px;
            }
            #hintLabel {
                font-size: 11px;
                color: #8b949e;
                margin-top: 4px;
            }
            #statLabel {
                font-size: 12px;
                color: #58a6ff;
                font-weight: 600;
                margin-left: 10px;
            }
            #cardBox {
                background-color: #161b22;
                border: 1px solid #30363d;
                border-radius: 8px;
                font-weight: 600;
                font-size: 13px;
                color: #c9d1d9;
                padding-top: 14px;
            }
            #infoText {
                font-size: 13px;
                color: #e6edf3;
            }
            #statusValid {
                color: #3fb950;
                font-weight: bold;
                font-size: 13px;
            }
            #statusPending {
                color: #d29922;
                font-weight: bold;
                font-size: 13px;
            }
            #actionNotice {
                font-size: 12px;
                color: #58a6ff;
                margin-top: 8px;
            }
            .QLabel#statePill {
                background-color: #21262d;
                color: #8b949e;
                border-radius: 6px;
                font-size: 11px;
                font-weight: 600;
            }
            .QLabel#statePillActive {
                background-color: #1f6feb;
                color: #ffffff;
                border-radius: 6px;
                font-size: 11px;
                font-weight: 600;
            }
            QPushButton {
                padding: 9px 16px;
                border-radius: 6px;
                font-weight: 600;
                font-size: 13px;
            }
            #secondaryBtn {
                background-color: #21262d;
                color: #c9d1d9;
                border: 1px solid #363b42;
            }
            #secondaryBtn:hover {
                background-color: #30363d;
            }
            #startBtn {
                background-color: #238636;
                color: #ffffff;
                border: none;
                font-size: 14px;
                padding: 12px;
            }
            #startBtn:hover {
                background-color: #2ea043;
            }
            #stopBtn {
                background-color: #8957e5;
                color: #ffffff;
                border: none;
                padding: 10px;
            }
            #stopBtn:hover {
                background-color: #9e6a03;
            }
            #dangerBtn {
                background-color: #da3633;
                color: #ffffff;
                border: none;
                padding: 9px;
            }
            #dangerBtn:hover {
                background-color: #f85149;
            }
        """)

    def _toggle_camera(self, enable: bool):
        if enable:
            if self.camera.start():
                self.btn_camera.setText("Pausar cámara")
                self.timer.start(15)
            else:
                QMessageBox.warning(self, "Cámara no disponible", "No se pudo iniciar la cámara web seleccionada.")
        else:
            self.timer.stop()
            self.camera.stop()
            self.btn_camera.setText("Activar cámara")

    def _on_video_clicked(self, x: float, y: float):
        """Maneja el clic sobre el video para marcar esquinas."""
        if len(self.calibrator.camera_points) < 4:
            self.calibrator.add_point(x, y)
            self._update_calibration_ui()

    def _reset_calibration(self):
        self.calibrator.reset()
        self.filter.reset()
        self._update_calibration_ui()

    def _save_calibration(self):
        if self.calibrator.is_calibrated:
            if self.calibrator.save_to_file("calibracion.json"):
                QMessageBox.information(self, "Calibración guardada", "La calibración se guardó con éxito en calibracion.json")
        else:
            QMessageBox.warning(self, "No calibrado", "Debe seleccionar las 4 esquinas antes de guardar.")

    def _update_calibration_ui(self):
        n = len(self.calibrator.camera_points)
        self.lbl_points_count.setText(f"Puntos seleccionados: {n} / 4")
        if self.calibrator.is_calibrated:
            self.lbl_calib_status.setText("● Calibración válida")
            self.lbl_calib_status.setObjectName("statusValid")
        else:
            self.lbl_calib_status.setText("● Calibración pendiente")
            self.lbl_calib_status.setObjectName("statusPending")
        self.lbl_calib_status.setStyleSheet("")  # Forzar actualización de estilo

    def _start_control(self):
        if not self.calibrator.is_calibrated:
            resp = QMessageBox.question(
                self,
                "Calibración incompleta",
                "No ha seleccionado las 4 esquinas de proyección.\n¿Desea iniciar de todas formas (mapeando a pantalla completa por defecto)?",
                QMessageBox.Yes | QMessageBox.No,
            )
            if resp != QMessageBox.Yes:
                return

        self.is_control_active = True
        self.btn_start_control.setEnabled(False)
        self.btn_stop_control.setEnabled(True)
        self.overlay.show()
        self.overlay.update_cursor(0, 0, visible=False, status="Activo")

    def _stop_control(self):
        self.is_control_active = False
        self.btn_start_control.setEnabled(True)
        self.btn_stop_control.setEnabled(False)
        self.state_machine.reset()
        self.overlay.hide_cursor(status="Inactivo")
        self.overlay.hide()

    def _set_active_state_pill(self, state: str):
        self.pill_reposo.setObjectName("statePillActive" if state == "REPOSO" else "statePill")
        self.pill_puntero.setObjectName("statePillActive" if state == "PUNTERO" else "statePill")
        self.pill_navegacion.setObjectName("statePillActive" if state == "NAVEGACION" else "statePill")

        # Refrescar estilos
        for pill in (self.pill_reposo, self.pill_puntero, self.pill_navegacion):
            pill.setStyle(pill.style())

    def _on_state_machine_action(self, action_name: str, params: Optional[Tuple[float, float]]):
        """Maneja las acciones emitidas por la máquina de estados."""
        if not self.is_control_active:
            return

        if action_name == "UPDATE_POINTER" and params is not None:
            raw_x, raw_y = params

            # Transformación proyectiva con la homografía (o mapeo directo a pantalla si no está calibrado)
            if self.calibrator.is_calibrated:
                screen_coords = self.calibrator.transform_point(raw_x, raw_y)
            else:
                sx_def = (raw_x / max(1, self.video_view.image_width)) * self.overlay.width()
                sy_def = (raw_y / max(1, self.video_view.image_height)) * self.overlay.height()
                screen_coords = (sx_def, sy_def)

            if screen_coords is not None:
                sx, sy = screen_coords
                # Acotar a los límites reales del overlay para que no desaparezca en los bordes
                sx = max(0.0, min(float(self.overlay.width() - 1), sx))
                sy = max(0.0, min(float(self.overlay.height() - 1), sy))
                # Suavizado adaptativo One Euro Filter (RNF2)
                fx, fy = self.filter.filter(sx, sy)
                self.overlay.update_cursor(fx, fy, visible=True, status="Puntero")

        elif action_name == "HIDE_POINTER":
            self.overlay.hide_cursor(status="Reposo")

        elif action_name == "NEXT_SLIDE":
            if self.keyboard_emu.next_slide():
                self.overlay.notify_action("NEXT_SLIDE")

        elif action_name == "PREV_SLIDE":
            if self.keyboard_emu.previous_slide():
                self.overlay.notify_action("PREV_SLIDE")

    def _on_keyboard_action(self, action: str):
        if action == "NEXT_SLIDE":
            self.lbl_last_action.setText(f"➡ AVANZAR DIAPOSITIVA (Swipe Derecho) [{time.strftime('%H:%M:%S')}]")
            self.lbl_last_action.setStyleSheet("font-size: 12px; color: #3fb950; font-weight: bold; margin-top: 8px;")
        elif action == "PREV_SLIDE":
            self.lbl_last_action.setText(f"⬅ RETROCEDER DIAPOSITIVA (Swipe Izquierdo) [{time.strftime('%H:%M:%S')}]")
            self.lbl_last_action.setStyleSheet("font-size: 12px; color: #58a6ff; font-weight: bold; margin-top: 8px;")
        else:
            self.lbl_last_action.setText(f"Última acción: {action} ({time.strftime('%H:%M:%S')})")

    def _process_frame(self):
        """Pipeline frame-a-frame en tiempo real."""
        ret, frame_bgr, frame_rgb, frame_id = self.camera.read_latest(self._last_processed_frame_id)
        if not ret or frame_bgr is None or frame_rgb is None or frame_id == self._last_processed_frame_id:
            return

        self._last_processed_frame_id = frame_id
        start_t = time.perf_counter()

        h, w, _ = frame_bgr.shape
        self.video_view.set_native_resolution(w, h)

        # 1. Detección de manos con MediaPipe
        hands = self.hand_detector.find_hands(frame_rgb, draw=True, frame_to_draw=frame_bgr)
        presenter_hand = self.hand_detector.get_presenter_hand(hands)

        # 2. Reconocimiento de gestos y actualización de estado
        gesture_res = self.gesture_recognizer.analyze(presenter_hand)
        current_state = self.state_machine.update(gesture_res)
        self._set_active_state_pill(current_state)

        # 3. Dibujar marcas de calibración sobre el fotograma de la cámara
        self._draw_calibration_overlay(frame_bgr)

        # 4. Convertir frame BGR con anotaciones a QPixmap para la GUI
        rgb_display = cv2.cvtColor(frame_bgr, cv2.COLOR_BGR2RGB)
        qimg = QImage(rgb_display.data, w, h, 3 * w, QImage.Format_RGB888)
        pixmap = QPixmap.fromImage(qimg).scaled(
            self.video_view.size(), Qt.KeepAspectRatio, Qt.SmoothTransformation
        )
        self.video_view.setPixmap(pixmap)

        # 5. Métricas de rendimiento en vivo
        elapsed_ms = (time.perf_counter() - start_t) * 1000.0
        self._processed_frames += 1
        now = time.time()
        elapsed_fps_time = now - self._fps_calc_time
        if elapsed_fps_time >= 1.0:
            self.pipeline_fps = self._processed_frames / elapsed_fps_time
            self._processed_frames = 0
            self._fps_calc_time = now

        fps_val = self.pipeline_fps if self.pipeline_fps > 0 else self.camera.get_fps()
        self.lbl_fps.setText(f"FPS: {fps_val:.1f}")
        self.lbl_latency.setText(f"Latencia: {elapsed_ms:.1f} ms")

    def _draw_calibration_overlay(self, frame: np.ndarray):
        """Dibuja las 4 esquinas seleccionadas y el cuadrilátero punteado."""
        pts = self.calibrator.camera_points

        # Dibujar líneas conectoras si hay al menos 2 puntos
        if len(pts) >= 2:
            for i in range(len(pts) - 1):
                p1 = (int(pts[i][0]), int(pts[i][1]))
                p2 = (int(pts[i + 1][0]), int(pts[i + 1][1]))
                cv2.line(frame, p1, p2, (0, 220, 100), 2, cv2.LINE_AA)

            # Cerrar el cuadrilátero si hay 4 puntos
            if len(pts) == 4:
                p_last = (int(pts[3][0]), int(pts[3][1]))
                p_first = (int(pts[0][0]), int(pts[0][1]))
                cv2.line(frame, p_last, p_first, (0, 220, 100), 2, cv2.LINE_AA)

        # Dibujar marcadores circulares numerados (1, 2, 3, 4)
        for idx, (px, py) in enumerate(pts):
            center = (int(px), int(py))
            cv2.circle(frame, center, 14, (0, 230, 100), -1, cv2.LINE_AA)
            cv2.circle(frame, center, 14, (255, 255, 255), 2, cv2.LINE_AA)
            cv2.putText(
                frame,
                str(idx + 1),
                (center[0] - 5, center[1] + 5),
                cv2.FONT_HERSHEY_SIMPLEX,
                0.55,
                (0, 0, 0),
                2,
                cv2.LINE_AA,
            )

    def closeEvent(self, event):
        """Liberar todos los recursos al cerrar la ventana."""
        self._stop_control()
        self.timer.stop()
        self.camera.stop()
        self.hand_detector.close()
        self.overlay.close()
        event.accept()
