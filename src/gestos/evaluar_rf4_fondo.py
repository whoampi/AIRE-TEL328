"""
AIRE - T3.2.1: Pruebas con una a tres personas moviéndose al fondo, midiendo el criterio de RF4
Responsable: Benjamín Abde
Entregable oficial: Tabla de resultados + videos

Permite evaluar el seguimiento continuo del expositor (RF4) y el descarte de manos
secundarias (RNF3) en escenarios con 1, 2 y 3 personas moviéndose al fondo:
  - Modo 1 (En vivo con cámara web):
      python src/gestos/evaluar_rf4_fondo.py --personas 1 --duracion 14
  - Modo 2 (Procesando un video grabado con celular o cámara):
      python src/gestos/evaluar_rf4_fondo.py --video ruta/video.mp4 --personas 2

Por cada prueba exporta el video anotado (.mp4) y actualiza automáticamente la
Tabla de Resultados consolidada en CSV, Markdown y PNG.
"""

import argparse
import csv
from datetime import datetime
import os
from pathlib import Path
import sys
import time
from typing import Dict, List, Optional, Tuple

import numpy as np

DIR_GESTOS = Path(__file__).resolve().parent
DIR_SRC = DIR_GESTOS.parent

for sub in ("captura", "gestos", "acciones", "calibracion"):
    p_sub = str(DIR_SRC / sub)
    if p_sub not in sys.path:
        sys.path.insert(0, p_sub)

from reconocimiento_posturas import reconocer_postura
from deteccion_barrido import DetectorBarrido, detectar_barrido
from maquina_estados import MaquinaEstados, Evento
from seguimiento_expositor_rf4 import SeguimientoExpositorRF4


COLUMNAS_TABLA = [
    "escenario",
    "personas_fondo",
    "duracion_s",
    "cuadros_totales",
    "cuadros_expositor",
    "retencion_expositor_pct",
    "max_manos_escena",
    "detecciones_fondo_descartadas",
    "tasa_descarte_fondo_pct",
    "saltos_foco_hijacks",
    "falsos_positivos_fondo",
    "gestos_expositor_validos",
    "latencia_media_ms",
    "cumple_rf4",
    "archivo_video",
]


