"""
AIRE - T2.2.3: Integrar el filtro en vivo con la cámara, la postura de puntero y la ventana transparente
Responsable: Benjamín Abde
Entregable oficial: Código + video corto + CSV

Integra en tiempo real:
  1. Cámara web y extracción de landmarks (Modulo1Captura + ExtractorLandmarks).
  2. Clasificación geométrica de la postura PUNTERO (reconocer_postura).
  3. Mapeo a coordenadas de pantalla (usa calibracion.json con homografía si existe,
     o mapeo proporcional con espejo horizontal como respaldo directo).
  4. Filtrado adaptativo en vivo One Euro Filter (FiltroOneEuro2D / EstabilizadorPuntero).
  5. Proyección sobre la ventana transparente click-through (PunteroVirtual).

Incluye modo guiado automático (--auto) y modo interactivo para generar el video corto (.mp4)
sincronizado a FPS reales y el registro cuantitativo (.csv) listos para entregar.
"""

import argparse
import csv
from datetime import datetime
import math
import os
from pathlib import Path
import sys
import time
from typing import List, Optional, Tuple

import numpy as np

DIR_CALIBRACION = Path(__file__).resolve().parent
DIR_SRC = DIR_CALIBRACION.parent
DIR_RAIZ = DIR_SRC.parent

for sub in ("captura", "gestos", "acciones", "calibracion"):
    ruta_sub = str(DIR_SRC / sub)
    if ruta_sub not in sys.path:
        sys.path.insert(0, ruta_sub)

from filtro_one_euro import FiltroOneEuro2D
from estabilizacion_puntero import EstabilizadorPuntero, mapear_a_pantalla
from homography import HomographyCalibrator
from reconocimiento_posturas import reconocer_postura
from seguimiento_expositor_rf4 import SeguimientoExpositorRF4


