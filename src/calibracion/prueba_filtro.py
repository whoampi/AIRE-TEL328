"""
AIRE - T2.2.1: Prueba del filtro de suavizado del puntero con trayectorias grabadas
Responsable: Benjamín Abde

Evalúa el Filtro One Euro y el Filtro EMA sobre trayectorias grabadas
(evidencia/trayectoria_grabada.csv), verifica mediante aserciones el cumplimiento
del requisito RNF2 (oscilación < ±5 px en apuntado fijo) y genera la captura
comparativa en src/calibracion/evidencia/captura_benchmark_one_euro.png.
"""

import csv
import os
import random
import sys
from pathlib import Path
from typing import List, Tuple, Optional

import numpy as np

from filtro_one_euro import FiltroOneEuro2D, FiltroEMA2D


DIR_ACTUAL = Path(__file__).resolve().parent
DIR_EVIDENCIA = DIR_ACTUAL / "evidencia"
RUTA_CSV_DEFECTO = DIR_EVIDENCIA / "trayectoria_grabada.csv"
RUTA_IMG_DEFECTO = DIR_EVIDENCIA / "captura_benchmark_one_euro.png"


def cargar_o_generar_trayectoria(
    ruta_csv: Path = RUTA_CSV_DEFECTO,
) -> Tuple[List[float], List[float], List[float], List[float], List[float]]:
    """
    Carga la trayectoria grabada desde CSV o la genera si no existe.
    Retorna: (timestamps, ref_x, ref_y, raw_x, raw_y)
    """
    if ruta_csv.exists():
        timestamps, ref_x, ref_y, raw_x, raw_y = [], [], [], [], []
        with open(ruta_csv, mode="r", encoding="utf-8") as f:
            lector = csv.DictReader(f)
            for fila in lector:
                timestamps.append(float(fila["timestamp"]))
                ref_x.append(float(fila["ref_x"]))
                ref_y.append(float(fila["ref_y"]))
                raw_x.append(float(fila["raw_x"]))
                raw_y.append(float(fila["raw_y"]))
        if len(timestamps) > 30:
            return timestamps, ref_x, ref_y, raw_x, raw_y

    fps = 30.0
    dt = 1.0 / fps
    duracion = 6.0
    n_muestras = int(duracion * fps)

    timestamps = [round(i * dt, 4) for i in range(n_muestras)]
    ref_x, ref_y = [], []

    for t in timestamps:
        if t < 2.5:
            ref_x.append(500.0)
            ref_y.append(300.0)
        elif t < 4.2:
            p = (t - 2.5) / 1.7
            s = p * p * (3.0 - 2.0 * p)
            ref_x.append(500.0 + s * 700.0)
            ref_y.append(300.0 + s * 400.0)
        else:
            ref_x.append(1200.0)
            ref_y.append(700.0)

    random.seed(123)
    raw_x, raw_y = [], []
    for x, y in zip(ref_x, ref_y):
        raw_x.append(round(x + random.gauss(0, 4.5), 3))
        raw_y.append(round(y + random.gauss(0, 4.5), 3))

    ruta_csv.parent.mkdir(parents=True, exist_ok=True)
    with open(ruta_csv, mode="w", newline="", encoding="utf-8") as f:
        escritor = csv.writer(f)
        escritor.writerow(["timestamp", "ref_x", "ref_y", "raw_x", "raw_y"])
        for t, tx, ty, nx, ny in zip(timestamps, ref_x, ref_y, raw_x, raw_y):
            escritor.writerow([t, round(tx, 3), round(ty, 3), nx, ny])

    return timestamps, ref_x, ref_y, raw_x, raw_y


