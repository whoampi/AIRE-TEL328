"""
Script de Evaluación y Benchmark: Filtro One Euro vs Señal Bruta (RNF2)
Genera métricas de varianza, oscilación máxima en píxeles y un gráfico comparativo
para el informe técnico y bitácora del proyecto AIRE.
"""

import math
import os
import random
import sys

# Asegurar que la raíz del proyecto esté en sys.path
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

import matplotlib.pyplot as plt
import numpy as np

from src.calibracion.one_euro_filter import Point2DOneEuroFilter


def run_benchmark(output_img_path: str = "docs/one_euro_benchmark.png"):
    os.makedirs(os.path.dirname(output_img_path), exist_ok=True)

    fps = 30.0
    dt = 1.0 / fps
    total_time = 6.0  # 6 segundos
    total_samples = int(total_time * fps)

    # 1. Generar trayectoria teórica ideal:
    # 0s - 2.5s: Quieto en (500, 300) [Fase de apuntado fijo]
    # 2.5s - 4.5s: Movimiento suave hacia (1200, 700) [Fase de desplazamiento]
    # 4.5s - 6.0s: Quieto en (1200, 700) [Fase de reposo final]
    timestamps = [i * dt for i in range(total_samples)]
    true_x = []
    true_y = []

    for t in timestamps:
        if t < 2.5:
            true_x.append(500.0)
            true_y.append(300.0)
        elif t < 4.5:
            progress = (t - 2.5) / 2.0
            # Interpolación cúbica suave
            s = progress * progress * (3 - 2 * progress)
            true_x.append(500.0 + s * 700.0)
            true_y.append(300.0 + s * 400.0)
        else:
            true_x.append(1200.0)
            true_y.append(700.0)

    # 2. Inyectar ruido de alta frecuencia (temblor biológico y sensor ~ ±8 px)
    random.seed(123)
    noisy_x = []
    noisy_y = []
    for x, y in zip(true_x, true_y):
        jitter_x = random.gauss(0, 4.5)  # Desviación típica ~4.5 px
        jitter_y = random.gauss(0, 4.5)
        noisy_x.append(x + jitter_x)
        noisy_y.append(y + jitter_y)

    # 3. Aplicar One Euro Filter
    filter_2d = Point2DOneEuroFilter(min_cutoff=1.2, beta=0.015)
    filtered_x = []
    filtered_y = []

    for t, nx, ny in zip(timestamps, noisy_x, noisy_y):
        fx, fy = filter_2d.filter(nx, ny, timestamp=t)
        filtered_x.append(fx)
        filtered_y.append(fy)

    # 4. Métricas en la fase quieta (1.0s a 2.4s)
    idx_quiet = [i for i, t in enumerate(timestamps) if 1.0 <= t <= 2.4]
    raw_quiet_errors = [abs(noisy_x[i] - 500.0) for i in idx_quiet]
    filt_quiet_errors = [abs(filtered_x[i] - 500.0) for i in idx_quiet]

    max_raw_jitter = max(raw_quiet_errors)
    max_filt_jitter = max(filt_quiet_errors)
    std_raw = np.std(raw_quiet_errors)
    std_filt = np.std(filt_quiet_errors)

    print("=" * 60)
    print("RESULTADOS DEL BENCHMARK: FILTRO ONE EURO (RNF2)")
    print("=" * 60)
    print(f"Oscilación máxima sin filtro:  {max_raw_jitter:.2f} px")
    print(f"Oscilación máxima con 1€:       {max_filt_jitter:.2f} px  (Objetivo RNF2: < 5 px)")
    print(f"Desviación estándar sin filtro: {std_raw:.2f} px")
    print(f"Desviación estándar con 1€:      {std_filt:.2f} px")
    print(f"Cumple criterio RNF2 (< ±5px): {'SÍ (EXITOSO)' if max_filt_jitter < 5.0 else 'NO'}")
    print("=" * 60)

    # 5. Generar figura de alta calidad
    fig, (ax1, ax2) = plt.subplots(2, 1, figsize=(10, 8), sharex=True)

    # Gráfico 1: Trayectoria X vs Tiempo
    ax1.plot(timestamps, noisy_x, label="Señal Bruta (Con Temblor / Jitter)", color="#f85149", alpha=0.5, linewidth=1.2)
    ax1.plot(timestamps, filtered_x, label="Señal Filtrada (One Euro Filter)", color="#2ea043", linewidth=2.0)
    ax1.plot(timestamps, true_x, label="Trayectoria Ideal Teórica", color="#58a6ff", linestyle="--", linewidth=1.5)
    ax1.set_ylabel("Coordenada X (Píxeles)", fontsize=11)
    ax1.set_title("Validación RNF2: Estabilización del Puntero Virtual con One Euro Filter", fontsize=13, fontweight="bold")
    ax1.legend(loc="upper left")
    ax1.grid(True, linestyle=":", alpha=0.6)

    # Gráfico 2: Error absoluto respecto a la posición ideal
    error_raw = [abs(nx - tx) for nx, tx in zip(noisy_x, true_x)]
    error_filt = [abs(fx - tx) for fx, tx in zip(filtered_x, true_x)]

    ax2.plot(timestamps, error_raw, label="Error Ruido Bruto", color="#f85149", alpha=0.4, linewidth=1.0)
    ax2.plot(timestamps, error_filt, label="Error Puntero Filtrado", color="#238636", linewidth=1.8)
    ax2.axhline(5.0, color="#d29922", linestyle="--", linewidth=1.5, label="Umbral Máximo RNF2 (±5 px)")
    ax2.set_xlabel("Tiempo (segundos)", fontsize=11)
    ax2.set_ylabel("Desviación Absoluta (px)", fontsize=11)
    ax2.legend(loc="upper right")
    ax2.grid(True, linestyle=":", alpha=0.6)

    plt.tight_layout()
    plt.savefig(output_img_path, dpi=200)
    plt.close()
    print(f"Gráfico guardado en: {output_img_path}")


if __name__ == "__main__":
    run_benchmark()
