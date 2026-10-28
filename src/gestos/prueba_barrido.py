"""
AIRE - T1.2.2
Pruebas de detección del barrido lateral (simuladas y con cámara en vivo).
Responsable: Benjamín Abde
"""

from dataclasses import dataclass
import sys
import time
from pathlib import Path

from deteccion_barrido import DetectorBarrido, detectar_barrido
from reconocimiento_posturas import reconocer_postura


@dataclass
class ManoSimulada:
    """Estructura compatible con DatosMano (T1.1.1) para pruebas simuladas."""
    centro_palma: tuple
    detalle_dedos: dict
    es_mano_abierta: bool
    es_puno_cerrado: bool


def crear_mano_simulada(cx: int, cy: int, tipo_postura: str = "MANO_ABIERTA") -> ManoSimulada:
    """Crea una instancia simulada compatible con DatosMano."""
    if tipo_postura == "MANO_ABIERTA":
        return ManoSimulada(
            centro_palma=(cx, cy),
            detalle_dedos={"pulgar": True, "indice": True, "medio": True, "anular": True, "menique": True},
            es_mano_abierta=True,
            es_puno_cerrado=False,
        )
    elif tipo_postura == "PUNTERO":
        return ManoSimulada(
            centro_palma=(cx, cy),
            detalle_dedos={"pulgar": False, "indice": True, "medio": False, "anular": False, "menique": False},
            es_mano_abierta=False,
            es_puno_cerrado=False,
        )
    else:
        return ManoSimulada(
            centro_palma=(cx, cy),
            detalle_dedos={"pulgar": False, "indice": False, "medio": False, "anular": False, "menique": False},
            es_mano_abierta=False,
            es_puno_cerrado=True,
        )


def probar_barrido_derecha():
    print("\n=== PRUEBA 1: DETECCION DE BARRIDO A LA DERECHA ===")
    detector = DetectorBarrido(velocidad_min_px_s=240.0, desplazamiento_min_px=75.0)
    t = 1.0
    detectado = None

    for paso in range(8):
        x = 200 + paso * 20  # +140 px en 0.14 s (~1000 px/s)
        mano = crear_mano_simulada(x, 300, "MANO_ABIERTA")
        evento = detectar_barrido(mano, detector, timestamp=t)
        if evento:
            detectado = evento
            break
        t += 0.02

    print("Evento detectado:", detectado)
    assert detectado == "BARRIDO_DERECHA"
    print("PRUEBA DE BARRIDO A LA DERECHA SUPERADA")


def probar_barrido_izquierda():
    print("\n=== PRUEBA 2: DETECCION DE BARRIDO A LA IZQUIERDA ===")
    detector = DetectorBarrido(velocidad_min_px_s=240.0, desplazamiento_min_px=75.0)
    t = 1.0
    detectado = None

    for paso in range(8):
        x = 600 - paso * 20  # -140 px hacia la izquierda
        mano = crear_mano_simulada(x, 300, "MANO_ABIERTA")
        evento = detectar_barrido(mano, detector, timestamp=t)
        if evento:
            detectado = evento
            break
        t += 0.02

    print("Evento detectado:", detectado)
    assert detectado == "BARRIDO_IZQUIERDA"
    print("PRUEBA DE BARRIDO A LA IZQUIERDA SUPERADA")


def probar_barrido_tras_reposo():
    print("\n=== PRUEBA 3: BARRIDO INMEDIATO TRAS PERIODO DE REPOSO (SIN DILUCION) ===")
    detector = DetectorBarrido(velocidad_min_px_s=240.0, desplazamiento_min_px=75.0)
    t = 0.0

    # 6 cuadros en reposo estático en x=300
    for _ in range(6):
        mano_reposo = crear_mano_simulada(300, 300, "REPOSO")
        assert detectar_barrido(mano_reposo, detector, timestamp=t) is None
        t += 0.033

    # Abre la mano y realiza barrido a la derecha
    detectado = None
    for paso in range(8):
        x = 300 + paso * 18
        mano_abierta = crear_mano_simulada(x, 300, "MANO_ABIERTA")
        evento = detectar_barrido(mano_abierta, detector, timestamp=t)
        if evento:
            detectado = evento
            break
        t += 0.033

    print("Evento detectado tras reposo:", detectado)
    assert detectado == "BARRIDO_DERECHA"
    print("PRUEBA TRAS REPOSO SUPERADA")


