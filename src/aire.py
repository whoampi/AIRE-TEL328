"""T3.3.1 - Paulo: calibración, seguimiento RF4, navegación y puntero."""

import argparse
from dataclasses import dataclass
import math
from pathlib import Path
import subprocess
import sys
import time

SRC = Path(__file__).resolve().parent
for carpeta in ('captura', 'gestos', 'acciones', 'calibracion'):
    sys.path.insert(0, str(SRC / carpeta))

from puntero_calibrado import PunteroCalibrado, cargar_calibracion
from reconocimiento_posturas import reconocer_postura
from deteccion_barrido import DetectorBarrido
from maquina_estados import MaquinaEstados, Evento, Estado


@dataclass
class SalidaAire:
    postura: str = 'REPOSO'
    modo: str = 'REPOSO'
    punto: object = None
    accion: object = None


class ControlAire:
    """Une módulos del equipo. No abre cámara, ventanas ni envía teclas."""

    def __init__(self, calibracion, pegar_bordes=True):
        # pegar_bordes: fuera de la zona calibrada el puntero queda en el borde de la
        # presentación en vez de desaparecer.
        self.puntero = PunteroCalibrado(calibracion, pegar_bordes=pegar_bordes)
        # Pose + recortes de mano en CPU pueden superar 250 ms puntualmente sin ser pérdida real.
        self.puntero.estabilizador.pausa_max_s = 0.6
        self.reiniciar()

    def reiniciar(self):
        self.detector = DetectorBarrido(cooldown_s=1.5)
        self.maquina = MaquinaEstados()
        self.maquina.cooldown = 1.5
        self.puntero.estabilizador.reiniciar()
        self.identidad = None
        self.ultimo_t = None

    def procesar(self, seguimiento, tam_camara, timestamp):
        calib = self.puntero.calibracion
        if tuple(tam_camara) != (calib.camera_width, calib.camera_height):
            self.reiniciar()
            raise ValueError('La resolución de entrada difiere del JSON. Vuelve a calibrar.')
        if not math.isfinite(timestamp):
            self.reiniciar()
            return SalidaAire()
        if self.ultimo_t is not None and timestamp <= self.ultimo_t:
            self.reiniciar()
        estado = getattr(seguimiento.estado, 'value', seguimiento.estado)
        manos = seguimiento.manos_expositor if estado == 'SIGUIENDO' else []
        if not manos or seguimiento.id_expositor is None:
            self.reiniciar()
            return SalidaAire()
        # Si hay varias manos del expositor, priorizar la que esté en postura activa
        # (PUNTERO o MANO_ABIERTA) sobre una mano en REPOSO, desempatando por la mano previa.
        tipo_previo = self.identidad[1] if self.identidad else None
        prioridad = {'PUNTERO': 3, 'MANO_ABIERTA': 2, 'TRANSICION': 1, 'REPOSO': 0}
        mano, postura = max(
            ((m, reconocer_postura(m)) for m in manos),
            key=lambda item: (prioridad.get(item[1], 0), item[0].tipo_mano == tipo_previo),
        )
        identidad = (seguimiento.id_expositor, mano.tipo_mano)
        if identidad != self.identidad:
            self.reiniciar()
            self.identidad = identidad
        self.ultimo_t = timestamp
        barrido = self.detector.actualizar(mano, postura=postura, timestamp=timestamp)
        accion = self.maquina.procesar_evento(Evento(barrido or postura))
        # Respetar la histéresis de MaquinaEstados: 1-2 cuadros de TRANSICION no apagan
        # el puntero bruscamente, mientras que REPOSO o 3 TRANSICION lo ocultan de inmediato.
        activo = self.maquina.estado == Estado.PUNTERO and postura in ('PUNTERO', 'TRANSICION')
        punto = self.puntero.actualizar(mano.punta_indice, tam_camara, timestamp,
                                       activo=activo, identidad=identidad)
        # ACTIVAR_PUNTERO es interno: solo las acciones de barrido van al teclado.
        if accion not in ('BARRIDO_DERECHA', 'BARRIDO_IZQUIERDA'):
            accion = None
        return SalidaAire(postura, self.maquina.estado.value, punto, accion)


def aplicar_salida(salida, overlay=None, teclado=None):
    """Único punto de efectos externos, sustituible por dobles en pruebas."""
    if overlay is not None:
        if salida.punto is None:
            overlay.ocultar()
        else:
            overlay.mover(round(salida.punto[0]), round(salida.punto[1]))
            overlay.mostrar()
    if teclado is not None and salida.accion is not None:
        teclado.ejecutar(salida.accion)


