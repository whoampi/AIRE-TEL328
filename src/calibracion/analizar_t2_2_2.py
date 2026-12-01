"""
AIRE - T2.2.2: análisis de temblor y retardo del puntero a partir de los CSV
generados por integracion_filtro_vivo.py (--auto).

El resumen que imprime integracion_filtro_vivo.py calcula el temblor sobre toda la
"fase quieta" guiada; si la mano se movió durante esa fase, el σ mide el movimiento
y no el temblor. Este script busca, en cada CSV, el tramo continuo más largo con
postura PUNTERO en el que la punta del índice se mantuvo quieta en la imagen de la
cámara (todas las muestras a menos de TOL px de su mediana) y calcula ahí:

  - σ de la punta en la cámara (px)
  - σ del puntero crudo y filtrado (One Euro) en la pantalla (px)
  - tiempo de procesamiento por cuadro (media y p95, ms) y FPS efectivos

Uso:
  python src/calibracion/analizar_t2_2_2.py src/calibracion/evidencia/T2_2_2/*.csv
"""

import argparse
import csv
from pathlib import Path

import numpy as np


def tramo_quieto(filas, tol=12.0):
    """Tramo continuo más largo de PUNTERO con la punta dentro de `tol` px de su mediana."""
    mejor, actual = [], []
    for fila in filas:
        if fila["postura"] != "PUNTERO" or not fila["crudo_x_px"]:
            actual = []
            continue
        actual.append(fila)
        while actual:
            pts = np.array([[float(f["cam_x_px"]), float(f["cam_y_px"])] for f in actual])
            if np.max(np.hypot(*(pts - np.median(pts, axis=0)).T)) <= tol:
                break
            actual = actual[1:]
        if len(actual) > len(mejor):
            mejor = list(actual)
    return mejor


def sigma(filas, kx, ky):
    pts = np.array([[float(f[kx]), float(f[ky])] for f in filas])
    return float(np.hypot(*pts.std(axis=0)))


def analizar(ruta, tol):
    filas = list(csv.DictReader(open(ruta, encoding="utf-8")))
    quieto = tramo_quieto(filas, tol)
    lat = [float(f["latencia_proc_ms"]) for f in filas if f["latencia_proc_ms"]]
    duracion = float(filas[-1]["tiempo_s"]) - float(filas[0]["tiempo_s"])
    r = {
        "archivo": Path(ruta).name,
        "muestras_quietas": len(quieto),
        "seg_quietos": (float(quieto[-1]["tiempo_s"]) - float(quieto[0]["tiempo_s"])) if quieto else 0.0,
        "lat_media_ms": float(np.mean(lat)),
        "lat_p95_ms": float(np.percentile(lat, 95)),
        "fps": (len(filas) - 1) / duracion if duracion > 0 else 0.0,
        "visibles": sum(f["puntero_visible"] == "1" for f in filas),
        "filas": len(filas),
    }
    if len(quieto) >= 10:
        r["sigma_cam"] = sigma(quieto, "cam_x_px", "cam_y_px")
        r["sigma_crudo"] = sigma(quieto, "crudo_x_px", "crudo_y_px")
        r["sigma_filtrado"] = sigma(quieto, "filtrado_x_px", "filtrado_y_px")
    return r


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("csv", nargs="+")
    parser.add_argument("--tol", type=float, default=12.0, help="Tolerancia de quietud en px de cámara")
    args = parser.parse_args()
    print("| Archivo | Tramo quieto | σ cámara | σ crudo | σ filtrado | Reducción | Proc. media / p95 | FPS | Puntero visible |")
    print("|---|---|---|---|---|---|---|---|---|")
    for ruta in args.csv:
        r = analizar(ruta, args.tol)
        if "sigma_cam" in r:
            red = (1 - r["sigma_filtrado"] / r["sigma_crudo"]) * 100 if r["sigma_crudo"] > 0 else 0.0
            sig = (f"{r['sigma_cam']:.1f} px | {r['sigma_crudo']:.1f} px | "
                   f"**{r['sigma_filtrado']:.1f} px** | {red:.0f} %")
        else:
            sig = "— | — | — | —"
        print(f"| `{r['archivo']}` | {r['muestras_quietas']} muestras ({r['seg_quietos']:.1f} s) | {sig} | "
              f"{r['lat_media_ms']:.1f} / {r['lat_p95_ms']:.1f} ms | {r['fps']:.1f} | "
              f"{r['visibles']}/{r['filas']} |")


if __name__ == "__main__":
    main()