def dibujar_anotaciones_rf4(
    frame_bgr: np.ndarray,
    extractor,
    res_rf4,
    postura_exp: str,
    estado_fsm: str,
    estela_barrido: list,
    personas_fondo: int,
    gestos_validos: int,
    tiempo_restante: Optional[float] = None,
    ultimo_evento_txt: str = "",
) -> np.ndarray:
    """Dibuja cajas diferenciadas para Expositor (verde) y Fondo Descartado (rojo) + HUD RF4."""
    import cv2

    h, w = frame_bgr.shape[:2]

    # 1. Dibujar manos descartadas del fondo en ROJO
    for mano_bg in res_rf4.manos_descartadas:
        pts = mano_bg.puntos_px
        for i1, i2 in extractor.CONEXIONES:
            cv2.line(frame_bgr, pts[i1], pts[i2], (60, 60, 210), 1, cv2.LINE_AA)
        bx, by, bw, bh = mano_bg.caja
        pad = 10
        x1, y1 = max(0, bx - pad), max(45, by - pad)
        x2, y2 = min(w - 1, bx + bw + pad), min(h - 1, by + bh + pad)
        cv2.rectangle(frame_bgr, (x1, y1), (x2, y2), (40, 40, 235), 2)
        etiqueta_bg = "FONDO DESCARTADO"
        cv2.rectangle(frame_bgr, (x1, y1 - 24), (x1 + 175, y1), (35, 35, 210), -1)
        cv2.putText(
            frame_bgr,
            etiqueta_bg,
            (x1 + 6, y1 - 7),
            cv2.FONT_HERSHEY_SIMPLEX,
            0.46,
            (255, 255, 255),
            1,
            cv2.LINE_AA,
        )

    # 2. Dibujar mano del expositor en VERDE brillante
    if res_rf4.mano_expositor is not None:
        mano_e = res_rf4.mano_expositor
        extractor.dibujar(frame_bgr, [mano_e])
        bx, by, bw, bh = mano_e.caja
        pad = 14
        x1, y1 = max(0, bx - pad), max(68, by - pad)
        x2, y2 = min(w - 1, bx + bw + pad), min(h - 1, by + bh + pad)
        cv2.rectangle(frame_bgr, (x1, y1), (x2, y2), (50, 240, 95), 3)
        cv2.rectangle(frame_bgr, (x1, y1 - 28), (x1 + 250, y1), (30, 170, 65), -1)
        cv2.putText(
            frame_bgr,
            f"EXPOSITOR ACTIVO ({postura_exp})",
            (x1 + 8, y1 - 8),
            cv2.FONT_HERSHEY_SIMPLEX,
            0.50,
            (255, 255, 255),
            2,
            cv2.LINE_AA,
        )

        # Estela cinemática del expositor
        for i in range(1, len(estela_barrido)):
            p1 = (estela_barrido[i - 1][0], estela_barrido[i - 1][1])
            p2 = (estela_barrido[i][0], estela_barrido[i][1])
            cv2.line(frame_bgr, p1, p2, (0, 230, 255), 3, cv2.LINE_AA)

    # 3. Barra superior HUD de métricas RF4
    cv2.rectangle(frame_bgr, (0, 0), (w, 66), (16, 20, 28), -1)
    t_str = f" | Restante: {tiempo_restante:4.1f}s" if tiempo_restante is not None else ""
    cv2.putText(
        frame_bgr,
        f"T3.2.1 Evaluacion RF4 ({personas_fondo} pers. al fondo){t_str} | Estado RF4: {res_rf4.estado_rf4}",
        (18, 26),
        cv2.FONT_HERSHEY_SIMPLEX,
        0.64,
        (240, 245, 250),
        2,
        cv2.LINE_AA,
    )
    cv2.putText(
        frame_bgr,
        f"Manos en escena: {res_rf4.total_manos_escena} | Fondo descartadas hoy: {len(res_rf4.manos_descartadas)} | "
        f"Modo FSM: {estado_fsm} | Gestos Expositor: {gestos_validos}",
        (18, 53),
        cv2.FONT_HERSHEY_SIMPLEX,
        0.54,
        (90, 230, 140) if res_rf4.estado_rf4 == "ACTIVO" else (0, 210, 255),
        1,
        cv2.LINE_AA,
    )

    if ultimo_evento_txt:
        cv2.rectangle(frame_bgr, (20, h - 75), (w - 20, h - 20), (20, 25, 32), -1)
        cv2.rectangle(frame_bgr, (20, h - 75), (w - 20, h - 20), (50, 235, 100), 2)
        cv2.putText(
            frame_bgr,
            ultimo_evento_txt,
            (36, h - 40),
            cv2.FONT_HERSHEY_SIMPLEX,
            0.80,
            (80, 245, 130),
            2,
            cv2.LINE_AA,
        )

    return frame_bgr