class IntegradorPunteroEnVivo:
    """
    Coordina la transformación de la punta del índice a pantalla, el suavizado
    con FiltroOneEuro2D cuando la postura es PUNTERO y el estado de visibilidad
    para la ventana transparente.
    """
    def __init__(
        self,
        resolucion_pantalla: Tuple[int, int] = (1920, 1080),
        min_cutoff: float = 1.2,
        beta: float = 0.015,
        d_cutoff: float = 1.0,
        calibrador_homografia: Optional[HomographyCalibrator] = None,
        espejo: bool = True,
        confirmaciones_entrada: int = 2,
    ):
        if confirmaciones_entrada < 1:
            raise ValueError("confirmaciones_entrada debe ser >= 1.")
        self.resolucion_pantalla = (int(resolucion_pantalla[0]), int(resolucion_pantalla[1]))
        self.estabilizador = EstabilizadorPuntero(
            min_cutoff=min_cutoff,
            beta=beta,
            d_cutoff=d_cutoff,
            pausa_max_s=0.25,
        )
        self.calibrador = calibrador_homografia
        self.espejo = espejo
        self.confirmaciones_entrada = confirmaciones_entrada
        self._racha_puntero = 0

    def reiniciar(self):
        self._racha_puntero = 0
        self.estabilizador.reiniciar()

    def _proyectar_punto(
        self, punto_cam: Tuple[float, float], tam_camara: Tuple[int, int]
    ) -> Optional[Tuple[float, float]]:
        """Proyecta (x, y) de cámara a pantalla mediante homografía o mapeo proporcional."""
        if (
            self.calibrador is not None
            and self.calibrador.is_calibrated
            and (self.calibrador.camera_width, self.calibrador.camera_height) == tuple(tam_camara)
        ):
            if not self.calibrador.is_inside_projection(*punto_cam):
                return None
            proy = self.calibrador.transform_point(*punto_cam)
            if proy is None:
                return None
            sw, sh = self.resolucion_pantalla
            return (
                min(float(sw - 1), max(0.0, proy[0])),
                min(float(sh - 1), max(0.0, proy[1])),
            )

        return mapear_a_pantalla(
            punto_cam,
            tam_camara,
            self.resolucion_pantalla,
            espejo=self.espejo,
        )

    def procesar_cuadro(
        self,
        mano,
        tam_camara: Tuple[int, int],
        timestamp: float,
        usar_filtro: bool = True,
    ) -> dict:
        """
        Procesa la mano detectada en el fotograma actual y retorna un diccionario con:
          - postura: str ('PUNTERO', 'MANO_ABIERTA', 'REPOSO', 'TRANSICION')
          - activo: bool (True si el puntero transparente debe mostrarse)
          - crudo_pantalla: Optional[(x, y)] sin filtrar
          - filtrado_pantalla: Optional[(x, y)] suavizado con One Euro Filter
          - salida_puntero: Optional[(int, int)] coordenada entera final para PunteroVirtual
          - delta_px: Optional[float] diferencia instantánea entre crudo y filtrado
        """
        postura = reconocer_postura(mano)

        if mano is not None and postura == "PUNTERO":
            self._racha_puntero += 1
        else:
            self._racha_puntero = 0

        puntero_confirmado = self._racha_puntero >= self.confirmaciones_entrada

        if not puntero_confirmado or mano is None:
            self.estabilizador.reiniciar()
            return {
                "postura": postura,
                "activo": False,
                "crudo_pantalla": None,
                "filtrado_pantalla": None,
                "salida_puntero": None,
                "delta_px": None,
            }

        crudo = self._proyectar_punto(mano.punta_indice, tam_camara)
        if crudo is None:
            self.estabilizador.reiniciar()
            return {
                "postura": postura,
                "activo": False,
                "crudo_pantalla": None,
                "filtrado_pantalla": None,
                "salida_puntero": None,
                "delta_px": None,
            }

        identidad = getattr(mano, "tipo_mano", None)
        filtrado = self.estabilizador.actualizar(
            crudo,
            timestamp=timestamp,
            activo=True,
            identidad=identidad,
        )

        if filtrado is None:
            return {
                "postura": postura,
                "activo": False,
                "crudo_pantalla": crudo,
                "filtrado_pantalla": None,
                "salida_puntero": None,
                "delta_px": None,
            }

        elegido = filtrado if usar_filtro else crudo
        sw, sh = self.resolucion_pantalla
        salida_entera = (
            int(min(sw - 1, max(0, round(elegido[0])))),
            int(min(sh - 1, max(0, round(elegido[1])))),
        )
        delta_px = math.hypot(crudo[0] - filtrado[0], crudo[1] - filtrado[1])

        return {
            "postura": postura,
            "activo": True,
            "crudo_pantalla": crudo,
            "filtrado_pantalla": filtrado,
            "salida_puntero": salida_entera,
            "delta_px": delta_px,
        }



def intentar_cargar_homografia(
    ruta_json: Path, resolucion_pantalla: Tuple[int, int]
) -> Optional[HomographyCalibrator]:
    """Carga calibracion.json si existe y coincide con la pantalla actual."""
    if not ruta_json.is_file():
        return None
    calib = HomographyCalibrator()
    if not calib.load_from_file(str(ruta_json)):
        return None
    if (calib.target_width, calib.target_height) != tuple(resolucion_pantalla):
        return None
    if not calib.is_calibrated or calib.homography_matrix is None:
        return None
    return calib


def obtener_instruccion_guia(t_grabado: float, duracion_total: float) -> Tuple[str, int]:
    """Devuelve texto guía e indicador de quietud según el segundo de la grabación guiada."""
    tercio = duracion_total / 3.0
    if t_grabado < tercio:
        return "FASE 1/3: Apunta QUIETO a un punto fijo con el indice (Evaluando RNF2 < 5px)", 1
    elif t_grabado < 2.0 * tercio:
        return "FASE 2/3: Mueve el dedo indice por la pantalla (Evaluando fluidez en vivo)", 0
    else:
        return "FASE 3/3: Cierra el puno (REPOSO) y vuelve a apuntar (Ocultar/Mostrar laser)", 0


