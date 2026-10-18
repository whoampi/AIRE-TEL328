## T1.2.1: Reglas geométricas para las posturas
**Responsable:** Fernanda Manríquez

### 1. Descripción

Este módulo implementa la clasificación de posturas de la mano mediante reglas geométricas, utilizando la información obtenida por MediaPipe Hands a través del módulo de captura y extracción de landmarks desarrollado en la tarea T1.1.1.

El objetivo es reconocer las posturas de puntero, mano abierta y reposo, además de identificar configuraciones intermedias que no correspondan a ninguna de estas.

### 2. Archivos implementados

| Archivo | Descripción |
|---|---|
| `reconocimiento_posturas.py` | Contiene la función `reconocer_postura(mano)`, encargada de clasificar la postura detectada. |
| `prueba_posturas.py` | Script de prueba que permite visualizar el reconocimiento de posturas en tiempo real mediante la cámara web. |

### 3. Funcionamiento

El módulo recibe un objeto `DatosMano` generado por `extraccion_landmarks.py`, que contiene los 21 puntos característicos de la mano y la información sobre qué dedos están extendidos.

La función `reconocer_postura(mano)` evalúa las siguientes condiciones:

| Postura | Condición | Resultado |
|---|---|---|
| Puntero | Índice extendido, con medio, anular y meñique contraídos. El pulgar puede estar extendido o contraído. | `PUNTERO` |
| Mano abierta | Cuatro o cinco dedos extendidos. | `MANO_ABIERTA` |
| Reposo | Puño cerrado o ausencia de mano detectada. | `REPOSO` |
| Transición | Cualquier otra combinación de dedos. | `TRANSICION` |

Las reglas reutilizan la detección geométrica de dedos extendidos implementada en el módulo de extracción de landmarks, evitando duplicar el procesamiento de MediaPipe.

### 4. Integración

El flujo de procesamiento utilizado es:

1. `modulo1_cap.py`: captura los fotogramas de la cámara.
2. `extraccion_landmarks.py`: detecta los 21 landmarks e identifica los dedos extendidos.
3. `reconocimiento_posturas.py`: clasifica la postura de la mano.
4. `prueba_posturas.py`: visualiza la postura reconocida sobre la imagen de la cámara.

No se realizaron modificaciones en los archivos originales del módulo de captura.

### 5. Ejecución

Para ejecutar las pruebas se requiere Python 3.11, OpenCV, MediaPipe, NumPy y el modelo `hand_landmarker.task` en `src/captura`.

Instalar las dependencias:

```bash
python -m pip install mediapipe opencv-python numpy
```

Desde la raíz del repositorio, ejecutar:

```bash
python src/gestos/prueba_posturas.py
```

Se abrirá una ventana que muestra los landmarks detectados y la clasificación correspondiente.

Para finalizar, presionar `Q` o `Esc`.

### 6. Pruebas y resultados

Se realizaron pruebas iniciales en tiempo real utilizando una cámara web, con los siguientes resultados:

| Prueba realizada | Resultado observado |
|---|---|
| Dedo índice extendido | `PUNTERO` reconocido correctamente. |
| Cinco dedos extendidos | `MANO_ABIERTA` reconocido correctamente. |
| Puño cerrado | `REPOSO` reconocido correctamente. |
| Índice y medio extendidos | `TRANSICION` reconocido correctamente. |

Las cuatro posturas fueron identificadas correctamente en las pruebas mostradas, verificando el funcionamiento inicial del clasificador.

Las pruebas se realizaron mediante observación visual y capturas de pantalla. No se ha realizado todavía una evaluación estadística de precisión con múltiples usuarios o condiciones de iluminación.

### 7. Estado de la tarea

**T1.2.1 — Implementada y probada inicialmente.**

Se dispone de un clasificador funcional de posturas integrado con los módulos de captura y extracción de landmarks existentes, junto con un script independiente para realizar pruebas en tiempo real.
