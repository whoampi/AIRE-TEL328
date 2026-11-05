"""T2.1.1 - Paulo: cámara, comparación crudo/One Euro y evidencia.

Ejecutar desde la raíz: python src/calibracion/prueba_estabilizacion.py
"""

import argparse
import csv
from datetime import datetime
from pathlib import Path
import sys
import time

from estabilizacion_puntero import EstabilizadorPuntero, mapear_a_pantalla

SRC = Path(__file__).resolve().parents[1]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cam", type=int, default=None)
    parser.add_argument("--modelo", type=Path, default=SRC / "captura/hand_landmarker.task")
    parser.add_argument("--sin-overlay", action="store_true", help="Solo ventana comparativa")
    parser.add_argument("--sin-espejo", action="store_true")
    parser.add_argument("--min-cutoff", type=float, default=1.2)
    parser.add_argument("--beta", type=float, default=0.015)
    parser.add_argument("--salida", type=Path,
                        default=Path(__file__).resolve().parent / "evidencia/T2_1_1")
    args = parser.parse_args()
    try:
        estabilizador = EstabilizadorPuntero(args.min_cutoff, args.beta)
    except ValueError as exc:
        parser.error(str(exc))
    if not args.modelo.is_file():
        parser.error(f"Falta el modelo: {args.modelo}. Usa --modelo RUTA si está en otra carpeta.")

    for carpeta in ("captura", "gestos", "acciones"):
        sys.path.insert(0, str(SRC / carpeta))
    try:
        import cv2
        import numpy as np
        from modulo1_cap import Modulo1Captura
        from extraccion_landmarks import ExtractorLandmarks
        from reconocimiento_posturas import reconocer_postura
        from puntero_virtual import PunteroVirtual
    except ImportError as exc:
        parser.error(f"Dependencia faltante: {exc}. Consulta ENTREGA_T2_1_1.md.")

    captura = Modulo1Captura(indice_cam=args.cam, ancho=640, alto=480)
    extractor = None
    puntero = None
    video = None
    datos = None
    pantalla = (1280, 720)  # Referencia explícita para la demo sin overlay.
    ventana = "AIRE T2.1.1 - Paulo"
    ultimo_id = -1
    ultimo_frame_t = time.monotonic()
    filtrar = True
    quieto = False
    fase = 0
    grabados = 0
    inicio_rec = None
    ultimo_panel = None
    try:
        extractor = ExtractorLandmarks(ruta_modelo=str(args.modelo), max_manos=1)
        if not args.sin_overlay:
            puntero = PunteroVirtual(radio=12)
            if not puntero.iniciar():
                raise RuntimeError("No se pudo abrir el overlay; prueba --sin-overlay.")
            pantalla = puntero.resolucion
        if not captura.iniciar():
            raise RuntimeError("No se pudo abrir la cámara. Prueba --cam 0 o --cam 1.")
        cv2.namedWindow(ventana, cv2.WINDOW_NORMAL)
        print("F: filtro ON/OFF | R: grabar/detener | E: fase quieta | S: foto | Q/Esc: salir")
        while True:
            nuevo, paquete = captura.leer(ultimo_id)
            ahora = time.monotonic()
            if nuevo and paquete is not None:
                ultimo_id = paquete.id_cuadro
                ultimo_frame_t = ahora
                t0 = time.perf_counter()
                manos = extractor.procesar(paquete.frame_rgb, timestamp_ms=paquete.timestamp_ms)
                mano = manos[0] if manos else None
                postura = reconocer_postura(mano)
                crudo = None
                if mano is not None and postura == "PUNTERO":
                    crudo = mapear_a_pantalla(mano.punta_indice,
                                             (paquete.ancho, paquete.alto), pantalla,
                                             espejo=not args.sin_espejo)
                estable = estabilizador.actualizar(
                    crudo, ahora, identidad=mano.tipo_mano if mano else None)
                salida = estable if filtrar else crudo
                if puntero:
                    if salida is None:
                        puntero.ocultar()
                    else:
                        puntero.mover(round(salida[0]), round(salida[1]))
                        puntero.mostrar()
                proceso_ms = (time.perf_counter() - t0) * 1000
                imagen = paquete.frame_bgr.copy()
                extractor.dibujar(imagen, manos)
                if not args.sin_espejo:
                    imagen = cv2.flip(imagen, 1)
                imagen = cv2.resize(imagen, (640, 480))
                panel = np.zeros((640, 1280, 3), dtype=np.uint8)
                panel[160:, :640] = imagen
                cv2.rectangle(panel, (650, 170), (1260, 610), (80, 80, 80), 1)
                for punto, color in ((crudo, (0, 160, 255)), (estable, (0, 255, 80))):
                    if punto is not None:
                        px = 650 + round(punto[0] / (pantalla[0] - 1) * 610)
                        py = 170 + round(punto[1] / (pantalla[1] - 1) * 440)
                        cv2.circle(panel, (px, py), 8, color, 2)
                lineas = [
                    f"T2.1.1 Paulo | One Euro {'ON' if filtrar else 'OFF'} | {postura}",
                    f"Naranja: crudo | Verde: filtrado | Pantalla: {pantalla[0]}x{pantalla[1]}",
                    f"Mapeo proporcional SIN homografia | cutoff={args.min_cutoff} beta={args.beta}",
                    f"R: REC | F: filtro | E: quieto | S: foto | Q: salir | REC {'SI' if video else 'NO'} | Quieto {'SI' if quieto else 'NO'}",
                    f"Procesamiento: {proceso_ms:.1f} ms (no es latencia extremo a extremo)",
                ]
                for i, texto in enumerate(lineas):
                    cv2.putText(panel, texto, (12, 25 + i * 28),
                                cv2.FONT_HERSHEY_SIMPLEX, 0.57, (240, 240, 240), 1)
                ultimo_panel = panel
                cv2.imshow(ventana, panel)
                if video:
                    escritor.writerow([f"{ahora-inicio_rec:.6f}", postura,
                                       *(crudo if crudo else ("", "")),
                                       *(estable if estable else ("", "")),
                                       int(filtrar), int(quieto), fase, f"{proceso_ms:.3f}"])
            elif ahora - ultimo_frame_t > 0.25:
                estabilizador.reiniciar()
                if puntero:
                    puntero.ocultar()
                if ultimo_panel is not None:
                    ultimo_panel = ultimo_panel.copy()
                    ultimo_panel[160:] = 0
                    cv2.putText(ultimo_panel, "SIN FOTOGRAMAS - PUNTERO OCULTO", (30, 300),
                                cv2.FONT_HERSHEY_SIMPLEX, 0.8, (0, 160, 255), 2)
                    cv2.imshow(ventana, ultimo_panel)
            else:
                time.sleep(0.002)
            if video and ultimo_panel is not None:
                # Muestreo a tiempo real: repetir la vista si la inferencia baja de 20 FPS.
                objetivo = int((time.monotonic() - inicio_rec) * 20)
                while grabados < objetivo:
                    video.write(ultimo_panel)
                    grabados += 1
            tecla = cv2.waitKey(1) & 0xFF
            if tecla in (ord("q"), 27) or cv2.getWindowProperty(ventana, cv2.WND_PROP_VISIBLE) < 1:
                break
            if tecla == ord("f"):
                filtrar = not filtrar
            elif tecla == ord("e"):
                quieto = not quieto
                fase += 1
            elif tecla == ord("s") and ultimo_panel is not None:
                args.salida.mkdir(parents=True, exist_ok=True)
                ruta = args.salida / f"captura_{datetime.now():%Y%m%d_%H%M%S_%f}.png"
                if not cv2.imwrite(str(ruta), ultimo_panel):
                    raise RuntimeError(f"No se pudo guardar {ruta}")
                print(f"Captura: {ruta}")
            elif tecla == ord("r"):
                if video:
                    video.release()
                    video = None
                    datos.close()
                    datos = None
                    print("Grabación finalizada.")
                elif ultimo_panel is not None:
                    args.salida.mkdir(parents=True, exist_ok=True)
                    base = args.salida / f"paulo_T2_1_1_{datetime.now():%Y%m%d_%H%M%S_%f}"
                    video = cv2.VideoWriter(str(base.with_suffix(".mp4")),
                                            cv2.VideoWriter_fourcc(*"mp4v"), 20, (1280, 640))
                    if not video.isOpened():
                        raise RuntimeError("No se pudo iniciar el grabador MP4.")
                    datos = base.with_suffix(".csv").open("w", newline="", encoding="utf-8")
                    escritor = csv.writer(datos)
                    escritor.writerow(["tiempo_s", "postura", "crudo_x_px", "crudo_y_px",
                                       "filtrado_x_px", "filtrado_y_px", "filtro_activo",
                                       "quieto", "fase", "procesamiento_ms"])
                    inicio_rec = time.monotonic()
                    grabados = 0
                    print(f"Grabando: {base}.mp4 y .csv")
    finally:
        if video is not None:
            video.release()
        if datos is not None:
            datos.close()
        captura.detener()
        if extractor is not None:
            extractor.cerrar()
        if puntero is not None:
            puntero.cerrar()
        cv2.destroyAllWindows()


if __name__ == "__main__":
    main()