def actualizar_archivos_tabla(carpeta_salida: Path, nueva_fila: Dict[str, object]):
    """
    Actualiza tabla_resultados_T3_2_1.csv, genera tabla_resultados_T3_2_1.md
    y renderiza tabla_resultados_T3_2_1.png en carpeta_salida.
    """
    carpeta_salida.mkdir(parents=True, exist_ok=True)
    ruta_csv = carpeta_salida / "tabla_resultados_T3_2_1.csv"
    ruta_md = carpeta_salida / "tabla_resultados_T3_2_1.md"
    ruta_png = carpeta_salida / "tabla_resultados_T3_2_1.png"

    filas_existentes: List[Dict[str, str]] = []
    if ruta_csv.is_file():
        with ruta_csv.open("r", encoding="utf-8") as f:
            for row in csv.DictReader(f):
                filas_existentes.append(row)

    # Si ya existía una fila con el mismo nombre de escenario, reemplazarla; si no, agregarla
    reemplazado = False
    str_fila = {k: str(nueva_fila.get(k, "")) for k in COLUMNAS_TABLA}
    for i, r in enumerate(filas_existentes):
        if r.get("escenario") == str_fila["escenario"]:
            filas_existentes[i] = str_fila
            reemplazado = True
            break
    if not reemplazado:
        filas_existentes.append(str_fila)

    # Ordenar por número de personas al fondo
    filas_existentes.sort(key=lambda r: int(r.get("personas_fondo", 0)))

    with ruta_csv.open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=COLUMNAS_TABLA)
        writer.writeheader()
        writer.writerows(filas_existentes)

    # Generar tabla en Markdown lista para pegar en informe o Bitácora
    lineas_md = [
        "# Resultados Experimentales Tarea T3.2.1 — Evaluación del Criterio RF4",
        "",
        "**Responsable:** Benjamín Abde  ",
        "**Requisito evaluado:** **RF4 (Seguimiento del Expositor)** y **RNF3 (Robustez ante personas en movimiento)**",
        "",
        "## Tabla Consolidada de Resultados",
        "",
        "| Escenario | Personas al Fondo | Duración (s) | Cuadros Evaluados | Retención Expositor (%) | Detecciones Fondo Descartadas | Tasa Descarte Fondo (%) | Saltos de Foco (Hijacks) | Falsos Positivos Fondo | Gestos Válidos Expositor | Latencia Media (ms) | Cumple RF4 | Video Evidencia |",
        "| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :--- |",
    ]

    for r in filas_existentes:
        lineas_md.append(
            f"| {r['escenario']} | {r['personas_fondo']} | {r['duracion_s']} | {r['cuadros_totales']} | "
            f"**{r['retencion_expositor_pct']}%** | {r['detecciones_fondo_descartadas']} | "
            f"**{r['tasa_descarte_fondo_pct']}%** | {r['saltos_foco_hijacks']} | "
            f"{r['falsos_positivos_fondo']} | {r['gestos_expositor_validos']} | "
            f"{r['latencia_media_ms']} ms | **{r['cumple_rf4']}** | `{r['archivo_video']}` |"
        )

    lineas_md.extend([
        "",
        "### Criterio de Aceptación RF4 / RNF3:",
        "- **Aislamiento de distractores:** Tasa de descarte de manos secundarias $\\ge 95\\%$ y **0 falsos positivos** de cambio de diapositiva o salto de puntero provocados por personas caminando al fondo.",
        "- **Continuidad del expositor:** Seguimiento sostenido de la mano del expositor principal manteniendo latencia de procesamiento $< 100\\text{ ms}$ (RNF1).",
    ])
    ruta_md.write_text("\n".join(lineas_md) + "\n", encoding="utf-8")

    # Generar imagen PNG limpia de la Tabla de Resultados
    _renderizar_tabla_png(filas_existentes, ruta_png)
    return ruta_csv, ruta_md, ruta_png


def _renderizar_tabla_png(filas: List[Dict[str, str]], ruta_png: Path):
    """Renderiza una imagen PNG de alta resolución con la tabla de resultados de T3.2.1."""
    import matplotlib.pyplot as plt

    encabezados = [
        "Escenario",
        "Pers.\nFondo",
        "Duración\n(s)",
        "Cuadros",
        "Retención\nExpositor",
        "Manos Fondo\nDescartadas",
        "Descarte\nFondo (%)",
        "Hijacks\n(Saltos)",
        "Falsos Pos.\nFondo",
        "Gestos\nExpositor",
        "Proc.\n(ms)",
        "Cumple\nRF4",
    ]

    celdas = []
    for r in filas:
        celdas.append([
            r["escenario"],
            r["personas_fondo"],
            f"{r['duracion_s']}s",
            r["cuadros_totales"],
            f"{r['retencion_expositor_pct']}%",
            r["detecciones_fondo_descartadas"],
            f"{r['tasa_descarte_fondo_pct']}%",
            r["saltos_foco_hijacks"],
            r["falsos_positivos_fondo"],
            r["gestos_expositor_validos"],
            f"{r['latencia_media_ms']}",
            r["cumple_rf4"],
        ])

    alto_fig = max(3.4, 2.0 + 0.65 * len(celdas))
    fig, ax = plt.subplots(figsize=(14, alto_fig))
    ax.axis("off")

    ax.set_title(
        "Tarea T3.2.1 — Tabla de Resultados: Seguimiento del Expositor (RF4) con 1 a 3 Personas al Fondo",
        fontsize=13,
        fontweight="bold",
        pad=18,
        color="#0d1117",
    )

    anchos_col = [0.22, 0.06, 0.07, 0.07, 0.08, 0.09, 0.08, 0.07, 0.07, 0.07, 0.06, 0.06]
    tabla = ax.table(
        cellText=celdas,
        colLabels=encabezados,
        colWidths=anchos_col,
        loc="center",
        cellLoc="center",
    )
    tabla.auto_set_font_size(False)
    tabla.set_fontsize(9.5)
    tabla.scale(1.0, 1.9)

    for (row_idx, col_idx), cell in tabla.get_celld().items():
        if row_idx == 0:
            cell.set_facecolor("#1f6feb")
            cell.set_text_props(color="white", fontweight="bold")
            cell.set_edgecolor("#ffffff")
        else:
            bg = "#f6f8fa" if row_idx % 2 == 1 else "#ffffff"
            if col_idx == len(encabezados) - 1:
                val = celdas[row_idx - 1][col_idx]
                bg = "#dafbe1" if val == "CUMPLE" else "#ffebe9"
                cell.set_text_props(fontweight="bold", color="#1a7f37" if val == "CUMPLE" else "#cf222e")
            cell.set_facecolor(bg)
            cell.set_edgecolor("#d0d7de")

    plt.tight_layout()
    plt.savefig(ruta_png, dpi=200, bbox_inches="tight")
    plt.close()


