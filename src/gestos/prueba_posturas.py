
"""
AIRE - Prueba en vivo de T1.2.1
Reconocimiento de posturas usando la camara.
"""

import sys
import time
from pathlib import Path

import cv2

# Acceder a los modulos desarrollados por Alonso.
CARPETA_CAPTURA = Path(__file__).resolve().parents[1] / "captura"
sys.path.insert(0, str(CARPETA_CAPTURA))

from modulo1_cap import Modulo1Captura
from extraccion_landmarks import ExtractorLandmarks

# Importar nuestro clasificador.
from reconocimiento_posturas import reconocer_postura


def main():
    captura = Modulo1Captura(fps_objetivo=30)
    extractor = ExtractorLandmarks()

    if not captura.iniciar():
        print("ERROR: No se pudo iniciar la camara.")
        extractor.cerrar()
        return

    ultimo_id = -1

    try:
        while True:
            nuevo, paquete = captura.leer(ultimo_id)

            if not nuevo or paquete is None:
                time.sleep(0.005)
                continue

            ultimo_id = paquete.id_cuadro

            # Obtener las manos detectadas por MediaPipe.
            manos = extractor.procesar(paquete.frame_rgb)

            # Preparar imagen para visualizar.
            imagen = paquete.frame_bgr.copy()

            # Dibujar landmarks usando el codigo de Alonso.
            extractor.dibujar(imagen, manos)

            # Clasificar cada mano detectada.
            for i, mano in enumerate(manos):
                postura = reconocer_postura(mano)

                texto = f"Mano {i + 1}: {postura}"

                cv2.putText(
                    imagen,
                    texto,
                    (20, 80 + i * 40),
                    cv2.FONT_HERSHEY_SIMPLEX,
                    0.8,
                    (0, 255, 0),
                    2
                )

            if not manos:
                cv2.putText(
                    imagen,
                    "REPOSO - Sin manos",
                    (20, 80),
                    cv2.FONT_HERSHEY_SIMPLEX,
                    0.8,
                    (0, 255, 255),
                    2
                )

            cv2.imshow("AIRE - Prueba T1.2.1 Fernanda", imagen)

            if cv2.waitKey(1) & 0xFF in (ord("q"), 27):
                break

    finally:
        captura.detener()
        extractor.cerrar()
        cv2.destroyAllWindows()


if __name__ == "__main__":
    main()