def probar_rechazo_desde_puntero():
    print("\n=== PRUEBA 4: RECHAZO DE FALSO BARRIDO DESDE MODO PUNTERO ===")
    detector = DetectorBarrido(velocidad_min_px_s=240.0, desplazamiento_min_px=75.0)
    t = 1.0

    # Moverse rápido en postura PUNTERO
    for paso in range(6):
        x = 200 + paso * 25
        mano_ptr = crear_mano_simulada(x, 300, "PUNTERO")
        assert detectar_barrido(mano_ptr, detector, timestamp=t) is None
        t += 0.02

    # Abrir la mano en el último cuadro al detenerse
    mano_abierta = crear_mano_simulada(350, 300, "MANO_ABIERTA")
    evento_final = detectar_barrido(mano_abierta, detector, timestamp=t)
    print("Evento al abrir mano tras apuntar:", evento_final)
    assert evento_final is None
    print("PRUEBA DE RECHAZO DESDE PUNTERO SUPERADA")


def probar_inhibicion_retorno_cooldown():
    print("\n=== PRUEBA 5: INHIBICION DE REBOTE AL DEVOLVER LA MANO EN COOLDOWN ===")
    detector = DetectorBarrido(velocidad_min_px_s=240.0, desplazamiento_min_px=75.0, cooldown_s=0.8)
    t = 1.0
    detectado = None

    for paso in range(8):
        x = 200 + paso * 20
        mano = crear_mano_simulada(x, 300, "MANO_ABIERTA")
        evento = detectar_barrido(mano, detector, timestamp=t)
        if evento:
            detectado = evento
            break
        t += 0.02

    assert detectado == "BARRIDO_DERECHA"
    t_barrido = t

    # Durante el cooldown (+0.45s a +0.75s), el usuario devuelve la mano hacia la izquierda
    t = t_barrido + 0.45
    for paso in range(6):
        x = 320 - paso * 25
        mano = crear_mano_simulada(x, 300, "MANO_ABIERTA")
        assert detectar_barrido(mano, detector, timestamp=t) is None
        t += 0.05

    # Justo después de expirar el cooldown (+0.82s), la mano se detiene en el centro
    t = t_barrido + 0.82
    mano_centro = crear_mano_simulada(200, 300, "MANO_ABIERTA")
    evento_post = detectar_barrido(mano_centro, detector, timestamp=t)
    print("Evento al finalizar retorno en cooldown:", evento_post)
    assert evento_post is None
    print("PRUEBA DE INHIBICION DE RETORNO SUPERADA")


def probar_rechazo_salto_brusco():
    print("\n=== PRUEBA 6: FILTRO ANTE SALTO BRUSCO (CAMBIO DE MANO) ===")
    detector = DetectorBarrido(velocidad_min_px_s=240.0, desplazamiento_min_px=75.0, salto_max_px=260.0)
    t = 1.0

    for _ in range(3):
        mano_1 = crear_mano_simulada(180, 300, "MANO_ABIERTA")
        detectar_barrido(mano_1, detector, timestamp=t)
        t += 0.03

    # Salto instantáneo de 420 px (ej. aparece otra mano en x=600)
    mano_2 = crear_mano_simulada(600, 300, "MANO_ABIERTA")
    evento_salto = detectar_barrido(mano_2, detector, timestamp=t)
    print("Evento ante salto brusco de 420 px:", evento_salto)
    assert evento_salto is None
    print("PRUEBA DE FILTRO DE SALTO BRUSCO SUPERADA")


