# T2.2.2 · Prueba del puntero: temblor y retardo

Responsable: Juan Pablo Prieto. Fecha: 01/12/2026.

## Montaje

- Cámara Logitech C270 (`--cam 2`), 1280×720 a 30 fps (MJPG).
- Notebook con Ubuntu (GNOME, Wayland), solo CPU, Python 3.12.
- Captura con `src/calibracion/integracion_filtro_vivo.py --auto` (T2.2.3): cámara,
  postura de puntero, filtro One Euro (`min_cutoff=1.2`, `beta=0.015`) y ventana
  transparente.
- Las dos grabaciones se hicieron sin proyector conectado: el puntero se dibujó en la
  pantalla del notebook (2560×1440 lógico, lienzo de 2048×1152). La misma sesión de pruebas
  con proyector (1024×768) se usó para la calibración ArUco y la demo de la Feria.

## Método

1. Se graban 15 s guiados en tres fases: quieto (5 s), movimiento (5 s), puño y volver
   a apuntar (5 s). Cada cuadro queda en el CSV con la punta del índice en la cámara,
   el puntero crudo (homografía) y el filtrado (One Euro), y el tiempo de procesamiento.
2. El resumen que imprime el script calcula σ sobre toda la fase quieta. En las dos
   grabaciones la mano se movió antes de terminar esa fase, así que ese σ (≈200–300 px)
   mide el movimiento y no el temblor.
3. Por eso el temblor se calcula con `src/calibracion/analizar_t2_2_2.py`: toma el tramo
   continuo más largo con postura PUNTERO en que la punta del índice se mantuvo a menos
   de 12 px de su mediana en la imagen de la cámara, y calcula σ = √(σx² + σy²) en ese tramo.

```bash
python src/calibracion/analizar_t2_2_2.py src/calibracion/evidencia/T2_2_2/*.csv
```

## Resultados

| Archivo | Tramo quieto | σ cámara | σ crudo | σ filtrado | Reducción | Proc. media / p95 | FPS | Puntero visible |
|---|---|---|---|---|---|---|---|---|
| `T2_2_2_sala.csv` | 18 muestras (1,1 s) | 2,9 px | 5,9 px | **4,3 px** | 28 % | 34,8 / 41,2 ms | 18,8 | 239/284 |
| `T2_2_2_sala_2.csv` | 35 muestras (2,1 s) | 3,3 px | 6,7 px | **5,3 px** | 21 % | 33,3 / 41,6 ms | 19,5 | 213/293 |

- **Temblor:** con la mano quieta, el puntero filtrado oscila **4,3–5,3 px** (σ) en un
  lienzo de 2048 px de ancho; el filtro One Euro lo reduce un 21–28 % respecto del crudo.
  En el proyector de 1024 px de ancho la misma oscilación de la mano equivale a la mitad
  de píxeles de pantalla.
- **Tiempo de procesamiento por cuadro:** media **33–35 ms**, p95 **≈ 41 ms**, con
  19 cuadros por segundo efectivos en este script (solo modelo de mano).
- **Retardo estimado de punta a punta:** captura (hasta 33 ms a 30 fps) + procesamiento
  (≈ 35 ms) + retardo del filtro One Euro: del orden de **70–100 ms**. No se midió
  con video de alta velocidad.
- El programa final `src/aire.py` usa además el modelo de pose del cuerpo para seguir
  al expositor, y procesa ≈ 10 cuadros por segundo en el mismo equipo, por lo que ahí
  el retardo es mayor.

## Limitaciones

- Tramos quietos cortos (1–2 s): el valor de σ es indicativo, no una medición larga.
- Las mediciones de temblor se hicieron en la pantalla del notebook, no sobre la proyección.

## Archivos

- `T2_2_2_sala.csv`, `T2_2_2_sala_2.csv`: registros cuadro a cuadro.
- Los videos de cada grabación (`T2_2_2_sala.mp4`, `T2_2_2_sala_2.mp4`) están en la
  carpeta compartida del equipo (ver la bitácora), fuera del repositorio.
