"""
Script de Evaluación y Benchmark: Filtro One Euro vs EMA vs Señal Bruta (RNF2)
Prueba el estabilizador sobre trayectorias grabadas (o capturadas en vivo),
generando métricas de oscilación máxima, desviación estándar, retardo dinámico
y un gráfico completo para el entregable T2.2.1 y la bitácora del proyecto AIRE.
"""

import csv
import math
import os
import random
import sys
from typing import List, Tuple, Optional

# Asegurar que la raíz del proyecto esté en sys.path
ROOT_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
sys.path.insert(0, ROOT_DIR)

import matplotlib.pyplot as plt
import matplotlib.gridspec as gridspec
import numpy as np

from src.calibracion.one_euro_filter import Point2DOneEuroFilter


def generate_or_load_trajectory(csv_path: Optional[str] = None) -> Tuple[List[float], List[float], List[float], List[float], List[float]]:
    """
    Carga una trayectoria grabada desde CSV o genera y guarda la trayectoria
    de referencia con fases de apuntado fijo (RNF2) y movimiento rápido (RNF1).
    Retorna: (timestamps, true_x, true_y, noisy_x, noisy_y)
    """
    if csv_path and os.path.exists(csv_path):
        timestamps, true_x, true_y, noisy_x, noisy_y = [], [], [], [], []
        with open(csv_path, mode="r", encoding="utf-8") as f:
            reader = csv.DictReader(f)
            for row in reader:
                timestamps.append(float(row["timestamp"]))
                true_x.append(float(row["ref_x"]))
                true_y.append(float(row["ref_y"]))
                noisy_x.append(float(row["raw_x"]))
                noisy_y.append(float(row["raw_y"]))
        if len(timestamps) > 30:
            return timestamps, true_x, true_y, noisy_x, noisy_y

    fps = 30.0
    dt = 1.0 / fps
    total_time = 6.0  # 6 segundos (180 fotogramas)
    total_samples = int(total_time * fps)

    # 1. Trayectoria de referencia:
    # 0.0s - 2.5s: Quieto en (500, 300) [Fase 1: Apuntado fijo inicial]
    # 2.5s - 4.2s: Desplazamiento rápido hacia (1200, 700) [Fase 2: Transición rápida]
    # 4.2s - 6.0s: Quieto en (1200, 700) [Fase 3: Apuntado fijo final]
    timestamps = [round(i * dt, 4) for i in range(total_samples)]
    true_x = []
    true_y = []

    for t in timestamps:
        if t < 2.5:
            true_x.append(500.0)
            true_y.append(300.0)
        elif t < 4.2:
            progress = (t - 2.5) / 1.7
            s = progress * progress * (3 - 2 * progress)
            true_x.append(500.0 + s * 700.0)
            true_y.append(300.0 + s * 400.0)
        else:
            true_x.append(1200.0)
            true_y.append(700.0)

    # 2. Ruido realista de cámara + pulso humano (~ ±11 px pico)
    random.seed(123)
    noisy_x = []
    noisy_y = []
    for x, y in zip(true_x, true_y):
        jitter_x = random.gauss(0, 4.5)
        jitter_y = random.gauss(0, 4.5)
        noisy_x.append(round(x + jitter_x, 3))
        noisy_y.append(round(y + jitter_y, 3))

    if csv_path:
        os.makedirs(os.path.dirname(csv_path), exist_ok=True)
        with open(csv_path, mode="w", newline="", encoding="utf-8") as f:
            writer = csv.writer(f)
            writer.writerow(["timestamp", "ref_x", "ref_y", "raw_x", "raw_y"])
            for t, tx, ty, nx, ny in zip(timestamps, true_x, true_y, noisy_x, noisy_y):
                writer.writerow([t, round(tx, 3), round(ty, 3), nx, ny])

    return timestamps, true_x, true_y, noisy_x, noisy_y


def apply_ema_filter(
    noisy_x: List[float], noisy_y: List[float], alpha: float = 0.18
) -> Tuple[List[float], List[float]]:
    """Aplica un filtro EMA tradicional con factor fijo para comparación."""
    ema_x, ema_y = [], []
    curr_x, curr_y = noisy_x[0], noisy_y[0]
    for nx, ny in zip(noisy_x, noisy_y):
        curr_x = alpha * nx + (1.0 - alpha) * curr_x
        curr_y = alpha * ny + (1.0 - alpha) * curr_y
        ema_x.append(curr_x)
        ema_y.append(curr_y)
    return ema_x, ema_y