def probar_en_vivo_camara():
    """Prueba visual en tiempo real con la cámara web usando los módulos del equipo."""
    import cv2

    carpeta_captura = Path(__file__).resolve().parents[1] / "captura"
    sys.path.insert(0, str(carpeta_captura))

    from modulo1_cap import Modulo1Captura
    from extraccion_landmarks import ExtractorLandmarks

    captura = Modulo1Captura(fps_objetivo=30)
    extractor = ExtractorLandmarks()
    detector = DetectorBarrido()

    if not captura.iniciar():
        print("ERROR: No se pudo iniciar la camara.")
        extractor.cerrar()
        return

    ultimo_id = -1
    aviso_texto = ""
    aviso_expira = 0.0
    aviso_color = (0, 255, 0)

    try:
        while True:
            nuevo, paquete = captura.leer(ultimo_id)
            if not nuevo or paquete is None:
                time.sleep(0.005)
                continue

            ultimo_id = paquete.id_cuadro
            ahora = time.monotonic()

            # Espejar para interacción natural frente a cámara
            frame_rgb = cv2.flip(paquete.frame_rgb, 1)
            imagen = cv2.flip(paquete.frame_bgr, 1)

            manos = extractor.procesar(frame_rgb)
            extractor.dibujar(imagen, manos)

            if manos:
                mano = manos[0]
                postura = reconocer_postura(mano)
                evento_barrido = detectar_barrido(mano, detector, postura=postura, timestamp=ahora)
            else:
                postura = "REPOSO"
                evento_barrido = detectar_barrido(None, detector, postura="REPOSO", timestamp=ahora)

            # Dibujar estela del centro de la palma
            estela = detector.obtener_estela()
            for i in range(1, len(estela)):
                p1 = (estela[i - 1][0], estela[i - 1][1])
                p2 = (estela[i][0], estela[i][1])
                color_trazo = (0, 220, 255) if estela[i][2] == "MANO_ABIERTA" else (130, 130, 130)
                cv2.line(imagen, p1, p2, color_trazo, 3, cv2.LINE_AA)

            if evento_barrido == "BARRIDO_DERECHA":
                aviso_texto = ">> BARRIDO_DERECHA (Siguiente Diapositiva)"
                aviso_color = (50, 230, 80)
                aviso_expira = ahora + 1.2
                print("DETECTADO:", evento_barrido)
            elif evento_barrido == "BARRIDO_IZQUIERDA":
                aviso_texto = "<< BARRIDO_IZQUIERDA (Diapositiva Anterior)"
                aviso_color = (255, 190, 30)
                aviso_expira = ahora + 1.2
                print("DETECTADO:", evento_barrido)

            cv2.putText(
                imagen,
                f"Postura: {postura}",
                (20, 80),
                cv2.FONT_HERSHEY_SIMPLEX,
                0.8,
                (0, 255, 0),
                2,
            )

            if ahora < aviso_expira and aviso_texto:
                h, w = imagen.shape[:2]
                cv2.rectangle(imagen, (20, h - 95), (w - 20, h - 25), (20, 20, 25), -1)
                cv2.rectangle(imagen, (20, h - 95), (w - 20, h - 25), aviso_color, 3)
                cv2.putText(
                    imagen,
                    aviso_texto,
                    (40, h - 50),
                    cv2.FONT_HERSHEY_SIMPLEX,
                    0.95,
                    aviso_color,
                    3,
                    cv2.LINE_AA,
                )

            cv2.imshow("AIRE - Prueba T1.2.2 Barrido Lateral (Benjamin Abde)", imagen)
            if cv2.waitKey(1) & 0xFF in (ord("q"), 27):
                break

    finally:
        captura.detener()
        extractor.cerrar()
        cv2.destroyAllWindows()


if __name__ == "__main__":
    probar_barrido_derecha()
    probar_barrido_izquierda()
    probar_barrido_tras_reposo()
    probar_rechazo_desde_puntero()
    probar_inhibicion_retorno_cooldown()
    probar_rechazo_salto_brusco()
    print("\n=== TODAS LAS PRUEBAS SIMULADAS DE T1.2.2 SUPERADAS CON EXITO ===")

    if "--camara" in sys.argv:
        probar_en_vivo_camara()