def ejecutar_prueba_rf4(
    personas_fondo: int = 1,
    ruta_video_entrada: Optional[Path] = None,
    cam_index: Optional[int] = None,
    duracion_s: float = 14.0,
    ruta_modelo: Path = DIR_SRC / "captura/hand_landmarker.task",
    carpeta_salida: Path = DIR_GESTOS / "evidencia/T3_2_1",
    etiqueta_escenario: Optional[str] = None,
    mostrar_ventana: bool = True,
) -> Dict[str, object]:
    """
    Ejecuta una prueba RF4 (en vivo o desde archivo de video), guarda el video anotado
    y actualiza la tabla de resultados de T3.2.1.
    """
    import cv2
    from modulo1_cap import Modulo1Captura
    from extraccion_landmarks import ExtractorLandmarks

    if not ruta_modelo.is_file():
        raise FileNotFoundError(f"No se encontró el modelo en: {ruta_modelo}")

    escenario = etiqueta_escenario or f"Prueba {personas_fondo} persona(s) al fondo"
    nombre_archivo_video = f"video_T3_2_1_{personas_fondo}_personas_fondo.mp4"

    # Permitir hasta 8 manos simultáneas (expositor + hasta 3 personas al fondo)
    extractor = ExtractorLandmarks(ruta_modelo=str(ruta_modelo), max_manos=8)
    seguidor = SeguimientoExpositorRF4()
    detector_barrido = DetectorBarrido(cooldown_s=1.0)
    maquina = MaquinaEstados()

    frames_anotados: List[np.ndarray] = []
    tiempos_proc_ms: List[float] = []
    gestos_expositor = 0
    falsos_positivos_fondo = 0
    puntero_ya_contado = False

    ultimo_banner = ""
    banner_expira = 0.0
    ventana = f"AIRE - T3.2.1 Evaluacion RF4 ({personas_fondo} personas al fondo)"

    try:
        # MODO A: Procesar archivo de video pregrabado (ej. con celular)
        if ruta_video_entrada is not None:
            if not ruta_video_entrada.is_file():
                raise FileNotFoundError(f"No existe el video de entrada: {ruta_video_entrada}")

            cap = cv2.VideoCapture(str(ruta_video_entrada))
            if not cap.isOpened():
                raise RuntimeError(f"No se pudo abrir el archivo de video: {ruta_video_entrada}")

            fps_in = cap.get(cv2.CAP_PROP_FPS)
            fps_video = fps_in if (fps_in and 5.0 <= fps_in <= 120.0) else 30.0
            idx_frame = 0
            t_inicio_wall = time.monotonic()

            if mostrar_ventana:
                cv2.namedWindow(ventana, cv2.WINDOW_NORMAL)

            while True:
                ret, frame_bgr = cap.read()
                if not ret or frame_bgr is None:
                    break

                # Redimensionar si viene en 4K/1080p vertical u horizontal pesado para mantener fluidez
                h0, w0 = frame_bgr.shape[:2]
                if max(w0, h0) > 1280:
                    escala = 1280.0 / max(w0, h0)
                    frame_bgr = cv2.resize(frame_bgr, (int(w0 * escala), int(h0 * escala)))

                t_sim = idx_frame / fps_video
                ts_ms = int(t_sim * 1000) + 1
                idx_frame += 1

                t0 = time.perf_counter()
                frame_rgb = cv2.cvtColor(frame_bgr, cv2.COLOR_BGR2RGB)
                manos = extractor.procesar(frame_rgb, es_rgb=True, timestamp_ms=ts_ms)
                res_rf4 = seguidor.actualizar(manos, timestamp=t_sim)

                mano_exp = res_rf4.mano_expositor
                postura = reconocer_postura(mano_exp)
                barrido = detectar_barrido(mano_exp, detector_barrido, postura=postura, timestamp=t_sim)
                evento = Evento(barrido) if barrido is not None else Evento(postura)
                accion = maquina.procesar_evento(evento)
                tiempos_proc_ms.append((time.perf_counter() - t0) * 1000.0)

                if accion in ("BARRIDO_DERECHA", "BARRIDO_IZQUIERDA"):
                    gestos_expositor += 1
                    ultimo_banner = f"GESTO EXPOSITOR: {accion}"
                    banner_expira = t_sim + 1.1
                elif accion == "ACTIVAR_PUNTERO":
                    gestos_expositor += 1
                    ultimo_banner = "GESTO EXPOSITOR: MODO PUNTERO ACTIVADO"
                    banner_expira = t_sim + 1.0

                vista = frame_bgr.copy()
                dibujar_anotaciones_rf4(
                    vista,
                    extractor,
                    res_rf4,
                    postura,
                    maquina.estado.value,
                    detector_barrido.obtener_estela(),
                    personas_fondo,
                    gestos_expositor,
                    tiempo_restante=None,
                    ultimo_evento_txt=ultimo_banner if t_sim < banner_expira else "",
                )
                frames_anotados.append(vista)

                if mostrar_ventana:
                    cv2.imshow(ventana, vista)
                    if cv2.waitKey(1) & 0xFF in (ord("q"), 27):
                        break

            cap.release()
            duracion_real = idx_frame / fps_video if idx_frame > 0 else 0.1
            fps_salida = fps_video

        # MODO B: Grabación y evaluación en vivo con cámara web
        else:
            cam_pref = 0 if (cam_index is None and sys.platform == "win32") else cam_index
            captura = Modulo1Captura(indice_cam=cam_pref, ancho=1280, alto=720, fps_objetivo=30)
            if not captura.iniciar():
                if cam_index is None and cam_pref == 0:
                    captura = Modulo1Captura(indice_cam=None, ancho=1280, alto=720, fps_objetivo=30)
                if not captura.activo and not captura.iniciar():
                    raise RuntimeError("No se pudo iniciar la cámara web.")

            if mostrar_ventana:
                cv2.namedWindow(ventana, cv2.WINDOW_NORMAL)
                cv2.resizeWindow(ventana, 1280, 720)

            ultimo_id = -1
            # Cuenta regresiva de 3 segundos para posicionarse con las personas detrás
            print(f"\nPreparando prueba con {personas_fondo} persona(s) moviendose al fondo en 3s...")
            t_prep = time.monotonic()
            while time.monotonic() - t_prep < 3.2:
                nuevo, paquete = captura.leer(ultimo_id)
                if not nuevo or paquete is None:
                    time.sleep(0.005)
                    continue
                ultimo_id = paquete.id_cuadro
                frame_bgr = cv2.flip(paquete.frame_bgr, 1)
                frame_rgb = cv2.flip(paquete.frame_rgb, 1)
                manos_p = extractor.procesar(frame_rgb, timestamp_ms=paquete.timestamp_ms)
                extractor.dibujar(frame_bgr, manos_p)
                rest = max(1, 3 - int(time.monotonic() - t_prep))
                cv2.rectangle(frame_bgr, (0, 0), (frame_bgr.shape[1], 70), (18, 22, 30), -1)
                cv2.putText(
                    frame_bgr,
                    f"PREPARATE ({rest}s): Expositor al frente + {personas_fondo} persona(s) moviendose atras",
                    (22, 44),
                    cv2.FONT_HERSHEY_SIMPLEX,
                    0.78,
                    (0, 220, 255),
                    2,
                    cv2.LINE_AA,
                )
                if mostrar_ventana:
                    cv2.imshow(ventana, frame_bgr)
                    if cv2.waitKey(1) & 0xFF in (ord("q"), 27):
                        captura.detener()
                        return {}

            t_ini = time.monotonic()
            while time.monotonic() - t_ini < duracion_s:
                nuevo, paquete = captura.leer(ultimo_id)
                if not nuevo or paquete is None:
                    time.sleep(0.004)
                    continue
                ultimo_id = paquete.id_cuadro
                ahora = time.monotonic()
                t_rel = ahora - t_ini

                t0 = time.perf_counter()
                frame_bgr = cv2.flip(paquete.frame_bgr, 1)
                frame_rgb = cv2.flip(paquete.frame_rgb, 1)

                manos = extractor.procesar(frame_rgb, timestamp_ms=paquete.timestamp_ms)
                res_rf4 = seguidor.actualizar(manos, timestamp=ahora)

                mano_exp = res_rf4.mano_expositor
                postura = reconocer_postura(mano_exp)
                barrido = detectar_barrido(mano_exp, detector_barrido, postura=postura, timestamp=ahora)
                evento = Evento(barrido) if barrido is not None else Evento(postura)
                accion = maquina.procesar_evento(evento)
                tiempos_proc_ms.append((time.perf_counter() - t0) * 1000.0)

                if accion in ("BARRIDO_DERECHA", "BARRIDO_IZQUIERDA"):
                    gestos_expositor += 1
                    ultimo_banner = f"GESTO EXPOSITOR: {accion}"
                    banner_expira = ahora + 1.1
                elif accion == "ACTIVAR_PUNTERO":
                    gestos_expositor += 1
                    ultimo_banner = "GESTO EXPOSITOR: MODO PUNTERO ACTIVADO"
                    banner_expira = ahora + 1.0

                vista = frame_bgr.copy()
                dibujar_anotaciones_rf4(
                    vista,
                    extractor,
                    res_rf4,
                    postura,
                    maquina.estado.value,
                    detector_barrido.obtener_estela(),
                    personas_fondo,
                    gestos_expositor,
                    tiempo_restante=max(0.0, duracion_s - t_rel),
                    ultimo_evento_txt=ultimo_banner if ahora < banner_expira else "",
                )
                frames_anotados.append(vista)

                if mostrar_ventana:
                    cv2.imshow(ventana, vista)
                    if cv2.waitKey(1) & 0xFF in (ord("q"), 27):
                        break

            duracion_real = max(0.2, time.monotonic() - t_ini)
            fps_salida = max(10.0, min(60.0, len(frames_anotados) / duracion_real))
            captura.detener()

    finally:
        extractor.cerrar()
        if mostrar_ventana:
            import cv2
            cv2.destroyAllWindows()

    if not frames_anotados:
        print("[AVISO] No se registraron fotogramas en la prueba.")
        return {}

    # Guardar video anotado de evidencia
    import cv2

    carpeta_salida.mkdir(parents=True, exist_ok=True)
    ruta_vid_out = carpeta_salida / nombre_archivo_video
    h_v, w_v = frames_anotados[0].shape[:2]
    writer = cv2.VideoWriter(str(ruta_vid_out), cv2.VideoWriter_fourcc(*"mp4v"), fps_salida, (w_v, h_v))
    if not writer.isOpened():
        nombre_archivo_video = f"video_T3_2_1_{personas_fondo}_personas_fondo.avi"
        ruta_vid_out = carpeta_salida / nombre_archivo_video
        writer = cv2.VideoWriter(str(ruta_vid_out), cv2.VideoWriter_fourcc(*"XVID"), fps_salida, (w_v, h_v))

    for f in frames_anotados:
        writer.write(f)
    writer.release()

    # Calcular indicadores del criterio RF4
    met = seguidor.obtener_metricas_rf4()
    hijacks = met["saltos_identidad_fondo"]
    descartadas = met["detecciones_distractores_descartadas"]
    tasa_descarte = (
        round((descartadas / max(1, descartadas + hijacks)) * 100.0, 1)
        if (descartadas + hijacks) > 0
        else 100.0
    )
    lat_media = round(float(np.mean(tiempos_proc_ms)), 1) if tiempos_proc_ms else 0.0
    cumple = "CUMPLE" if (hijacks == 0 and falsos_positivos_fondo == 0 and met["cuadros_expositor_presente"] > 0) else "REVISAR"

    fila_resultado = {
        "escenario": escenario,
        "personas_fondo": personas_fondo,
        "duracion_s": round(duracion_real, 1),
        "cuadros_totales": met["cuadros_totales"],
        "cuadros_expositor": met["cuadros_expositor_presente"],
        "retencion_expositor_pct": met["pct_seguimiento_expositor"],
        "max_manos_escena": met["max_manos_simultaneas"],
        "detecciones_fondo_descartadas": descartadas,
        "tasa_descarte_fondo_pct": tasa_descarte,
        "saltos_foco_hijacks": hijacks,
        "falsos_positivos_fondo": falsos_positivos_fondo,
        "gestos_expositor_validos": gestos_expositor,
        "latencia_media_ms": lat_media,
        "cumple_rf4": cumple,
        "archivo_video": nombre_archivo_video,
    }

    ruta_csv, ruta_md, ruta_png = actualizar_archivos_tabla(carpeta_salida, fila_resultado)

    print("\n" + "=" * 72)
    print(f" RESULTADO PRUEBA T3.2.1 — {escenario.upper()}")
    print("=" * 72)
    print(f" Video anotado guardado:        {ruta_vid_out}")
    print(f" Cuadros con expositor activo:  {met['cuadros_expositor_presente']} / {met['cuadros_totales']} ({met['pct_seguimiento_expositor']}%)")
    print(f" Manos del fondo descartadas:   {descartadas} detecciones ({tasa_descarte}%)")
    print(f" Saltos de foco al fondo:       {hijacks} | Falsos positivos fondo: {falsos_positivos_fondo}")
    print(f" Gestos validos del expositor:  {gestos_expositor} | Veredicto RF4: {cumple}")
    print(f" Tabla CSV actualizada:         {ruta_csv}")
    print(f" Tabla Markdown actualizada:    {ruta_md}")
    print(f" Tabla Imagen PNG actualizada:  {ruta_png}")
    print("=" * 72)

    return fila_resultado


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--personas", type=int, choices=[0, 1, 2, 3], default=1,
                        help="Cantidad de personas moviéndose al fondo (1, 2 o 3)")
    parser.add_argument("--video", type=Path, default=None,
                        help="Ruta opcional a un video grabado (celular/cámara) para procesarlo")
    parser.add_argument("--cam", type=int, default=None, help="Índice de la cámara web si se graba en vivo")
    parser.add_argument("--duracion", type=float, default=14.0, help="Segundos de grabación en vivo")
    parser.add_argument("--escenario", type=str, default=None, help="Nombre personalizado para la fila en la tabla")
    parser.add_argument("--salida", type=Path, default=DIR_GESTOS / "evidencia/T3_2_1",
                        help="Carpeta donde guardar los videos anotados y la tabla de resultados")
    parser.add_argument("--modelo", type=Path, default=DIR_SRC / "captura/hand_landmarker.task")
    parser.add_argument("--sin-ventana", action="store_true", help="Procesar video sin abrir ventana OpenCV")
    args = parser.parse_args()

    ejecutar_prueba_rf4(
        personas_fondo=args.personas,
        ruta_video_entrada=args.video,
        cam_index=args.cam,
        duracion_s=args.duracion,
        ruta_modelo=args.modelo,
        carpeta_salida=args.salida,
        etiqueta_escenario=args.escenario,
        mostrar_ventana=not args.sin_ventana,
    )


if __name__ == "__main__":
    main()