def run_benchmark(
    output_img_path: str = "docs/one_euro_benchmark.png",
    csv_trajectory_path: Optional[str] = None,
):
    os.makedirs(os.path.dirname(os.path.abspath(output_img_path)), exist_ok=True)

    timestamps, true_x, true_y, noisy_x, noisy_y = generate_or_load_trajectory(csv_trajectory_path)

    # 1. Aplicar One Euro Filter (parámetros de producción de AIRE)
    filter_2d = Point2DOneEuroFilter(min_cutoff=1.2, beta=0.015)
    filtered_x, filtered_y = [], []
    for t, nx, ny in zip(timestamps, noisy_x, noisy_y):
        fx, fy = filter_2d.filter(nx, ny, timestamp=t)
        filtered_x.append(fx)
        filtered_y.append(fy)

    # 2. Aplicar EMA tradicional (para comparar compromiso jitter vs lag)
    ema_x, ema_y = apply_ema_filter(noisy_x, noisy_y, alpha=0.18)

    # 3. Evaluar métricas en las zonas de apuntado fijo (RNF2: 0.5s-2.4s y 4.6s-5.9s)
    idx_quiet_1 = [i for i, t in enumerate(timestamps) if 0.5 <= t <= 2.4]
    idx_quiet_2 = [i for i, t in enumerate(timestamps) if 4.6 <= t <= 5.9]
    idx_quiet = idx_quiet_1 + idx_quiet_2

    raw_quiet_errors = [abs(noisy_x[i] - true_x[i]) for i in idx_quiet]
    filt_quiet_errors = [abs(filtered_x[i] - true_x[i]) for i in idx_quiet]
    ema_quiet_errors = [abs(ema_x[i] - true_x[i]) for i in idx_quiet]

    max_raw_jitter = max(raw_quiet_errors)
    max_filt_jitter = max(filt_quiet_errors)
    std_raw = float(np.std(raw_quiet_errors))
    std_filt = float(np.std(filt_quiet_errors))

    # Evaluar error de seguimiento durante movimiento rápido (2.7s - 4.0s)
    idx_move = [i for i, t in enumerate(timestamps) if 2.7 <= t <= 4.0]
    lag_one_euro = float(np.mean([abs(filtered_x[i] - true_x[i]) for i in idx_move]))
    lag_ema = float(np.mean([abs(ema_x[i] - true_x[i]) for i in idx_move]))

    print("=" * 65)
    print("RESULTADOS DEL BENCHMARK: FILTRO ONE EURO vs EMA (RNF2 / T2.2.1)")
    print("=" * 65)
    print(f"Oscilacion maxima sin filtro (Apuntado fijo): {max_raw_jitter:.2f} px")
    print(f"Oscilacion maxima con 1E Filter:              {max_filt_jitter:.2f} px  (Meta RNF2: < 5.0 px)")
    print(f"Desviacion estandar sin filtro (sigma):       {std_raw:.2f} px")
    print(f"Desviacion estandar con 1E Filter (sigma):    {std_filt:.2f} px  (-{(1 - std_filt/std_raw)*100:.0f}% ruido)")
    print(f"Desfase medio en movimiento rapido (1E):      {lag_one_euro:.1f} px  (vs EMA fijo: {lag_ema:.1f} px)")
    print(f"Cumple criterio RNF2 (< +-5px en reposo):     {'SI (EXITOSO)' if max_filt_jitter < 5.0 else 'NO'}")
    print("=" * 65)

    # 4. Generar figura compuesta de 3 paneles
    fig = plt.figure(figsize=(12, 8.5))
    gs = gridspec.GridSpec(2, 2, height_ratios=[1.1, 1.0], width_ratios=[1.45, 1.0], hspace=0.32, wspace=0.25)

    # Panel Superior (ocupa ambas columnas): Trayectoria completa X(t)
    ax1 = fig.add_subplot(gs[0, :])
    ax1.axvspan(0.0, 2.5, color="#2ea043", alpha=0.07, label="Zona de Apuntado Fijo (Evaluación RNF2)")
    ax1.axvspan(2.5, 4.2, color="#58a6ff", alpha=0.07, label="Zona de Movimiento Rápido (Evaluación Latencia)")
    ax1.axvspan(4.2, 6.0, color="#2ea043", alpha=0.07)

    ax1.plot(timestamps, noisy_x, label="Señal Bruta (Con Temblor / Jitter)", color="#f85149", alpha=0.45, linewidth=1.1)
    ax1.plot(timestamps, ema_x, label="Filtro EMA Fijo (α=0.18, presenta retraso)", color="#d29922", linestyle="-.", linewidth=1.5, alpha=0.85)
    ax1.plot(timestamps, filtered_x, label="Señal Filtrada (One Euro Filter 1€)", color="#238636", linewidth=2.2)
    ax1.plot(timestamps, true_x, label="Trayectoria de Referencia", color="#1f6feb", linestyle="--", linewidth=1.4)

    ax1.set_ylabel("Coordenada X (Píxeles)", fontsize=10.5)
    ax1.set_xlabel("Tiempo (segundos)", fontsize=10)
    ax1.set_title("Tarea T2.2.1 — Estabilización Adaptativa del Puntero Virtual (One Euro Filter vs EMA)", fontsize=12.5, fontweight="bold")
    ax1.legend(loc="upper left", ncol=2, fontsize=8.8)
    ax1.grid(True, linestyle=":", alpha=0.6)

    # Panel Inferior Izquierdo: Oscilación en fases de Apuntado Fijo (Evaluación RNF2 < ±5 px)
    ax2 = fig.add_subplot(gs[1, 0])
    q_times_plot = [timestamps[i] for i in idx_quiet_1] + [float("nan")] + [timestamps[i] for i in idx_quiet_2]
    q_raw_plot = [abs(noisy_x[i] - true_x[i]) for i in idx_quiet_1] + [float("nan")] + [abs(noisy_x[i] - true_x[i]) for i in idx_quiet_2]
    q_ema_plot = [abs(ema_x[i] - true_x[i]) for i in idx_quiet_1] + [float("nan")] + [abs(ema_x[i] - true_x[i]) for i in idx_quiet_2]
    q_filt_plot = [abs(filtered_x[i] - true_x[i]) for i in idx_quiet_1] + [float("nan")] + [abs(filtered_x[i] - true_x[i]) for i in idx_quiet_2]

    ax2.axvspan(2.4, 4.6, color="#8b949e", alpha=0.10, label="Fase en Movimiento (No aplica RNF2)")
    ax2.plot(q_times_plot, q_raw_plot, "o-", markersize=2.8, label=f"Ruido Bruto (Máx: {max_raw_jitter:.2f} px)", color="#f85149", alpha=0.45, linewidth=1.0)
    ax2.plot(q_times_plot, q_ema_plot, "--", label="Filtro EMA (α=0.18)", color="#d29922", alpha=0.8, linewidth=1.3)
    ax2.plot(q_times_plot, q_filt_plot, "o-", markersize=2.8, label=f"One Euro Filter (Máx: {max_filt_jitter:.2f} px)", color="#238636", linewidth=1.9)
    ax2.axhline(5.0, color="#cf222e", linestyle="--", linewidth=1.6, label="Umbral Máximo RNF2 (5.0 px)")

    ax2.set_ylim(0, max(13.5, max_raw_jitter + 1.5))
    ax2.set_xlabel("Tiempo en Fase de Apuntado Fijo (s)", fontsize=10)
    ax2.set_ylabel("Oscilación Absoluta |Δx| (px)", fontsize=10)
    ax2.set_title("Cumplimiento RNF2 en Apuntado Quieto (< ±5 px)", fontsize=11, fontweight="bold")
    ax2.legend(loc="upper right", fontsize=8.5)
    ax2.grid(True, linestyle=":", alpha=0.6)

    # Panel Inferior Derecho: Dispersión 2D (ΔX, ΔY) del cursor al apuntar fijo
    ax3 = fig.add_subplot(gs[1, 1])
    raw_dx = [noisy_x[i] - true_x[i] for i in idx_quiet]
    raw_dy = [noisy_y[i] - true_y[i] for i in idx_quiet]
    filt_dx = [filtered_x[i] - true_x[i] for i in idx_quiet]
    filt_dy = [filtered_y[i] - true_y[i] for i in idx_quiet]

    ax3.scatter(raw_dx, raw_dy, color="#f85149", alpha=0.35, s=22, label="Cursor Bruto (Sin Filtro)")
    ax3.scatter(filt_dx, filt_dy, color="#238636", alpha=0.85, s=24, label="Cursor One Euro (Estable)")

    circle_rnf2 = plt.Circle((0, 0), 5.0, color="#cf222e", fill=False, linestyle="--", linewidth=1.8, label="Radio RNF2 (±5 px)")
    ax3.add_patch(circle_rnf2)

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

    plt.savefig(output_img_path, dpi=200, bbox_inches="tight")
    plt.close()
    print(f"Gráfico guardado en: {output_img_path}")


if __name__ == "__main__":
    run_benchmark()
