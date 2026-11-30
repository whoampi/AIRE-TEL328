"""
AIRE - Demo: identificación y seguimiento del expositor (RF4)
Responsable: Alonso Toro

1. Todas las personas en escena se detectan con MediaPipe Pose (gris).
2. Quien mantenga la palma abierta arriba 5 s (configurable con --segundos)
   se fija como EXPOSITOR (verde). Sobre cada candidato se dibuja su barra
   de progreso.
3. Se sigue su posición aunque baje la mano, camine o lo tapen un momento
   (naranjo = OCLUIDO, posición predicha; morado = REIDENTIFICANDO).

Uso (desde la raíz del repo):
  python3 src/captura/prueba_expositor.py                      # cámara
  python3 src/captura/prueba_expositor.py --video sala.mp4     # video de prueba
  python3 src/captura/prueba_expositor.py --mosaico            # sala grande / personas lejanas
  python3 src/captura/prueba_expositor.py --grabar evidencia.mp4

Teclas: r = reiniciar (olvidar expositor), q / Esc = salir
"""

import argparse
import sys
import time
from pathlib import Path

import cv2

CARPETA = Path(__file__).resolve().parent
sys.path.insert(0, str(CARPETA))
sys.path.insert(0, str(CARPETA.parent / "gestos"))

from deteccion_barrido import DetectorBarrido, detectar_barrido
from deteccion_personas import DetectorManosRecorte, DetectorPersonas, ampliar_caja, fusionar_manos
from maquina_estados import Evento, MaquinaEstados
from reconocimiento_posturas import reconocer_postura
from seguimiento_expositor import EstadoSeguimiento, SeguidorExpositor

CONEXIONES_POSE = [
    (11, 12), (11, 13), (13, 15), (12, 14), (14, 16),
    (11, 23), (12, 24), (23, 24), (23, 25), (25, 27), (24, 26), (26, 28),
]
COLORES = {
    EstadoSeguimiento.SIGUIENDO: (0, 220, 0),
    EstadoSeguimiento.OCLUIDO: (0, 165, 255),
    EstadoSeguimiento.REIDENTIFICANDO: (200, 80, 200),
    EstadoSeguimiento.BUSCANDO: (0, 200, 255),
}


def dibujar_esqueleto(img, persona, color, grosor=1):
    for a, b in CONEXIONES_POSE:
        if persona.visible(a, 0.4) and persona.visible(b, 0.4):
            pa = tuple(int(v) for v in persona.landmarks[a])
            pb = tuple(int(v) for v in persona.landmarks[b])
            cv2.line(img, pa, pb, color, grosor, cv2.LINE_AA)


def dibujar_caja(img, caja, color, grosor=2):
    x, y, w, h = (int(v) for v in caja)
    cv2.rectangle(img, (x, y), (x + w, y + h), color, grosor, cv2.LINE_AA)