def resumir_csv_generado(ruta_csv: Path) -> dict:
    """Calcula métricas resumen a partir del CSV grabado en la sesión."""
    crudos_q_x, crudos_q_y = [], []
    filts_q_x, filts_q_y = [], []
    tiempos_ms = []
    total_filas = 0
    visibles = 0

    if not ruta_csv.is_file():
        return {}

    with ruta_csv.open("r", encoding="utf-8") as f:
        reader = csv.DictReader(f)
        for row in reader:
            total_filas += 1
            if row.get("puntero_visible") == "1":
                visibles += 1
            if row.get("latencia_proc_ms"):
                tiempos_ms.append(float(row["latencia_proc_ms"]))
            if row.get("fase_quieta") == "1" and row.get("crudo_x_px") and row.get("filtrado_x_px"):
                crudos_q_x.append(float(row["crudo_x_px"]))
                crudos_q_y.append(float(row["crudo_y_px"]))
                filts_q_x.append(float(row["filtrado_x_px"]))
                filts_q_y.append(float(row["filtrado_y_px"]))

    resumen = {
        "muestras_totales": total_filas,
        "muestras_puntero_visible": visibles,
        "latencia_media_ms": float(np.mean(tiempos_ms)) if tiempos_ms else 0.0,
    }

    if len(crudos_q_x) >= 10:
        med_cx, med_cy = float(np.median(crudos_q_x)), float(np.median(crudos_q_y))
        med_fx, med_fy = float(np.median(filts_q_x)), float(np.median(filts_q_y))
        std_crudo = float(np.hypot(np.std(crudos_q_x), np.std(crudos_q_y)))
        std_filt = float(np.hypot(np.std(filts_q_x), np.std(filts_q_y)))
        p95_filt = float(
            np.percentile(
                [math.hypot(x - med_fx, y - med_fy) for x, y in zip(filts_q_x, filts_q_y)],
                95,
            )
        )
        resumen["std_crudo_quieto_px"] = std_crudo
        resumen["std_filtrado_quieto_px"] = std_filt
        resumen["p95_oscilacion_filtrada_px"] = p95_filt
        if std_crudo > 1e-6:
            resumen["reduccion_jitter_pct"] = (1.0 - std_filt / std_crudo) * 100.0

    return resumen