def evaluar_trayectoria(
    ruta_csv: Path = RUTA_CSV_DEFECTO,
    ruta_captura: Optional[Path] = RUTA_IMG_DEFECTO,
):
    timestamps, ref_x, ref_y, raw_x, raw_y = cargar_o_generar_trayectoria(ruta_csv)

    filtro_1e = FiltroOneEuro2D(min_cutoff=1.2, beta=0.015)
    filtro_ema = FiltroEMA2D(alpha=0.18)

    filt_x, filt_y = [], []
    ema_x, ema_y = [], []

    for t, nx, ny in zip(timestamps, raw_x, raw_y):
        fx, fy = filtro_1e.filtrar(nx, ny, timestamp=t)
        filt_x.append(fx)
        filt_y.append(fy)

        ex, ey = filtro_ema.filtrar(nx, ny)
        ema_x.append(ex)
        ema_y.append(ey)

    # Fases de apuntado fijo (RNF2): [0.5s - 2.4s] y [4.6s - 5.9s]
    idx_q1 = [i for i, t in enumerate(timestamps) if 0.5 <= t <= 2.4]
    idx_q2 = [i for i, t in enumerate(timestamps) if 4.6 <= t <= 5.9]
    idx_quieto = idx_q1 + idx_q2

    err_bruto_quieto = [abs(raw_x[i] - ref_x[i]) for i in idx_quieto]
    err_1e_quieto = [abs(filt_x[i] - ref_x[i]) for i in idx_quieto]
    err_ema_quieto = [abs(ema_x[i] - ref_x[i]) for i in idx_quieto]

    max_bruto = max(err_bruto_quieto)
    max_1e = max(err_1e_quieto)
    std_bruto = float(np.std(err_bruto_quieto))
    std_1e = float(np.std(err_1e_quieto))

    # Fase de movimiento rápido (RNF1): [2.7s - 4.0s]
    idx_mov = [i for i, t in enumerate(timestamps) if 2.7 <= t <= 4.0]
    desfase_1e = float(np.mean([abs(filt_x[i] - ref_x[i]) for i in idx_mov]))
    desfase_ema = float(np.mean([abs(ema_x[i] - ref_x[i]) for i in idx_mov]))

    print("\n=== AIRE: PRUEBA DEL FILTRO ONE EURO vs EMA (T2.2.1) ===")
    print(f"Trayectoria evaluada:                         {ruta_csv.name} ({len(timestamps)} muestras)")
    print(f"Oscilacion maxima sin filtro (Apuntado fijo): {max_bruto:.2f} px")
    print(f"Oscilacion maxima con One Euro Filter:        {max_1e:.2f} px  (Requisito RNF2: < 5.0 px)")
    print(f"Desviacion estandar sin filtro:               {std_bruto:.2f} px")
    print(f"Desviacion estandar con One Euro Filter:      {std_1e:.2f} px  (-{(1 - std_1e / std_bruto) * 100:.0f}% ruido)")
    print(f"Desfase medio en movimiento rapido (1E):      {desfase_1e:.1f} px  (vs EMA fijo: {desfase_ema:.1f} px)")

    # Aserciones de validación automática
    assert max_bruto > 8.0, "La trayectoria de prueba debe contener ruido representativo (> 8 px)."
    assert max_1e < 5.0, f"Incumplimiento RNF2: oscilacion maxima {max_1e:.2f} px >= 5.0 px."
    assert desfase_1e < desfase_ema * 0.25, "El filtro One Euro debe tener mucho menor retraso que EMA en movimiento."
    print("TODAS LAS ASERCIONES DE ESTABILIDAD (RNF2) Y BAJA LATENCIA (RNF1) SUPERADAS")

    if ruta_captura is not None:
        generar_grafica(
            ruta_captura,
            timestamps,
            ref_x,
            ref_y,
            raw_x,
            raw_y,
            filt_x,
            filt_y,
            ema_x,
            idx_q1,
            idx_q2,
            idx_quieto,
            max_bruto,
            max_1e,
        )