def dibujar(
    img,
    personas,
    manos,
    res,
    fps,
    seguidor,
    postura_exp="REPOSO",
    estado_gestos="REPOSO",
    ultima_accion=None,
    caja_dibujo=None,
    manos_panel=None,
):
    for p in personas:
        dibujar_esqueleto(img, p, (150, 150, 150))
    for m in manos:
        es_exp = seguidor.es_mano_del_expositor(m)
        color = (0, 255, 0) if es_exp else (120, 120, 120)
        for pt in m.puntos_px:
            cv2.circle(img, pt, 2, color, -1, cv2.LINE_AA)

    # Candidatos con barra de progreso RF4
    for c in res.candidatos:
        x, y, w, _ = (int(v) for v in c.caja)
        dibujar_caja(img, c.caja, (0, 200, 255), 1)
        cv2.rectangle(img, (x, y - 14), (x + w, y - 6), (60, 60, 60), -1)
        cv2.rectangle(img, (x, y - 14), (x + int(w * c.progreso), y - 6), (0, 200, 255), -1)
        txt = f"#{c.id_pista} {c.progreso * seguidor.duracion_inicio_s:.1f}s" + ("" if c.palma_confirmada else " (palma?)")
        cv2.putText(img, txt, (x, y - 18), cv2.FONT_HERSHEY_SIMPLEX, 0.5, (0, 200, 255), 1, cv2.LINE_AA)

    color = COLORES[res.estado]
    if res.expositor is not None:
        dibujar_esqueleto(img, res.expositor, color, 3)
    caja_actual = caja_dibujo if caja_dibujo is not None else res.caja
    if caja_actual is not None:
        dibujar_caja(img, caja_actual, color, 3 if res.estado == EstadoSeguimiento.SIGUIENDO else 1)
        x, y = int(caja_actual[0]), int(caja_actual[1])
        cv2.putText(img, f"EXPOSITOR #{res.id_expositor}", (x, y - 8),
                    cv2.FONT_HERSHEY_SIMPLEX, 0.7, color, 2, cv2.LINE_AA)
    if res.posicion is not None:
        cv2.drawMarker(img, (int(res.posicion[0]), int(res.posicion[1])), color, cv2.MARKER_CROSS, 22, 2)

    # Panel de estado
    if res.estado == EstadoSeguimiento.BUSCANDO:
        linea = f"BUSCANDO: palma abierta arriba {seguidor.duracion_inicio_s:.0f}s ({res.progreso_inicio * 100:.0f}%)"
    elif res.estado == EstadoSeguimiento.SIGUIENDO:
        sim = "-" if res.similitud_apariencia is None else f"{res.similitud_apariencia:.2f}"
        linea = f"SIGUIENDO expositor #{res.id_expositor}  apariencia={sim}"
    else:
        linea = f"{res.estado.value}: perdido hace {res.tiempo_perdido_s:.1f}s"
    cv2.rectangle(img, (8, 8), (700, 62), (0, 0, 0), -1)
    cv2.putText(img, linea, (16, 32), cv2.FONT_HERSHEY_SIMPLEX, 0.65, color, 2, cv2.LINE_AA)
    cv2.putText(img, f"personas={len(personas)}  manos={len(manos)}  {fps:.1f} fps  (r=reiniciar q=salir)",
                (16, 54), cv2.FONT_HERSHEY_SIMPLEX, 0.5, (220, 220, 220), 1, cv2.LINE_AA)

    # Panel lateral con detalle de la mano del expositor (dedos abiertos, estado, etc.)
    manos_mostrar = manos_panel if manos_panel is not None else res.manos_expositor
    if res.estado == EstadoSeguimiento.SIGUIENDO:
        h_img, w_img = img.shape[:2]
        px0 = max(10, w_img - 380)
        cv2.rectangle(img, (px0, 10), (w_img - 10, 195), (20, 20, 20), -1)
        cv2.rectangle(img, (px0, 10), (w_img - 10, 195), (0, 220, 0), 1)
        cv2.putText(img, "MANO DEL EXPOSITOR", (px0 + 12, 34),
                    cv2.FONT_HERSHEY_SIMPLEX, 0.58, (0, 220, 0), 2, cv2.LINE_AA)
        if manos_mostrar:
            m = manos_mostrar[0]
            dedos_txt = ", ".join(m.nombres_dedos_abiertos) if m.nombres_dedos_abiertos else "Ninguno"
            lineas_mano = [
                f"Mano: {m.tipo_mano} ({m.confianza*100:.0f}%)",
                f"Postura: {postura_exp} ({m.dedos_abiertos}/5)",
                f"Dedos: {dedos_txt}",
                f"Modo: {estado_gestos}",
                f"Accion: {ultima_accion or '-'}",
                f"Indice: {m.punta_indice}",
            ]
        else:
            lineas_mano = [
                "Mano no visible en este frame",
                f"Modo: {estado_gestos}",
                f"Accion: {ultima_accion or '-'}",
            ]
        for idx, l_txt in enumerate(lineas_mano):
            cv2.putText(img, l_txt, (px0 + 12, 58 + idx * 21),
                        cv2.FONT_HERSHEY_SIMPLEX, 0.46, (235, 235, 235), 1, cv2.LINE_AA)
    return img