def ejecutar_integracion_en_vivo(
    cam_index: Optional[int] = None,
    ruta_modelo: Path = DIR_SRC / "captura/hand_landmarker.task",
    ruta_calibracion: Path = DIR_CALIBRACION / "calibracion.json",
    carpeta_salida: Path = DIR_CALIBRACION / "evidencia/T2_2_3",
    nombre_base: str = "evidencia_T2_2_3",
    modo_auto: bool = False,
    duracion_auto_s: float = 15.0,
    sin_overlay: bool = False,
    min_cutoff: float = 1.2,
    beta: float = 0.015,
) -> Tuple[Optional[Path], Optional[Path]]:
    """
    Ejecuta el pipeline completo de T2.2.3 en vivo y retorna (ruta_video, ruta_csv) si se grabó.
    """
    import cv2
    from modulo1_cap import Modulo1Captura
    from extraccion_landmarks import ExtractorLandmarks
    from puntero_virtual import PunteroVirtual, detectar_resolucion_pantalla

    if not ruta_modelo.is_file():
        raise FileNotFoundError(f"No se encontró el modelo MediaPipe en: {ruta_modelo}")

    pantalla = detectar_resolucion_pantalla() if not sin_overlay else (1920, 1080)
    calibrador = intentar_cargar_homografia(ruta_calibracion, pantalla)
    usa_homografia = calibrador is not None

    ancho_cam = calibrador.camera_width if usa_homografia else 1280
    alto_cam = calibrador.camera_height if usa_homografia else 720
    espejo_activo = not usa_homografia

    integrador = IntegradorPunteroEnVivo(
        resolucion_pantalla=pantalla,
        min_cutoff=min_cutoff,
        beta=beta,
        calibrador_homografia=calibrador,
        espejo=espejo_activo,
        confirmaciones_entrada=2,
    )
    seguidor_expositor = SeguimientoExpositorRF4(
        tiempo_memoria_s=10.0
    )

    cam_preferida = 0 if (cam_index is None and sys.platform == "win32") else cam_index
    captura = Modulo1Captura(indice_cam=cam_preferida, ancho=ancho_cam, alto=alto_cam, fps_objetivo=30)
    extractor = None
    puntero = None

    ventana = "AIRE - T2.2.3 Filtro en Vivo + Postura Puntero + Ventana Transparente (Benjamin Abde)"
    ruta_video_final: Optional[Path] = None
    ruta_csv_final: Optional[Path] = None

    try:
        extractor = ExtractorLandmarks(
            ruta_modelo=str(ruta_modelo),
            max_manos=8
        )
        # Seguimiento RF4 del expositor autorizado.
        seguidor_expositor = SeguimientoExpositorRF4()
        if not sin_overlay:
            puntero = PunteroVirtual(radio=16)
            if not puntero.iniciar():
                print("[AVISO] No se pudo abrir PunteroVirtual; continuando con vista comparativa.")
                puntero = None
            else:
                pantalla = puntero.resolucion
                integrador.resolucion_pantalla = pantalla

        if not captura.iniciar():
            if cam_index is None and cam_preferida == 0:
                captura = Modulo1Captura(indice_cam=None, ancho=ancho_cam, alto=alto_cam, fps_objetivo=30)
            if not captura.activo and not captura.iniciar():
                raise RuntimeError("No se pudo abrir la cámara web.")

        cv2.namedWindow(ventana, cv2.WINDOW_NORMAL)
        cv2.resizeWindow(ventana, 1280, 680)

        # Cuenta regresiva si se ejecuta en modo automático guiado
        ultimo_id = -1
        if modo_auto:
            print("\n" + "=" * 70)
            print(" MODO GUIADO T2.2.3: Preparando grabacion automatica en 3 segundos...")
            print("=" * 70)
            t_prep = time.monotonic()
            while time.monotonic() - t_prep < 3.2:
                nuevo, paquete = captura.leer(ultimo_id)
                if not nuevo or paquete is None:
                    time.sleep(0.005)
                    continue
                ultimo_id = paquete.id_cuadro
                manos_p = extractor.procesar(paquete.frame_rgb, timestamp_ms=paquete.timestamp_ms)
                mano_p = manos_p[0] if manos_p else None
                post_p = reconocer_postura(mano_p)

                vista_p = paquete.frame_bgr.copy()
                extractor.dibujar(vista_p, manos_p)
                if espejo_activo:
                    vista_p = cv2.flip(vista_p, 1)
                vista_p = cv2.resize(vista_p, (1280, 680))
                restante = max(1, 3 - int(time.monotonic() - t_prep))
                cv2.rectangle(vista_p, (0, 0), (1280, 70), (18, 22, 30), -1)
                cv2.putText(
                    vista_p,
                    f"PREPARATE ({restante}s): Extiende tu dedo indice (Postura actual: {post_p})",
                    (25, 45),
                    cv2.FONT_HERSHEY_SIMPLEX,
                    0.85,
                    (0, 220, 255),
                    2,
                    cv2.LINE_AA,
                )
                cv2.imshow(ventana, vista_p)
                if cv2.waitKey(1) & 0xFF in (ord("q"), 27):
                    return None, None

        usar_filtro = True
        fase_quieta_manual = 0
        grabando = modo_auto
        inicio_grab = time.monotonic() if modo_auto else 0.0
        frames_grabados: List[np.ndarray] = []
        filas_csv: List[list] = []

        historial_crudo: List[Tuple[int, int]] = []
        historial_filtrado: List[Tuple[int, int]] = []
        ultimo_frame_t = time.monotonic()

        print("\nControles en vivo: [N] Recuperar RF4 (tras bloqueo) | [R] Grabar/Detener | [F] Filtro ON/OFF | [E] Fase quieta | [Q/Esc] Salir")

        while True:
            nuevo, paquete = captura.leer(ultimo_id)
            ahora = time.monotonic()

            if nuevo and paquete is not None:
                ultimo_id = paquete.id_cuadro
                ultimo_frame_t = ahora
                t_proc_ini = time.perf_counter()

                # Detectar todas las manos de la escena.
                manos = extractor.procesar(
                    paquete.frame_rgb,
                    timestamp_ms=paquete.timestamp_ms
                )

                # RF4 identifica exclusivamente al expositor autorizado.
                resultado_rf4 = seguidor_expositor.actualizar(
                    manos,
                    timestamp=ahora
                )

                # El puntero solamente recibe la mano autorizada.
                mano = resultado_rf4.mano_expositor

                res = integrador.procesar_cuadro(
                    mano,
                    tam_camara=(paquete.ancho, paquete.alto),
                    timestamp=ahora,
                    usar_filtro=usar_filtro,
                )

                if puntero is not None:
                    if res["activo"] and res["salida_puntero"] is not None:
                        puntero.mover(res["salida_puntero"][0], res["salida_puntero"][1])
                        puntero.mostrar()
                    else:
                        puntero.ocultar()

                latencia_ms = (time.perf_counter() - t_proc_ini) * 1000.0

                # Construir panel visual dual (1280 x 680): Cámara + Lienzo de Estabilización
                panel = np.zeros((680, 1280, 3), dtype=np.uint8)
                panel[:] = (14, 17, 23)

                img_cam = paquete.frame_bgr.copy()
                extractor.dibujar(img_cam, manos)
                if usa_homografia and calibrador is not None:
                    cv2.polylines(
                        img_cam,
                        [np.asarray(calibrador.camera_points, dtype=np.int32)],
                        True,
                        (0, 210, 255),
                        2,
                    )
                if espejo_activo:
                    img_cam = cv2.flip(img_cam, 1)

                img_cam_res = cv2.resize(img_cam, (620, 465))
                panel[135:600, 20:640] = img_cam_res
                cv2.rectangle(panel, (20, 135), (640, 600), (60, 70, 85), 2)

                # Lienzo derecho: Proyección en pantalla Crudo (Naranja) vs Filtrado (Verde)
                lx0, ly0, lw, lh = 660, 135, 600, 465
                cv2.rectangle(panel, (lx0, ly0), (lx0 + lw, ly0 + lh), (22, 27, 34), -1)
                cv2.rectangle(panel, (lx0, ly0), (lx0 + lw, ly0 + lh), (70, 80, 95), 2)

                # Cuadrícula de referencia en el lienzo
                for gx in range(1, 4):
                    x_grid = lx0 + int(lw * gx / 4)
                    cv2.line(panel, (x_grid, ly0), (x_grid, ly0 + lh), (35, 40, 48), 1)
                for gy in range(1, 4):
                    y_grid = ly0 + int(lh * gy / 4)
                    cv2.line(panel, (lx0, y_grid), (lx0 + lw, y_grid), (35, 40, 48), 1)

                crudo_pt = res["crudo_pantalla"]
                filt_pt = res["filtrado_pantalla"]

                if crudo_pt is not None and filt_pt is not None:
                    cx_l = lx0 + int(round(crudo_pt[0] / max(1, pantalla[0] - 1) * lw))
                    cy_l = ly0 + int(round(crudo_pt[1] / max(1, pantalla[1] - 1) * lh))
                    fx_l = lx0 + int(round(filt_pt[0] / max(1, pantalla[0] - 1) * lw))
                    fy_l = ly0 + int(round(filt_pt[1] / max(1, pantalla[1] - 1) * lh))

                    historial_crudo.append((cx_l, cy_l))
                    historial_filtrado.append((fx_l, fy_l))
                    if len(historial_crudo) > 35:
                        historial_crudo.pop(0)
                    if len(historial_filtrado) > 35:
                        historial_filtrado.pop(0)

                    for i in range(1, len(historial_crudo)):
                        cv2.line(panel, historial_crudo[i - 1], historial_crudo[i], (40, 110, 220), 1, cv2.LINE_AA)
                    for i in range(1, len(historial_filtrado)):
                        cv2.line(panel, historial_filtrado[i - 1], historial_filtrado[i], (60, 220, 100), 2, cv2.LINE_AA)

                    # Círculo de referencia RNF2 y cursores
                    cv2.circle(panel, (cx_l, cy_l), 9, (0, 140, 255), 2, cv2.LINE_AA)
                    cv2.circle(panel, (fx_l, fy_l), 7, (50, 235, 100), -1, cv2.LINE_AA)
                    cv2.circle(panel, (fx_l, fy_l), 14, (255, 255, 255), 1, cv2.LINE_AA)
                else:
                    historial_crudo.clear()
                    historial_filtrado.clear()
                    cv2.putText(
                        panel,
                        "PUNTERO TRANSPARENTE OCULTO (Extiende solo el indice)",
                        (lx0 + 42, ly0 + lh // 2),
                        cv2.FONT_HERSHEY_SIMPLEX,
                        0.56,
                        (140, 150, 165),
                        1,
                        cv2.LINE_AA,
                    )

                # Cabecera superior informativa
                cv2.rectangle(panel, (0, 0), (1280, 120), (20, 25, 34), -1)
                modo_mapeo = "Homografia 4 esquinas" if usa_homografia else "Proporcional Espejo"
                estado_ov = "VISIBLE (Laser Activo)" if res["activo"] else "OCULTO (En Reposo)"
                col_estado = (60, 235, 110) if res["activo"] else (150, 160, 175)

                cv2.putText(
                    panel,
                    f"T2.2.3 Integracion Filtro One Euro + Postura Puntero + Overlay | Mapeo: {modo_mapeo}",
                    (20, 32),
                    cv2.FONT_HERSHEY_SIMPLEX,
                    0.68,
                    (240, 245, 250),
                    2,
                    cv2.LINE_AA,
                )
                cv2.putText(
                    panel,
                    f"Postura: {res['postura']:12s} | Ventana Transparente: {estado_ov} | Filtro 1E: {'ON' if usar_filtro else 'OFF'}",
                    (20, 66),
                    cv2.FONT_HERSHEY_SIMPLEX,
                    0.60,
                    col_estado,
                    2,
                    cv2.LINE_AA,
                )
                delta_txt = f"{res['delta_px']:.2f} px" if res["delta_px"] is not None else "--"
                coord_txt = f"{res['salida_puntero']}" if res["salida_puntero"] is not None else "(--, --)"
                cv2.putText(
                    panel,
                    f"Coord Pantalla: {coord_txt} | Suavizado |Crudo-1E|: {delta_txt} | Proc: {latencia_ms:.1f} ms | Naranja=Crudo  Verde=OneEuro",
                    (20, 98),
                    cv2.FONT_HERSHEY_SIMPLEX,
                    0.53,
                    (180, 205, 255),
                    1,
                    cv2.LINE_AA,
                )

                # Pie inferior: estado de grabación o guía paso a paso
                texto_guia = "Controles: [R] Iniciar/Detener REC (.mp4 + .csv) | [F] Filtro ON/OFF | [E] Marcar Quieto | [Q] Salir"
                es_quieto_actual = fase_quieta_manual

                if grabando:
                    t_trans = ahora - inicio_grab
                    if modo_auto:
                        instruccion, flag_q = obtener_instruccion_guia(t_trans, duracion_auto_s)
                        es_quieto_actual = flag_q
                        rest = max(0.0, duracion_auto_s - t_trans)
                        texto_guia = f"REC [{rest:4.1f}s] -> {instruccion}"
                    else:
                        texto_guia = f"GRABANDO EN VIVO [{t_trans:5.1f}s] | Quieto={'SI' if es_quieto_actual else 'NO'} (Pulsa E para alternar, R para guardar)"

                    cv2.rectangle(panel, (20, 615), (1260, 668), (30, 20, 24), -1)
                    cv2.rectangle(panel, (20, 615), (1260, 668), (60, 220, 100) if modo_auto else (0, 90, 255), 2)
                    cv2.putText(
                        panel,
                        texto_guia,
                        (35, 648),
                        cv2.FONT_HERSHEY_SIMPLEX,
                        0.62,
                        (80, 245, 130) if modo_auto else (100, 210, 255),
                        2,
                        cv2.LINE_AA,
                    )

                    cam_pt = mano.punta_indice if mano is not None else ("", "")
                    filas_csv.append([
                        f"{t_trans:.4f}",
                        paquete.id_cuadro,
                        res["postura"],
                        int(res["activo"]),
                        int(usar_filtro),
                        int(es_quieto_actual),
                        cam_pt[0],
                        cam_pt[1],
                        f"{crudo_pt[0]:.2f}" if crudo_pt else "",
                        f"{crudo_pt[1]:.2f}" if crudo_pt else "",
                        f"{filt_pt[0]:.2f}" if filt_pt else "",
                        f"{filt_pt[1]:.2f}" if filt_pt else "",
                        f"{res['delta_px']:.3f}" if res["delta_px"] is not None else "",
                        f"{latencia_ms:.3f}",
                    ])
                    frames_grabados.append(panel.copy())

                    if modo_auto and t_trans >= duracion_auto_s:
                        dur_real = max(0.2, ahora - inicio_grab)
                        ruta_video_final, ruta_csv_final = _guardar_sesion_t223(
                            carpeta_salida, nombre_base, frames_grabados, filas_csv, dur_real
                        )
                        break
                else:
                    cv2.putText(
                        panel,
                        texto_guia,
                        (25, 645),
                        cv2.FONT_HERSHEY_SIMPLEX,
                        0.55,
                        (170, 180, 195),
                        1,
                        cv2.LINE_AA,
                    )

                cv2.imshow(ventana, panel)

            elif ahora - ultimo_frame_t > 0.25:
                integrador.reiniciar()
                if puntero is not None:
                    puntero.ocultar()
            else:
                time.sleep(0.002)

            tecla = cv2.waitKey(1) & 0xFF
            if tecla in (ord("q"), 27):
                if grabando and frames_grabados:
                    dur_real = max(0.2, time.monotonic() - inicio_grab)
                    ruta_video_final, ruta_csv_final = _guardar_sesion_t223(
                        carpeta_salida, nombre_base, frames_grabados, filas_csv, dur_real
                    )
                break
            elif tecla in (ord("n"), ord("N")):
                if seguidor_expositor.requiere_reinicio_manual:
                    # Liberar el bloqueo y preparar una nueva identificación.
                    seguidor_expositor.reiniciar()

                    # Reiniciar el filtro y la confirmación del puntero.
                    integrador.reiniciar()

                    # Limpiar trayectorias anteriores.
                    historial_crudo.clear()
                    historial_filtrado.clear()

                    # Mantener el puntero oculto hasta una nueva activación.
                    if puntero is not None:
                        puntero.ocultar()

                    print("\n=== RF4 REINICIADO ===")
                    print("Realiza el gesto para identificar al nuevo expositor.")

                else:
                    print("[RF4] Todavía no existe un bloqueo manual.")
            elif tecla == ord("f"):
                usar_filtro = not usar_filtro
            elif tecla == ord("e"):
                fase_quieta_manual = 0 if fase_quieta_manual else 1
            elif tecla in (ord("n"), ord("N")):
                # Reinicio manual del seguimiento del expositor.
                seguidor_expositor.reiniciar()
                integrador.reiniciar()

                historial_crudo.clear()
                historial_filtrado.clear()

                if puntero is not None:
                    puntero.ocultar()

                print("[RF4] Reiniciado. Identifica nuevamente al expositor.")
            elif tecla == ord("r") and not modo_auto:
                if not grabando:
                    grabando = True
                    inicio_grab = time.monotonic()
                    frames_grabados.clear()
                    filas_csv.clear()
                    print("[REC] Grabacion iniciada (.mp4 + .csv)...")
                else:
                    grabando = False
                    dur_real = max(0.2, time.monotonic() - inicio_grab)
                    ruta_video_final, ruta_csv_final = _guardar_sesion_t223(
                        carpeta_salida,
                        f"{nombre_base}_{datetime.now():%Y%m%d_%H%M%S}",
                        frames_grabados,
                        filas_csv,
                        dur_real,
                    )

    finally:
        captura.detener()
        if extractor is not None:
            extractor.cerrar()
        if puntero is not None:
            puntero.cerrar()
        cv2.destroyAllWindows()

    return ruta_video_final, ruta_csv_final


def _guardar_sesion_t223(
    carpeta_salida: Path,
    nombre_base: str,
    frames: List[np.ndarray],
    filas_csv: List[list],
    duracion_s: float,
) -> Tuple[Optional[Path], Optional[Path]]:
    """Escribe a disco el video MP4 sincronizado a FPS reales y el registro CSV."""
    import cv2

    if not frames:
        return None, None

    carpeta_salida.mkdir(parents=True, exist_ok=True)
    ruta_mp4 = carpeta_salida / f"{nombre_base}.mp4"
    ruta_csv = carpeta_salida / f"{nombre_base}.csv"

    h, w = frames[0].shape[:2]
    fps_real = max(10.0, min(60.0, len(frames) / max(0.1, duracion_s)))

    writer = cv2.VideoWriter(str(ruta_mp4), cv2.VideoWriter_fourcc(*"mp4v"), fps_real, (w, h))
    if not writer.isOpened():
        ruta_mp4 = carpeta_salida / f"{nombre_base}.avi"
        writer = cv2.VideoWriter(str(ruta_mp4), cv2.VideoWriter_fourcc(*"XVID"), fps_real, (w, h))

    for f in frames:
        writer.write(f)
    writer.release()

    with ruta_csv.open("w", newline="", encoding="utf-8") as f_csv:
        escritor = csv.writer(f_csv)
        escritor.writerow([
            "tiempo_s",
            "id_cuadro",
            "postura",
            "puntero_visible",
            "filtro_activo",
            "fase_quieta",
            "cam_x_px",
            "cam_y_px",
            "crudo_x_px",
            "crudo_y_px",
            "filtrado_x_px",
            "filtrado_y_px",
            "delta_suavizado_px",
            "latencia_proc_ms",
        ])
        escritor.writerows(filas_csv)

    resumen = resumir_csv_generado(ruta_csv)
    print("\n" + "=" * 70)
    print(" EVIDENCIA T2.2.3 GENERADA CON EXITO")
    print("=" * 70)
    print(f" Video corto (.mp4): {ruta_mp4} ({len(frames)} cuadros @ {fps_real:.1f} FPS)")
    print(f" Registro (.csv):    {ruta_csv} ({resumen.get('muestras_totales', 0)} filas)")
    if "std_filtrado_quieto_px" in resumen:
        print(
            f" Estabilidad en fase quieta: Crudo σ={resumen['std_crudo_quieto_px']:.2f} px -> "
            f"Filtrado 1E σ={resumen['std_filtrado_quieto_px']:.2f} px "
            f"(-{resumen.get('reduccion_jitter_pct', 0.0):.1f}% jitter)"
        )
    print(f" Tiempo medio de procesamiento: {resumen.get('latencia_media_ms', 0.0):.2f} ms")
    print("=" * 70)

    return ruta_mp4, ruta_csv


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cam", type=int, default=None, help="Índice de la cámara web")
    parser.add_argument("--modelo", type=Path, default=DIR_SRC / "captura/hand_landmarker.task")
    parser.add_argument("--calibracion", type=Path, default=DIR_CALIBRACION / "calibracion.json")
    parser.add_argument("--salida", type=Path, default=DIR_CALIBRACION / "evidencia/T2_2_3")
    parser.add_argument("--nombre", type=str, default="evidencia_T2_2_3")
    parser.add_argument("--auto", action="store_true", help="Graba automáticamente 15s guiados y guarda MP4 + CSV")
    parser.add_argument("--duracion", type=float, default=15.0, help="Duración en segundos para modo --auto")
    parser.add_argument("--sin-overlay", action="store_true", help="Ejecutar sin abrir PunteroVirtual")
    parser.add_argument("--min-cutoff", type=float, default=1.2)
    parser.add_argument("--beta", type=float, default=0.015)
    args = parser.parse_args()

    ejecutar_integracion_en_vivo(
        cam_index=args.cam,
        ruta_modelo=args.modelo,
        ruta_calibracion=args.calibracion,
        carpeta_salida=args.salida,
        nombre_base=args.nombre,
        modo_auto=args.auto,
        duracion_auto_s=args.duracion,
        sin_overlay=args.sin_overlay,
        min_cutoff=args.min_cutoff,
        beta=args.beta,
    )


if __name__ == "__main__":
    main()
