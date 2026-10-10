"""
Punto de Entrada Principal de AIRE:
Apuntado e Interacción en Realidad Expandida (TEL328 - PDI)
"""

# IMPORTANTE: En Windows, OpenCV y MediaPipe deben inicializarse antes de PyQt5
# para evitar conflictos de DLL loader (_framework_bindings).
import cv2
import mediapipe as mp

import argparse
import sys
from PyQt5.QtWidgets import QApplication
from PyQt5.QtCore import Qt

from src.interfaz.main_window import MainWindow


def parse_args():
    parser = argparse.ArgumentParser(description="AIRE: Control gestual y puntero láser para presentaciones")
    parser.add_argument(
        "--source",
        default="0",
        help="Índice de cámara (ej. 0, 1) o ruta a archivo de video para pruebas",
    )
    return parser.parse_args()


def main():
    # Habilitar soporte para pantallas de alta densidad de píxeles (High DPI)
    QApplication.setAttribute(Qt.AA_EnableHighDpiScaling, True)
    QApplication.setAttribute(Qt.AA_UseHighDpiPixmaps, True)

    app = QApplication(sys.argv)
    app.setApplicationName("AIRE - Presentaciones Gestuales")

    args = parse_args()
    source = int(args.source) if args.source.isdigit() else args.source

    window = MainWindow(camera_index=source)
    window.show()

    sys.exit(app.exec_())


if __name__ == "__main__":
    main()