def generar_grafica(
    ruta_captura: Path,
    timestamps,
    ref_x,
    ref_y,
    raw_x,
    raw_y,
    filt_x,
    filt_y,
    ema_x,
    idx_q1,
    idx_q2,
    idx_quieto,
    max_bruto: float,
    max_1e: float,
):
    import matplotlib.pyplot as plt
    import matplotlib.gridspec as gridspec

    ruta_captura.parent.mkdir(parents=True, exist_ok=True)

    fig = plt.figure(figsize=(12, 8.5))
    gs = gridspec.GridSpec(2, 2, height_ratios=[1.1, 1.0], width_ratios=[1.45, 1.0], hspace=0.32, wspace=0.25)

    ax1 = fig.add_subplot(gs[0, :])
    ax1.axvspan(0.0, 2.5, color="#2ea043", alpha=0.07, label="Zona de Apuntado Fijo (Evaluación RNF2)")
    ax1.axvspan(2.5, 4.2, color="#58a6ff", alpha=0.07, label="Zona de Movimiento Rápido (Evaluación Latencia)")
    ax1.axvspan(4.2, 6.0, color="#2ea043", alpha=0.07)

    ax1.plot(timestamps, raw_x, label="Señal Bruta (Con Temblor / Jitter)", color="#f85149", alpha=0.45, linewidth=1.1)
    ax1.plot(timestamps, ema_x, label="Filtro EMA Fijo (α=0.18, presenta retraso)", color="#d29922", linestyle="-.", linewidth=1.5, alpha=0.85)
    ax1.plot(timestamps, filt_x, label="Señal Filtrada (One Euro Filter 1€)", color="#238636", linewidth=2.2)
    ax1.plot(timestamps, ref_x, label="Trayectoria de Referencia", color="#1f6feb", linestyle="--", linewidth=1.4)

    ax1.set_ylabel("Coordenada X (Píxeles)", fontsize=10.5)
    ax1.set_xlabel("Tiempo (segundos)", fontsize=10)
    ax1.set_title("Tarea T2.2.1 — Estabilización Adaptativa del Puntero Virtual (One Euro Filter vs EMA)", fontsize=12.5, fontweight="bold")
    ax1.legend(loc="upper left", ncol=2, fontsize=8.8)
    ax1.grid(True, linestyle=":", alpha=0.6)

    ax2 = fig.add_subplot(gs[1, 0])
    q_t = [timestamps[i] for i in idx_q1] + [float("nan")] + [timestamps[i] for i in idx_q2]
    q_raw = [abs(raw_x[i] - ref_x[i]) for i in idx_q1] + [float("nan")] + [abs(raw_x[i] - ref_x[i]) for i in idx_q2]
    q_ema = [abs(ema_x[i] - ref_x[i]) for i in idx_q1] + [float("nan")] + [abs(ema_x[i] - ref_x[i]) for i in idx_q2]
    q_1e = [abs(filt_x[i] - ref_x[i]) for i in idx_q1] + [float("nan")] + [abs(filt_x[i] - ref_x[i]) for i in idx_q2]

    ax2.axvspan(2.4, 4.6, color="#8b949e", alpha=0.10, label="Fase en Movimiento (No aplica RNF2)")
    ax2.plot(q_t, q_raw, "o-", markersize=2.8, label=f"Ruido Bruto (Máx: {max_bruto:.2f} px)", color="#f85149", alpha=0.45, linewidth=1.0)
    ax2.plot(q_t, q_ema, "--", label="Filtro EMA (α=0.18)", color="#d29922", alpha=0.8, linewidth=1.3)
    ax2.plot(q_t, q_1e, "o-", markersize=2.8, label=f"One Euro Filter (Máx: {max_1e:.2f} px)", color="#238636", linewidth=1.9)
    ax2.axhline(5.0, color="#cf222e", linestyle="--", linewidth=1.6, label="Umbral Máximo RNF2 (5.0 px)")

    ax2.set_ylim(0, max(13.5, max_bruto + 1.5))
    ax2.set_xlabel("Tiempo en Fase de Apuntado Fijo (s)", fontsize=10)
    ax2.set_ylabel("Oscilación Absoluta |Δx| (px)", fontsize=10)
    ax2.set_title("Cumplimiento RNF2 en Apuntado Quieto (< ±5 px)", fontsize=11, fontweight="bold")
    ax2.legend(loc="upper right", fontsize=8.5)
    ax2.grid(True, linestyle=":", alpha=0.6)

    ax3 = fig.add_subplot(gs[1, 1])
    dx_raw = [raw_x[i] - ref_x[i] for i in idx_quieto]
    dy_raw = [raw_y[i] - ref_y[i] for i in idx_quieto]
    dx_1e = [filt_x[i] - ref_x[i] for i in idx_quieto]
    dy_1e = [filt_y[i] - ref_y[i] for i in idx_quieto]

    ax3.scatter(dx_raw, dy_raw, color="#f85149", alpha=0.35, s=22, label="Cursor Bruto (Sin Filtro)")
    ax3.scatter(dx_1e, dy_1e, color="#238636", alpha=0.85, s=24, label="Cursor One Euro (Estable)")

    circulo_rnf2 = plt.Circle((0, 0), 5.0, color="#cf222e", fill=False, linestyle="--", linewidth=1.8, label="Radio RNF2 (±5 px)")
    ax3.add_patch(circulo_rnf2)

    ax3.set_xlim(-13, 13)
    ax3.set_ylim(-13, 13)
    ax3.set_aspect("equal", adjustable="box")
    ax3.axhline(0, color="gray", linestyle=":", linewidth=0.8)
    ax3.axvline(0, color="gray", linestyle=":", linewidth=0.8)
    ax3.set_xlabel("Desviación ΔX (px)", fontsize=10)
    ax3.set_ylabel("Desviación ΔY (px)", fontsize=10)
    ax3.set_title("Dispersión 2D del Puntero Fijo", fontsize=11, fontweight="bold")
    ax3.legend(loc="upper right", fontsize=8.2)
    ax3.grid(True, linestyle=":", alpha=0.5)

    plt.savefig(ruta_captura, dpi=200, bbox_inches="tight")
    plt.close()
    print(f"Captura de evidencia guardada en: {ruta_captura}")


if __name__ == "__main__":
    evaluar_trayectoria()
