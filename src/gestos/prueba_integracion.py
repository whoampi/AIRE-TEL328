
"""
AIRE - Prueba de integracion T1.2.1 + T1.4.1
Responsable: Fernanda Manriquez

Reconocimiento de posturas y maquina de estados
utilizando una camara web en tiempo real.
"""

import sys
import time
from pathlib import Path

import cv2

# Acceso al modulo de captura de Alonso.
CARPETA_CAPTURA = Path(__file__).resolve().parents[1] / "captura"
sys.path.insert(0, str(CARPETA_CAPTURA))

from modulo1_cap import Modulo1Captura
from extraccion_landmarks import ExtractorLandmarks

from reconocimiento_posturas import reconocer_postura
from maquina_estados import MaquinaEstados, Evento


def main():
    captura = Modulo1Captura(fps_objetivo=30)
    extractor = ExtractorLandmarks()
    maquina = MaquinaEstados()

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

            manos = extractor.procesar(paquete.frame_rgb)
            imagen = paquete.frame_bgr.copy()

            extractor.dibujar(imagen, manos)

            # Primera integracion: trabajar con una sola mano.
            if manos:
                postura = reconocer_postura(manos[0])
            else:
                postura = "REPOSO"

            # Convertir la postura reconocida en un evento.
            evento = Evento(postura)

            # Procesar el evento en la maquina de estados.
            accion = maquina.procesar_evento(evento)

            # Mostrar informacion en pantalla.
            cv2.putText(
                imagen,
                f"Postura: {postura}",
                (20, 80),
                cv2.FONT_HERSHEY_SIMPLEX,
                0.8,
                (0, 255, 0),
                2
            )

            cv2.putText(
                imagen,
                f"Estado: {maquina.estado.value}",
                (20, 120),
                cv2.FONT_HERSHEY_SIMPLEX,
                0.8,
                (255, 255, 0),
                2
            )

            if accion:
                print("ACCION:", accion)

            cv2.imshow("AIRE - Integracion T1.2.1 y T1.4.1", imagen)

            if cv2.waitKey(1) & 0xFF in (ord("q"), 27):
                break

    finally:
        captura.detener()
        extractor.cerrar()
        cv2.destroyAllWindows()


if __name__ == "__main__":
    main()