def preparar_calibracion(args):
    if args.calibrar or not args.calibracion.is_file():
        if args.video:
            raise ValueError('Para videos indica un JSON calibrado sobre esa misma toma con --calibracion.')
        from puntero_virtual import detectar_resolucion_pantalla
        ancho, alto = detectar_resolucion_pantalla()
        comando = [sys.executable, str(SRC / 'calibracion/calibrar_esquinas.py'),
                   '--ancho', str(ancho), '--alto', str(alto),
                   '--salida', str(args.calibracion)]
        if args.cam is not None:
            comando += ['--camara', str(args.cam)]
        print('Marca las cuatro esquinas, guarda con S y sal con Q.', flush=True)
        subprocess.run(comando, check=True)
    return cargar_calibracion(args.calibracion)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--cam', type=int, default=None)
    parser.add_argument('--calibracion', type=Path, default=SRC / 'calibracion/calibracion.json')
    parser.add_argument('--calibrar', action='store_true', help='Abrir primero la calibración manual del equipo')
    parser.add_argument('--video', type=Path, help='Diagnóstico desde archivo, sin teclado ni overlay')
    parser.add_argument('--prueba', action='store_true', help='No enviar teclas ni abrir el láser')
    parser.add_argument('--sin-ventana', action='store_true', help='Diagnóstico sin vista previa')
    parser.add_argument('--max-cuadros', type=int, default=0, help='Límite de diagnóstico (0: hasta finalizar)')
    parser.add_argument('--mosaico', action='store_true')
    parser.add_argument('--ocultar-fuera', action='store_true',
                        help='Ocultar el puntero fuera de la zona calibrada (por defecto queda en el borde)')
    args = parser.parse_args()
    if args.max_cuadros < 0:
        parser.error('--max-cuadros no puede ser negativo.')
    if args.sin_ventana and not (args.prueba or args.video):
        parser.error('--sin-ventana requiere --prueba o --video.')
    try:
        calib = preparar_calibracion(args)
    except (ValueError, subprocess.CalledProcessError) as exc:
        parser.error(str(exc))

    import cv2
    from modulo1_cap import Modulo1Captura
    from extraccion_landmarks import ExtractorLandmarks
    from deteccion_personas import DetectorPersonas, DetectorManosRecorte, ampliar_caja, fusionar_manos
    from seguimiento_expositor import SeguidorExpositor

    captura = video = personas_det = manos_det = manos_full = overlay = None
    teclado = None
    ventana = 'AIRE - Programa integrado T3.3.1 | R: reiniciar | Q: salir'
    control = ControlAire(calib, pegar_bordes=not args.ocultar_fuera)
    seguidor = SeguidorExpositor()
    ultimo_id, n = -1, 0
    ultimo_frame = time.monotonic()
    ultima_accion = '-'
    try:
        personas_det = DetectorPersonas()
        manos_det = DetectorManosRecorte()
        manos_full = ExtractorLandmarks(max_manos=2, confianza_deteccion=0.32, confianza_seguimiento=0.32)
        diagnostico = args.prueba or args.video is not None
        if not diagnostico:
            from puntero_virtual import PunteroVirtual, detectar_resolucion_pantalla
            from keyboard_emulator import KeyboardEmulator
            if detectar_resolucion_pantalla() != (calib.target_width, calib.target_height):
                raise ValueError('La pantalla principal no coincide con el JSON. Usa --calibrar.')
            teclado = KeyboardEmulator()
            overlay = PunteroVirtual(radio=12)
            if not overlay.iniciar():
                raise RuntimeError('No se pudo iniciar el láser transparente.')
        if args.video:
            video = cv2.VideoCapture(str(args.video))
            if not video.isOpened():
                raise ValueError(f'No se pudo abrir {args.video}')
            fps = video.get(cv2.CAP_PROP_FPS)
            if not math.isfinite(fps) or fps <= 0:
                raise ValueError('El video no informa FPS válidos.')
        else:
            captura = Modulo1Captura(indice_cam=args.cam, ancho=calib.camera_width,
                                      alto=calib.camera_height)
            if not captura.iniciar():
                raise RuntimeError('No se pudo iniciar la cámara.')
        if not args.sin_ventana:
            cv2.namedWindow(ventana, cv2.WINDOW_AUTOSIZE)
        print('RF4: palma abierta sobre la cabeza durante 5 s. R: reiniciar. Q/Esc o Ctrl+C: salir.', flush=True)
        if diagnostico:
            print('DIAGNÓSTICO: sin teclas ni láser sobre el escritorio.', flush=True)
        while not args.max_cuadros or n < args.max_cuadros:
            if video is not None:
                ok, frame = video.read()
                if not ok:
                    break
                timestamp = n / fps
            else:
                nuevo, paquete = captura.leer(ultimo_id)
                if not nuevo or paquete is None:
                    if time.monotonic() - ultimo_frame > 0.6:
                        control.reiniciar()
                        aplicar_salida(SalidaAire(), overlay, teclado)
                    if not args.sin_ventana and cv2.waitKey(1) & 0xFF in (ord('q'), 27):
                        break
                    time.sleep(0.005)
                    continue
                ultimo_id = paquete.id_cuadro
                frame = paquete.frame_bgr
                timestamp = paquete.timestamp_ms / 1000.0
            ultimo_frame = time.monotonic()
            tam = (frame.shape[1], frame.shape[0])
            if tam != (calib.camera_width, calib.camera_height):
                raise ValueError('Cámara/video y JSON tienen distinta resolución. Recalibra esa fuente.')
            inicio_proceso = time.perf_counter()
            previo = seguidor.ultimo_resultado
            zoom = [ampliar_caja(previo.caja, 1.6)] if previo.caja is not None else []
            personas = personas_det.detectar(frame, regiones_zoom=zoom,
                mosaico=args.mosaico and not seguidor.expositor_identificado and n % 5 == 0)
            manos = []
            for j, lado in seguidor.munecas_de_interes(personas, max_recortes=2):
                mano = manos_det.detectar(frame, personas[j], lado)
                if mano is not None:
                    manos = fusionar_manos(manos, [mano])
            # Respaldo sobre frame completo solo si el recorte de muñeca falló con el expositor activo
            if seguidor.expositor_identificado and not manos and manos_full is not None:
                manos_respaldo = manos_full.procesar(frame, es_rgb=False, timestamp_ms=int(timestamp * 1000) + 1)
                if manos_respaldo:
                    manos = fusionar_manos(manos, manos_respaldo)
            seguimiento = seguidor.actualizar(personas, manos, timestamp=timestamp, frame_bgr=frame)
            salida = control.procesar(seguimiento, tam, timestamp)
            aplicar_salida(salida, overlay, teclado)
            if salida.accion:
                ultima_accion = salida.accion
                print(f'Acción: {ultima_accion}', flush=True)
            n += 1
            if not args.sin_ventana:
                from prueba_expositor import dibujar
                fps_proceso = 1.0 / max(time.perf_counter() - inicio_proceso, 1e-6)
                vista = dibujar(frame.copy(), personas, manos, seguimiento, fps_proceso, seguidor,
                                postura_exp=salida.postura, estado_gestos=salida.modo,
                                ultima_accion=ultima_accion)
                if salida.punto is not None:
                    # Referencia del punto proyectado, sin cambiar la H de la cámara.
                    x = round(salida.punto[0] / calib.target_width * (tam[0] - 1))
                    y = round(salida.punto[1] / calib.target_height * (tam[1] - 1))
                    cv2.circle(vista, (x, y), 9, (0, 0, 255), 2)
                escala = min(1280 / tam[0], 720 / tam[1], 1.0)
                cv2.imshow(ventana, cv2.resize(vista, (round(tam[0] * escala), round(tam[1] * escala))))
                tecla = cv2.waitKey(1) & 0xFF
                if tecla in (ord('q'), 27) or cv2.getWindowProperty(ventana, cv2.WND_PROP_VISIBLE) < 1:
                    break
                if tecla == ord('r'):
                    seguidor.reiniciar()
                    control.reiniciar()
                    aplicar_salida(SalidaAire(), overlay, teclado)
                    ultima_accion = '-'
        print(f'Procesamiento finalizado: {n} cuadros.', flush=True)
    finally:
        if overlay is not None:
            overlay.cerrar()
        if captura is not None:
            captura.detener()
        if video is not None:
            video.release()
        if manos_det is not None:
            manos_det.cerrar()
        if manos_full is not None:
            manos_full.cerrar()
        if personas_det is not None:
            personas_det.cerrar()
        if not args.sin_ventana:
            cv2.destroyAllWindows()


if __name__ == '__main__':
    try:
        main()
    except KeyboardInterrupt:
        print('AIRE finalizado.')
    except (ValueError, RuntimeError, FileNotFoundError) as exc:
        print(f'ERROR: {exc}', file=sys.stderr)
        sys.exit(1)
