"""
AIRE - Demo visual T2.1.5 (para evidencia y pruebas)
Muestra las imágenes de prueba, permite presionar "Calibrar" para detectar
automáticamente los 4 marcadores ArUco y calcular la homografía (con respaldo
manual T2.1.2 si no se detectan), y permite arrastrar las 4 esquinas con el mouse.
"""

import os
import sys
from pathlib import Path
from typing import List, Optional, Tuple

from PyQt5.QtCore import Qt, QPointF
from PyQt5.QtGui import QColor, QFont, QImage, QPainter, QPen, QPixmap
from PyQt5.QtWidgets import (
    QApplication,
    QComboBox,
    QHBoxLayout,
    QLabel,
    QMainWindow,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

import cv2
import numpy as np

# Evitar que OpenCV (cv2) sobreescriba el plugin Qt de PyQt5 al importarse
os.environ.pop("QT_QPA_PLATFORM_PLUGIN_PATH", None)

CARPETA = Path(__file__).resolve().parent
sys.path.insert(0, str(CARPETA))

from calibrar_aruco import completar_esquinas_parciales, detectar_esquinas_aruco
from homography import HomographyCalibrator

NOMBRES = ["Sup. Izq", "Sup. Der", "Inf. Der", "Inf. Izq"]
RADIO_AGARRE = 18


class LienzoCalibracion(QWidget):
    """Lienzo interactivo que dibuja la imagen, el polígono de homografía y esquinas arrastrables."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setMinimumSize(900, 520)
        self.imagen_bgr: Optional[np.ndarray] = None
        self.pixmap: Optional[QPixmap] = None
        self.puntos: Optional[List[List[float]]] = None
        self.arrastrando: int = -1
        self.on_puntos_cambiados = None

    def cargar_imagen(self, ruta: Path) -> None:
        img = cv2.imread(str(ruta))
        if img is None:
            return
        self.imagen_bgr = img
        rgb = cv2.cvtColor(img, cv2.COLOR_BGR2RGB)
        h, w, ch = rgb.shape
        qimg = QImage(rgb.data, w, h, ch * w, QImage.Format_RGB888)
        self.pixmap = QPixmap.fromImage(qimg)
        self.puntos = None
        self.update()

    def establecer_puntos(self, puntos: List[Tuple[float, float]]) -> None:
        self.puntos = [[float(x), float(y)] for x, y in puntos]
        self.update()

    def _transformacion_vista(self) -> Tuple[float, float, float]:
        """Retorna (escala, offset_x, offset_y) para mapear coordenadas de imagen a widget."""
        if self.pixmap is None:
            return 1.0, 0.0, 0.0
        pw, ph = self.pixmap.width(), self.pixmap.height()
        ww, wh = self.width(), self.height()
        escala = min(ww / pw, wh / ph)
        ox = (ww - pw * escala) / 2.0
        oy = (wh - ph * escala) / 2.0
        return escala, ox, oy

    def _img_a_widget(self, x: float, y: float) -> QPointF:
        s, ox, oy = self._transformacion_vista()
        return QPointF(ox + x * s, oy + y * s)

    def _widget_a_img(self, wx: float, wy: float) -> Tuple[float, float]:
        s, ox, oy = self._transformacion_vista()
        return (wx - ox) / s, (wy - oy) / s

    def paintEvent(self, event) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing)
        painter.fillRect(self.rect(), QColor(30, 30, 30))

        if self.pixmap is None:
            return

        s, ox, oy = self._transformacion_vista()
        pw, ph = int(self.pixmap.width() * s), int(self.pixmap.height() * s)
        painter.drawPixmap(int(ox), int(oy), pw, ph, self.pixmap)

        if self.puntos is not None and len(self.puntos) == 4:
            pts_w = [self._img_a_widget(x, y) for x, y in self.puntos]

            # Cuadrado / cuadrilátero de homografía
            painter.setPen(QPen(QColor(0, 230, 90), 3))
            for i in range(4):
                painter.drawLine(pts_w[i], pts_w[(i + 1) % 4])

            # Esquinas arrastrables
            painter.setFont(QFont("Sans", 10, QFont.Bold))
            for i, p in enumerate(pts_w):
                color = QColor(255, 140, 0) if i == self.arrastrando else QColor(0, 230, 90)
                painter.setBrush(color)
                painter.setPen(QPen(QColor(255, 255, 255), 2))
                painter.drawEllipse(p, 9, 9)
                painter.setPen(QColor(255, 255, 255))
                painter.drawText(int(p.x()) + 12, int(p.y()) - 10, NOMBRES[i])

    def mousePressEvent(self, event) -> None:
        if event.button() != Qt.LeftButton or self.puntos is None:
            return
        pos = event.pos()
        dists = [
            np.hypot(pos.x() - self._img_a_widget(px, py).x(), pos.y() - self._img_a_widget(px, py).y())
            for px, py in self.puntos
        ]
        idx = int(np.argmin(dists))
        if dists[idx] <= RADIO_AGARRE:
            self.arrastrando = idx
            self.update()

    def mouseMoveEvent(self, event) -> None:
        if self.arrastrando == -1 or self.puntos is None or self.imagen_bgr is None:
            return
        ix, iy = self._widget_a_img(event.pos().x(), event.pos().y())
        h, w = self.imagen_bgr.shape[:2]
        ix = max(0.0, min(float(w), ix))
        iy = max(0.0, min(float(h), iy))
        self.puntos[self.arrastrando] = [ix, iy]
        self.update()
        if self.on_puntos_cambiados:
            self.on_puntos_cambiados(self.puntos)

    def mouseReleaseEvent(self, event) -> None:
        if self.arrastrando != -1:
            self.arrastrando = -1
            self.update()


class VentanaDemoT215(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("AIRE — Demo T2.1.5: Detección ArUco + Homografía")
        self.calib = HomographyCalibrator(target_width=1920, target_height=1080)

        carpeta_imgs = CARPETA / "imagenes_pruebas"
        self.imagenes = sorted(
            [p for p in carpeta_imgs.iterdir() if p.suffix.lower() in {".png", ".jpg", ".jpeg"}]
        )

        # Widgets
        self.combo = QComboBox()
        for p in self.imagenes:
            self.combo.addItem(p.name, p)
        self.combo.currentIndexChanged.connect(self._cambiar_imagen)

        self.btn_calibrar = QPushButton("Calibrar")
        self.btn_calibrar.setStyleSheet("background-color: #1e88e5; color: white; font-weight: bold; padding: 6px 16px;")
        self.btn_calibrar.clicked.connect(self._calibrar)

        self.btn_guardar = QPushButton("Guardar calibracion.json")
        self.btn_guardar.clicked.connect(self._guardar)

        self.btn_reiniciar = QPushButton("Reiniciar")
        self.btn_reiniciar.clicked.connect(self._cambiar_imagen)

        self.nota = QLabel(
            "Nota: Queda pendiente T2.1.4 (pantalla de calibración con 4 marcadores ArUco). "
            "Estas imágenes de prueba ya asumen esa proyección con las 4 esquinas marcadas."
        )
        self.nota.setStyleSheet("background-color: #fff3cd; color: #664d03; padding: 6px 10px; border-radius: 4px;")
        self.nota.setWordWrap(True)

        self.estado = QLabel("Selecciona una imagen y presiona 'Calibrar'.")
        self.estado.setStyleSheet("font-weight: bold; padding: 4px;")

        self.lienzo = LienzoCalibracion()
        self.lienzo.on_puntos_cambiados = self._actualizar_homografia

        self.panel_matriz = QLabel("Matriz H (3x3):\n\n(Sin calibrar)")
        self.panel_matriz.setFont(QFont("Monospace", 10))
        self.panel_matriz.setAlignment(Qt.AlignTop | Qt.AlignLeft)
        self.panel_matriz.setMinimumWidth(290)
        self.panel_matriz.setStyleSheet(
            "background-color: #1e1e1e; color: #d4d4d4; padding: 12px; border-radius: 6px;"
        )

        # Layout
        barra = QHBoxLayout()
        barra.addWidget(QLabel("Imagen:"))
        barra.addWidget(self.combo, 1)
        barra.addWidget(self.btn_calibrar)
        barra.addWidget(self.btn_guardar)
        barra.addWidget(self.btn_reiniciar)

        contenido_central = QHBoxLayout()
        contenido_central.addWidget(self.lienzo, 1)
        contenido_central.addWidget(self.panel_matriz)

        layout = QVBoxLayout()
        layout.addLayout(barra)
        layout.addWidget(self.nota)
        layout.addWidget(self.estado)
        layout.addLayout(contenido_central, 1)

        cont = QWidget()
        cont.setLayout(layout)
        self.setCentralWidget(cont)

        if self.imagenes:
            self._cambiar_imagen()

    def _cambiar_imagen(self) -> None:
        ruta = self.combo.currentData()
        if ruta is None:
            return
        self.lienzo.cargar_imagen(ruta)
        self.calib.reset()
        self.panel_matriz.setText("Matriz H (3x3):\n\n(Sin calibrar)")
        self.estado.setText("Imagen cargada. Presiona 'Calibrar' para detectar los 4 ArUco.")

    def _calibrar(self) -> None:
        img = self.lienzo.imagen_bgr
        if img is None:
            return

        puntos, detectados = detectar_esquinas_aruco(img)
        if puntos is not None:
            self.lienzo.establecer_puntos(puntos)
            self._actualizar_homografia(self.lienzo.puntos)
            self.estado.setText(
                f"ArUco detectados (4/4): IDs {sorted(detectados.keys())}. "
                "Homografía calculada — puedes arrastrar las esquinas para ajustar."
            )
            return

        parcial = completar_esquinas_parciales(detectados)
        if parcial is not None:
            puntos_est, idx_est = parcial
            self.lienzo.establecer_puntos(puntos_est)
            self._actualizar_homografia(self.lienzo.puntos)
            self.estado.setText(
                f"Detectados 3/4 ArUco ({sorted(detectados.keys())}). "
                f"Se estimó '{NOMBRES[idx_est]}': ajústala con el mouse si hace falta."
            )
            return

        h, w = img.shape[:2]
        mx, my = w * 0.2, h * 0.15
        manual = [(mx, my), (w - mx, my), (w - mx, h - my), (mx, h - my)]
        self.lienzo.establecer_puntos(manual)
        self._actualizar_homografia(self.lienzo.puntos)
        self.estado.setText(
            f"No se detectaron los 4 ArUco ({len(detectados)}/4). "
            "Respaldo manual T2.1.2 activado: arrastra las 4 esquinas."
        )

    def _actualizar_homografia(self, puntos) -> None:
        if self.lienzo.imagen_bgr is None:
            return
        self.calib.camera_height, self.calib.camera_width = self.lienzo.imagen_bgr.shape[:2]
        if self.calib.set_points([tuple(p) for p in puntos]) and self.calib.homography_matrix is not None:
            filas = [
                "  ".join(f"{val:9.3f}" for val in fila)
                for fila in self.calib.homography_matrix
            ]
            self.panel_matriz.setText("Matriz H (3x3):\n\n" + "\n".join(filas))

    def _guardar(self) -> None:
        if not self.calib.is_calibrated:
            self.estado.setText("Primero presiona 'Calibrar' antes de guardar.")
            return
        salida = CARPETA / "calibracion.json"
        self.calib.save_to_file(str(salida))
        self.estado.setText(f"Calibración guardada en {salida}")


def main() -> None:
    app = QApplication(sys.argv)
    ventana = VentanaDemoT215()
    ventana.show()
    sys.exit(app.exec_())


if __name__ == "__main__":
    main()
