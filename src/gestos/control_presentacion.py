"""
AIRE - Hito 1: Demo de punta a punta (RP1 / H1.1)

Une los modulos de OE1 en un solo programa en vivo:
captura (T1.1.1) + postura (T1.2.1) + barrido (T1.2.2)
+ maquina de estados (T1.4.1) + envio de teclas (T1.3.1).

Cuando la maquina de estados confirma un barrido, el resultado
(BARRIDO_DERECHA / BARRIDO_IZQUIERDA) se pasa directo a
KeyboardEmulator.ejecutar(), sin traducir nombres: ambos modulos
usan las mismas strings para la accion.
"""

import sys
import time
from pathlib import Path

import cv2

CARPETA_CAPTURA = Path(__file__).resolve().parents[1] / "captura"
CARPETA_ACCIONES = Path(__file__).resolve().parents[1] / "acciones"
sys.path.insert(0, str(CARPETA_CAPTURA))
sys.path.insert(0, str(CARPETA_ACCIONES))

from modulo1_cap import Modulo1Captura
from extraccion_landmarks import ExtractorLandmarks
from keyboard_emulator import KeyboardEmulator

from reconocimiento_posturas import reconocer_postura
from deteccion_barrido import DetectorBarrido, detectar_barrido
from maquina_estados import MaquinaEstados, Evento


def main():
    captura = Modulo1Captura(fps_objetivo=30)
    extractor = ExtractorLandmarks()
    # cooldown_s mas largo que el default (0.8s): evita que el gesto de
    # devolver la mano despues de un barrido se lea como otro barrido.
    detector_barrido = DetectorBarrido(cooldown_s=1.5)
    maquina = MaquinaEstados()
    maquina.cooldown = 1.5  # idem, en la maquina de estados (default 1.0s)
    emulador = KeyboardEmulator(
        on_action_callback=lambda a: print(f"  tecla enviada: {a}")
    )

    if not captura.iniciar():
        print("ERROR: No se pudo iniciar la camara.")
        extractor.cerrar()
        return

    NOMBRE_VENTANA = "AIRE - Hito 1: Demo punta a punta"
    cv2.namedWindow(NOMBRE_VENTANA, cv2.WINDOW_NORMAL)

    ultimo_id = -1
    ultima_accion = "-"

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
            mano = manos[0] if manos else None
            postura = reconocer_postura(mano)

            # El barrido tiene prioridad: si se confirma un gesto dinamico,
            # se usa ese evento en vez de la postura estatica del cuadro.
            barrido = detectar_barrido(mano, detector_barrido, postura=postura)
            evento = Evento(barrido) if barrido is not None else Evento(postura)

            accion = maquina.procesar_evento(evento)

            if accion:
                emulador.ejecutar(accion)
                ultima_accion = accion

            cv2.putText(imagen, f"Postura: {postura}", (20, 80),
                        cv2.FONT_HERSHEY_SIMPLEX, 0.8, (0, 255, 0), 2)
            cv2.putText(imagen, f"Estado: {maquina.estado.value}", (20, 120),
                        cv2.FONT_HERSHEY_SIMPLEX, 0.8, (255, 255, 0), 2)
            cv2.putText(imagen, f"Ultima accion: {ultima_accion}", (20, 160),
                        cv2.FONT_HERSHEY_SIMPLEX, 0.8, (0, 200, 255), 2)

            cv2.imshow(NOMBRE_VENTANA, imagen)

            if cv2.waitKey(1) & 0xFF in (ord("q"), 27):
                break

    finally:
        captura.detener()
        extractor.cerrar()
        cv2.destroyAllWindows()


if __name__ == "__main__":
    main()