def main() -> None:
    ap = argparse.ArgumentParser(description="Identificación y seguimiento del expositor (RF4)")
    ap.add_argument("--camara", type=int, default=None, help="Índice de cámara")
    ap.add_argument("--video", type=str, default=None, help="Archivo de video en vez de cámara")
    ap.add_argument("--segundos", type=float, default=5.0, help="Duración del gesto RF4")
    ap.add_argument("--max-personas", type=int, default=4)
    ap.add_argument("--mosaico", action="store_true", help="Revisar también mitades ampliadas del cuadro (personas lejanas)")
    ap.add_argument("--sin-palma", action="store_true", help="Aceptar solo brazo levantado si la mano no se distingue")
    ap.add_argument("--permitir-cambio", action="store_true", help="Otro puede tomar el control repitiendo RF4")
    ap.add_argument("--grabar", type=str, default=None, help="Guardar el video anotado (evidencia)")
    ap.add_argument("--ancho-proceso", type=int, default=0,
                    help="Ancho máximo de procesamiento (0: original). Ejemplo: 960")
    ap.add_argument("--paso", type=int, default=1,
                    help="Procesar uno de cada N cuadros de video (1: todos, 2: más rápido)")
    args = ap.parse_args()
    if args.ancho_proceso < 0 or args.paso < 1:
        ap.error("El ancho debe ser no negativo y el paso mayor o igual a uno.")
    if args.paso != 1 and not args.video:
        ap.error("--paso solo se aplica a archivos de video.")

    det_personas = DetectorPersonas(max_personas=args.max_personas)
    det_manos = DetectorManosRecorte()
    seguidor = SeguidorExpositor(
        duracion_inicio_s=args.segundos,
        requiere_palma=not args.sin_palma,
        permitir_cambio_expositor=args.permitir_cambio,
    )
    detector_barrido = DetectorBarrido()
    maquina_gestos = MaquinaEstados()
    postura_exp = "REPOSO"
    ultima_accion = None

    cap_video, captura = None, None
    fps_video = 30.0
    if args.video:
        cap_video = cv2.VideoCapture(args.video)
        if not cap_video.isOpened():
            print(f"ERROR: no se pudo abrir {args.video}")
            return
        fps_video = cap_video.get(cv2.CAP_PROP_FPS) or 30.0
    else:
        from modulo1_cap import Modulo1Captura
        captura = Modulo1Captura(indice_cam=args.camara, fps_objetivo=60)
        if not captura.iniciar():
            print("ERROR: no se pudo iniciar la cámara")
            return

    n_frame, ultimo_id = 0, -1
    n_procesados = 0
    escritor = None
    cv2.namedWindow("AIRE - Seguimiento del expositor (RF4)", cv2.WINDOW_AUTOSIZE)
    # La vista se ajusta proporcionalmente; la ventana no estira la imagen.
    fps, t_prev = 0.0, time.perf_counter()
    ultima_mano_exp = None
    t_ultima_mano = 0.0
    caja_suave = None
    try:
        while True:
            if cap_video is not None:
                ok, frame = cap_video.read()
                if not ok:
                    break
                t = n_frame / fps_video  # tiempo del video: la duración del gesto es real aunque se procese lento
            else:
                nuevo, paquete = captura.leer(ultimo_id)
                if not nuevo or paquete is None:
                    time.sleep(0.005)
                    continue
                ultimo_id, frame = paquete.id_cuadro, paquete.frame_bgr
                t = paquete.timestamp_ms / 1000.0
            n_frame += 1
            if cap_video is not None and (n_frame - 1) % args.paso != 0:
                continue
            # Se conserva el tiempo del archivo, incluso al omitir cuadros.
            if args.ancho_proceso and frame.shape[1] > args.ancho_proceso:
                alto_proceso = max(1, round(frame.shape[0] * args.ancho_proceso / frame.shape[1]))
                frame = cv2.resize(frame, (args.ancho_proceso, alto_proceso), interpolation=cv2.INTER_AREA)

            n_procesados += 1

            # Zoom sobre el expositor (o donde se le vio por última vez)
            previo = seguidor.ultimo_resultado
            zoom = [ampliar_caja(previo.caja, 1.6)] if previo.caja is not None else []
            usar_mosaico = args.mosaico and (not seguidor.expositor_identificado) and (n_procesados % 5 == 1)
            personas = det_personas.detectar(frame, regiones_zoom=zoom, mosaico=usar_mosaico)

            # Recortes de manos solo cada pocos frames para mantener buen FPS en CPU
            manos = []
            cada_n = 2 if seguidor.expositor_identificado else 3
            if n_procesados % cada_n == 0:
                for j, lado in seguidor.munecas_de_interes(personas, max_recortes=2):
                    m = det_manos.detectar(frame, personas[j], lado)
                    if m is not None:
                        manos = fusionar_manos(manos, [m])

            res = seguidor.actualizar(personas, manos, timestamp=t, frame_bgr=frame)

            # Integración con módulo de gestos (Fernanda): solo con detecciones frescas del expositor
            if res.estado == EstadoSeguimiento.SIGUIENDO and res.manos_expositor:
                mano_exp = res.manos_expositor[0]
                postura_exp = reconocer_postura(mano_exp)
                barrido = detectar_barrido(mano_exp, detector_barrido, postura=postura_exp, timestamp=t)
                evento = Evento(barrido) if barrido else Evento(postura_exp)
                accion = maquina_gestos.procesar_evento(evento)
                if accion:
                    ultima_accion = accion
            elif res.estado != EstadoSeguimiento.SIGUIENDO:
                postura_exp = "REPOSO"

            # Evitar parpadeo en el panel lateral sin mutar `seguidor.ultimo_resultado`
            manos_panel = res.manos_expositor
            if res.manos_expositor:
                ultima_mano_exp = res.manos_expositor
                t_ultima_mano = t
            elif t - t_ultima_mano <= 0.4 and ultima_mano_exp:
                manos_panel = ultima_mano_exp

            # Suavizar solo la caja de dibujo (sin alterar `res.caja` usado para zoom)
            if res.caja is not None:
                if caja_suave is None:
                    caja_suave = res.caja
                else:
                    a = 0.35
                    caja_suave = tuple(a * n + (1 - a) * v for n, v in zip(res.caja, caja_suave))
            else:
                caja_suave = None

            ahora = time.perf_counter()
            fps = 0.9 * fps + 0.1 / max(ahora - t_prev, 1e-6)
            t_prev = ahora

            vista = dibujar(
                frame.copy(), personas, manos, res, fps, seguidor,
                postura_exp=postura_exp,
                estado_gestos=maquina_gestos.estado.value,
                ultima_accion=ultima_accion,
                caja_dibujo=caja_suave,
                manos_panel=manos_panel,
            )
            if args.grabar:
                if escritor is None:
                    h, w = vista.shape[:2]
                    escritor = cv2.VideoWriter(args.grabar, cv2.VideoWriter_fourcc(*"mp4v"), fps_video / args.paso, (w, h))
                escritor.write(vista)

            # Ajustar solo la vista previa, manteniendo la relación ancho/alto.
            alto_vista, ancho_vista = vista.shape[:2]
            escala_vista = min(1280 / ancho_vista, 720 / alto_vista, 1.0)
            previa = cv2.resize(
                vista, (max(1, round(ancho_vista * escala_vista)),
                        max(1, round(alto_vista * escala_vista))),
                interpolation=cv2.INTER_AREA,
            )
            cv2.imshow("AIRE - Seguimiento del expositor (RF4)", previa)
            tecla = cv2.waitKey(1) & 0xFF
            if tecla == ord("r"):
                seguidor.reiniciar()
                detector_barrido = DetectorBarrido()
                maquina_gestos = MaquinaEstados()
                postura_exp = "REPOSO"
                ultima_accion = None
                ultima_mano_exp = None
                caja_suave = None
            elif tecla in (ord("q"), 27):
                break
    finally:
        if escritor is not None:
            escritor.release()
        if cap_video is not None:
            cap_video.release()
        if captura is not None:
            captura.detener()
        det_personas.cerrar()
        det_manos.cerrar()
        cv2.destroyAllWindows()


if __name__ == "__main__":
    main()
