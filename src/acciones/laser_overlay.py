"""
Módulo 4: Capa de Superposición Gráfica (Laser Overlay)
Crea una ventana transparente always-on-top de pantalla completa que proyecta
el cursor láser virtual sin bloquear eventos de mouse de las presentaciones.
"""

import sys
import ctypes
from typing import Optional
from PyQt5.QtCore import Qt, QPointF, pyqtSlot
from PyQt5.QtGui import QPainter, QColor, QRadialGradient, QPen, QBrush, QFont
from PyQt5.QtWidgets import QWidget, QApplication


class LaserOverlay(QWidget):
    """
    Ventana transparente click-through que dibuja el puntero láser virtual
    y el indicador de estado en pantalla completa.
    """

    def __init__(self, screen_index: int = 0):
        super().__init__()
        self.cursor_pos: Optional[QPointF] = None
        self.cursor_visible: bool = False
        self.status_text: str = "AIRE • Inactivo"
        self.show_status_badge: bool = True

        self._init_window_flags()
        self._configure_fullscreen(screen_index)
        self._enable_windows_clickthrough()

    def _init_window_flags(self):
        """Configura transparencia y comportamiento always-on-top."""
        self.setWindowFlags(
            Qt.FramelessWindowHint
            | Qt.WindowStaysOnTopHint
            | Qt.SubWindow
            | Qt.X11BypassWindowManagerHint
        )
        self.setAttribute(Qt.WA_TranslucentBackground, True)
        self.setAttribute(Qt.WA_TransparentForMouseEvents, True)
        self.setAttribute(Qt.WA_ShowWithoutActivating, True)

    def _configure_fullscreen(self, screen_index: int = 0):
        """Ajusta el tamaño a la pantalla objetivo (principal o proyector)."""
        screens = QApplication.screens()
        if screens and screen_index < len(screens):
            geo = screens[screen_index].geometry()
            self.setGeometry(geo)
        else:
            self.showFullScreen()

    def _enable_windows_clickthrough(self):
        """Garantiza inmunidad total de clics a nivel de API Win32."""
        if sys.platform == "win32":
            try:
                hwnd = int(self.winId())
                GWL_EXSTYLE = -20
                WS_EX_TRANSPARENT = 0x00000020
                WS_EX_LAYERED = 0x00080000

                user32 = ctypes.windll.user32
                styles = user32.GetWindowLongW(hwnd, GWL_EXSTYLE)
                user32.SetWindowLongW(hwnd, GWL_EXSTYLE, styles | WS_EX_TRANSPARENT | WS_EX_LAYERED)
            except Exception as e:
                print(f"[LaserOverlay] Nota sobre clickthrough Win32: {e}")

    @pyqtSlot(float, float, bool, str)
    def update_cursor(self, x: float, y: float, visible: bool = True, status: str = "Puntero"):
        """
        Actualiza las coordenadas del láser virtual y refresca el dibujo.
        """
        self.cursor_pos = QPointF(float(x), float(y))
        self.cursor_visible = visible
        self.status_text = f"AIRE • {status}"
        self.update()

    @pyqtSlot()
    def hide_cursor(self, status: str = "Reposo"):
        """Oculta el cursor láser (por ejemplo al entrar en reposo)."""
        self.cursor_visible = False
        self.status_text = f"AIRE • {status}"
        self.update()

    @pyqtSlot(str)
    def notify_action(self, action_name: str):
        """Muestra un badge de acción temporal sobre el overlay durante una presentación."""
        self.cursor_visible = False
        if action_name == "NEXT_SLIDE":
            self.status_text = "AIRE • ➡ Siguiente"
        elif action_name == "PREV_SLIDE":
            self.status_text = "AIRE • ⬅ Anterior"
        else:
            self.status_text = f"AIRE • {action_name}"
        self.update()

    def paintEvent(self, event):
        """Renderiza el punto láser con gradiente radial y halo brillante."""
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing, True)

        # 1. Dibujar Láser si está visible y posicionado
        if self.cursor_visible and self.cursor_pos is not None:
            cx = self.cursor_pos.x()
            cy = self.cursor_pos.y()

            halo_radius = 24.0
            gradient = QRadialGradient(cx, cy, halo_radius)
            gradient.setColorAt(0.0, QColor(255, 30, 30, 230))
            gradient.setColorAt(0.2, QColor(255, 60, 60, 160))
            gradient.setColorAt(0.6, QColor(255, 20, 20, 60))
            gradient.setColorAt(1.0, QColor(255, 0, 0, 0))

            painter.setPen(Qt.NoPen)
            painter.setBrush(QBrush(gradient))
            painter.drawEllipse(self.cursor_pos, halo_radius, halo_radius)

            # Núcleo intenso del haz láser
            core_radius = 5.0
            painter.setBrush(QBrush(QColor(255, 255, 255, 245)))
            painter.drawEllipse(self.cursor_pos, core_radius, core_radius)

            painter.setPen(QPen(QColor(255, 0, 0, 255), 1.5))
            painter.drawEllipse(self.cursor_pos, core_radius, core_radius)

        # 2. Dibujar badge discreto de estado en la esquina inferior derecha
        if self.show_status_badge and self.status_text:
            margin_right = 25
            margin_bottom = 25
            badge_w = 160
            badge_h = 32
            bx = self.width() - badge_w - margin_right
            by = self.height() - badge_h - margin_bottom

            # Fondo translúcido oscuro
            painter.setPen(QPen(QColor(255, 255, 255, 40), 1))
            painter.setBrush(QBrush(QColor(18, 18, 24, 190)))
            painter.drawRoundedRect(bx, by, badge_w, badge_h, 8, 8)

            # Punto led indicador
            led_color = QColor(0, 220, 130) if self.cursor_visible else QColor(140, 150, 170)
            painter.setPen(Qt.NoPen)
            painter.setBrush(QBrush(led_color))
            painter.drawEllipse(bx + 14, by + 11, 10, 10)

            # Texto
            painter.setPen(QColor(240, 240, 245, 230))
            font = QFont("Segoe UI", 9, QFont.DemiBold)
            painter.setFont(font)
            painter.drawText(bx + 32, by + 21, self.status_text)
