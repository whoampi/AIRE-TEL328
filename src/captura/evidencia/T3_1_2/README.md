# Evidencia T3.1.2 — Detección y seguimiento del expositor (RF4)

**Responsable:** Alonso Toro  
**Tarea:** T3.1.2 — Identificar al expositor con el gesto de inicio definido en RF4 y seguir su posición.

## Qué se hizo

1. **Identificación del expositor mediante gesto RF4 (`seguimiento_expositor.py`):**
   - Entre múltiples personas detectadas en la escena, identifica como expositor a quien mantiene el brazo levantado con la **palma abierta hacia arriba** durante `duracion_inicio_s` (`5.0 s` por defecto, configurable con `--segundos`).
   - Tolera cortes breves de detección (`tolerancia_interrupcion_s = 0.8 s`), habituales cuando la cámara está a 4–6 metros.
2. **Seguimiento continuo de la posición del expositor (`SeguidorExpositor`):**
   - Sigue el **cuerpo completo** (`DatosPersona` de MediaPipe Pose) y no solo la mano, por lo que la posición del expositor se mantiene aunque baje la mano al hablar o camine.
   - Usa un **filtro de Kalman** (posición + velocidad) normalizado por el **ancho de hombros** (`escala`) más un **histograma HSV del torso** (ropa) para no confundirlo con otras personas.
   - Maneja 4 estados:
     - `BUSCANDO`: espera a que alguna persona complete el gesto RF4.
     - `SIGUIENDO`: expositor visible; devuelve únicamente sus manos en `res.manos_expositor`.
     - `OCLUIDO` (hasta `3.5 s`): si lo tapan o sale brevemente, predice su posición con Kalman y solo re-engancha si reaparece cerca y con ropa compatible.
     - `REIDENTIFICANDO` (hasta `15.0 s`): si llevó más tiempo perdido, solo re-engancha con una persona nueva cuya apariencia coincida de forma sostenida; pasado ese plazo vuelve a `BUSCANDO`.
3. **Detección robusta a 4–6 metros (`deteccion_personas.py`):**
   - `DetectorPersonas`: MediaPipe Pose multi-persona (`pose_landmarker_full.task`) con soporte de zoom sobre el expositor y modo `--mosaico` para salas grandes.
   - `DetectorManosRecorte`: recorta la zona prolongada del antebrazo/muñeca y la amplía a `256 px` antes de correr MediaPipe Hands, devolviendo objetos `DatosMano` estándar en coordenadas del frame completo.
4. **Demo visual e integración modular (`prueba_expositor.py`):**
   - Funciona con cámara web o `--video`, muestra el estado del seguimiento y un panel lateral con el detalle de la mano del expositor (`res.manos_expositor`), listo para ser consumido por el módulo de gestos (posturas, barrido y puntero).
5. **Pruebas unitarias (`test_seguimiento_expositor.py`):**
   - 13 pruebas unitarias que validan identificación RF4, tolerancia a cortes, caminata con mano abajo, cruce con otra persona, oclusión, re-identificación por apariencia y entrega exclusiva de las manos del expositor.

## Evidencia y código asociado

- [`aire_t3.1.2_seguimiento_expositor.mp4`](./aire_t3.1.2_seguimiento_expositor.mp4) — Video corto de demostración.
- [`seguimiento_expositor.py`](../../seguimiento_expositor.py) — Módulo principal de identificación RF4 y seguimiento (Kalman + HSV).
- [`deteccion_personas.py`](../../deteccion_personas.py) — Adaptadores MediaPipe Pose + recortes ampliados de mano para 4–6 m.
- [`prueba_expositor.py`](../../prueba_expositor.py) — Programa demostrativo en vivo / video con panel lateral y grabación.
- [`tests/test_seguimiento_expositor.py`](../../../../tests/test_seguimiento_expositor.py) — Suite de 13 pruebas unitarias.

## Ejecución y pruebas

```bash
# Descargar modelo de Pose (una sola vez, en src/captura/)
curl -L -o src/captura/pose_landmarker_full.task \
  https://storage.googleapis.com/mediapipe-models/pose_landmarker/pose_landmarker_full/float16/latest/pose_landmarker_full.task

# Demo en vivo (teclas: 'r' reiniciar, 'q'/Esc salir)
python3 src/captura/prueba_expositor.py

# Pruebas unitarias
python3 -m unittest tests/test_seguimiento_expositor.py -v
```
