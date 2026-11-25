# AIRE: Apuntado e Interacción en Realidad Expandida
### Módulo Base: Captura de Video y Extracción de Landmarks
## T(1.1.1): Alonso

El objetivo principal de estos módulos es abstraer la complejidad del hardware y de MediaPipe, entregando datos limpios, estructurados y asíncronos para facilitar la integración de los siguientes módulos del equipo (detección de posturas, mapeo proyectivo y estabilización del puntero).

---

## Arquitectura del Pipeline

Para garantizar la fluidez del sistema y evitar cuellos de botella (cumpliendo con el requisito de 30 FPS continuos sin bloquear la interfaz), el procesamiento se ha desacoplado utilizando hilos de ejecución independientes:

```mermaid
flowchart TD
    CAM["Cámara Web (/dev/video1)"] -->|"@ 30 FPS"| HILO_CAP["Hilo Dedicado de Captura (modulo1_cap.py)"]
    HILO_CAP -->|"Buffer mínimo"| PAQ["PaqueteFotograma"]
    
    subgraph "Salida de Captura (Módulo 1)"
        PAQ -->|"paquete.frame_rgb"| HILO_INF["Hilo Asíncrono MediaPipe (extraccion_landmarks.py)"]
        PAQ -->|"paquete.frame_bgr"| RENDER["Hilo Principal de Renderizado / GUI"]
    end

    HILO_INF -->|"Inferencia BlazeHand (<25ms)"| DATOS["List[DatosMano]"]
    DATOS --> RENDER
    DATOS --> CONSUMIDORES["Módulos del Proyecto"]
    RENDER -->|"30.0 FPS"| PANTALLA["Ventana en Vivo"]
```

---

## Módulo 1: Captura y Adquisición de Video (`modulo1_cap.py`)

Este módulo aísla las complejidades de hardware. Corre en un hilo en segundo plano (`threading.Thread`), actualizando continuamente el fotograma más fresco para no congelar el hilo principal del programa.

Cada vez que se solicita un fotograma mediante `captura.obtener_fotograma()`, el sistema entrega un objeto `PaqueteFotograma` con la siguiente estructura lista para ser utilizada:

| Atributo | Tipo | Descripción |
| :--- | :--- | :--- |
| **`frame_rgb`** | `np.ndarray` | Matriz en formato RGB estándar (Formato requerido por MediaPipe). |
| **`frame_bgr`** | `np.ndarray` | Matriz en formato BGR nativo (Para visualización con OpenCV). |
| **`timestamp_ms`** | `int` | Marca temporal monótona en milisegundos desde el inicio. |
| **`id_cuadro`** | `int` | Contador secuencial único de cada cuadro. |
| **`ancho`, `alto`**| `int` | Resolución real del sensor (1280x720). |
| **`fps_real`** | `float` | Tasa de cuadros configurada en el hardware. |

---

## Extracción de Landmarks (`extraccion_landmarks.py`)

Utiliza el modelo oficial `hand_landmarker.task` de MediaPipe Tasks. Recibe el `frame_rgb` del Módulo 1 y entrega una estructura de datos estandarizada llamada `DatosMano`. 

Esta estructura está diseñada para que el resto del equipo pueda programar la lógica de interacción sin tener que lidiar con la API nativa de MediaPipe. Retorna una lista `List[DatosMano]` con los siguientes atributos por cada mano detectada:

| Atributo | Tipo | Descripción |
| :--- | :--- | :--- |
| **`mano.tipo_mano`** | `str` | `'Derecha'` o `'Izquierda'`. |
| **`mano.confianza`** | `float` | Nivel de certeza de la detección (0.0 a 1.0). |
| **`mano.landmarks`** | `List[PuntoLandmark]` | Los **21 puntos anatómicos**. Cada uno con `.x`, `.y` (píxeles), `.z`, `.x_norm`, `.y_norm`. |
| **`mano.punta_indice`** | `Tuple[int, int]` | Coordenada `(x, y)` del Landmark 8 (Punta del dedo índice, base para el **Puntero**). |
| **`mano.centro_palma`** | `Tuple[int, int]` | Coordenada `(x, y)` del centroide geométrico de la palma. |
| **`mano.dedos_abiertos`** | `int` | Cantidad de dedos extendidos (`0` a `5`). |
| **`mano.detalle_dedos`** | `Dict[str, bool]` | Diccionario booleano: `{'pulgar': b, 'indice': b, 'medio': b, 'anular': b, 'menique': b}`. |
| **`mano.estado`** | `str` | Descripción textual rápida (ej: `'Puño Cerrado'`, `'Palma Abierta'`). |
| **`mano.es_puno_cerrado`** | `bool` | `True` si ningún dedo está extendido (`0` dedos abiertos). |
| **`mano.es_mano_abierta`** | `bool` | `True` si 4 o 5 dedos están extendidos. |

*(Nota: También soporta indexación tradicional como diccionario: `mano['punta_indice']`, `mano['dedos_abiertos']`).*

---

## ¿Cómo usar estos módulos para el resto del proyecto?

La API expuesta está pensada para implementarse con muy pocas líneas de código. A continuación, un ejemplo de cómo consumir los datos para integrarlos con la lógica de clasificación de posturas o el manejo del puntero:

```python
from modulo1_cap import Modulo1Captura
from extraccion_landmarks import ExtractorLandmarks

# 1. Iniciar captura continua a 30 FPS
captura = Modulo1Captura(fps_objetivo=30)
captura.iniciar()

# 2. Iniciar extractor de landmarks
extractor = ExtractorLandmarks()

while True:
    nuevo, paquete = captura.leer()
    if not nuevo:
        continue

    # 3. Procesar el fotograma RGB
    manos = extractor.procesar(paquete.frame_rgb)

    for mano in manos:
        dedos = mano.detalle_dedos
        
        # Ejemplo de lógica para clasificación de posturas:
        if dedos['indice'] and not dedos['medio'] and not dedos['anular'] and not dedos['menique']:
            postura = "MODO_PUNTERO"
            coord_laser = mano.punta_indice  # (x, y) en píxeles listos para homografía/filtrado
            
        elif mano.es_mano_abierta:
            postura = "MANO_ABIERTA"
            
        elif mano.es_puno_cerrado:
            postura = "REPOSO"
            
        else:
            postura = "TRANSICION"

        print(f"Mano {mano.tipo_mano} | Postura: {postura} | Coordenada Índice: {mano.punta_indice}")
```

---

## Ejecución del Programa Demostrativo

Para validar el funcionamiento de los módulos, se incluye un script interactivo con interfaz de depuración (**`deteccion_mediapipe.py`**).

```bash
python3 deteccion_mediapipe.py
```

### Controles interactivos por teclado:
| Tecla | Acción |
| :---: | :--- |
| **`ESPACIO`** / **`R`** | **Iniciar / Detener Grabación** de video a `.mp4` (Exporta la evidencia) |
| **`S`** | **Tomar Foto** instantánea (`.png`) con landmarks anotados |
| **`F`** | Alternar barra superior de métricas técnicas (HUD de FPS y resolución) |
| **`Q`** / **`ESC`** | **Salir** y liberar la cámara web de forma segura |

*(Para probar únicamente el módulo de captura de hardware de forma aislada, ejecutar: `python3 modulo1_cap.py`)*

demo: https://www.youtube.com/watch?v=pORqP2CYIaE

---

## T3.1.2: Detección y Seguimiento del Expositor (RF4)

**Responsable:** Alonso Toro  
**Objetivo:** Entre todas las personas frente a la cámara (a **4–6 metros** de distancia), identificar al expositor mediante el gesto de inicio definido en **RF4** (palma abierta arriba sostenida) y seguir su posición aunque baje la mano, camine o se cruce con otras personas, entregando únicamente **sus manos** (`res.manos_expositor`) para que el resto del pipeline (posturas, barrido y puntero) descarte a los demás.

### Arquitectura Modular

```mermaid
flowchart TD
    IN["Cámara (modulo1_cap.py) o Video"] --> POSE["DetectorPersonas (deteccion_personas.py)\nMediaPipe Pose multi-persona + zoom/mosaico"]
    POSE -->|"List[DatosPersona]"| CROP["DetectorManosRecorte (deteccion_personas.py)\nRecorte ampliado a 256px por muñeca"]
    POSE -->|"List[DatosPersona]"| TRACK["SeguidorExpositor (seguimiento_expositor.py)\nKalman + Histograma HSV + Gesto RF4"]
    CROP -->|"List[DatosMano]"| TRACK
    TRACK -->|"ResultadoSeguimiento"| OUT["expositor, posicion, manos_expositor"]
    OUT --> GESTOS["Módulo Gestos / Puntero (Fernanda / Paulo)"]
```

### Archivos de esta etapa

| Archivo | Rol |
| :--- | :--- |
| [`seguimiento_expositor.py`](./seguimiento_expositor.py) | Lógica pura de identificación RF4 y seguimiento multi-persona (sin depender de MediaPipe; testeable en frío). |
| [`deteccion_personas.py`](./deteccion_personas.py) | Adaptadores MediaPipe para 4–6 m: `DetectorPersonas` (Pose multi-persona con zoom/mosaico) y `DetectorManosRecorte` (Hands en recorte ampliado de la muñeca a 256 px). |
| [`prueba_expositor.py`](./prueba_expositor.py) | Script demostrativo en vivo (cámara o `--video`), con panel lateral de estado de la mano del expositor y grabación de evidencia (`--grabar`). |
| [`tests/test_seguimiento_expositor.py`](../../tests/test_seguimiento_expositor.py) | 13 pruebas unitarias que validan identificación RF4, tolerancia a cortes, cruces, oclusión, re-identificación por apariencia y filtrado exclusivo de `manos_expositor`. |

### Cómo funciona (pensado para 4–6 metros)

1. **Seguimiento por cuerpo, no solo por mano:** MediaPipe Pose detecta hombros, caderas y muñecas (`DatosPersona`), por lo que la posición del expositor se mantiene aunque baje la mano al hablar.
2. **Escala invariante a la distancia:** Todas las distancias y compuertas de asociación se expresan en unidades de **ancho de hombros** (`escala`), funcionando igual de cerca o a 4–6 metros.
3. **Recorte ampliado de muñecas (`DetectorManosRecorte`):** A 5 metros una mano mide ~20–40 px; recortando la región prolongada del antebrazo y escalándola a `256 px`, MediaPipe Hands clasifica los dedos y entrega un `DatosMano` estándar en coordenadas del frame completo.
4. **Máquina de estados del seguimiento (`EstadoSeguimiento`):**
   - **`BUSCANDO`**: evalúa en paralelo a cada persona detectada; quien mantenga brazo arriba + palma abierta durante `duracion_inicio_s` (`5.0 s` por defecto, configurable con `--segundos`) pasa a ser el expositor. Se toleran cortes breves (`tolerancia_interrupcion_s = 0.8 s`).
   - **`SIGUIENDO`**: sigue al expositor con un **filtro de Kalman** (posición + velocidad) + **histograma HSV del torso** (ropa), y devuelve solo sus manos en `res.manos_expositor`.
   - **`OCLUIDO`** (hasta `3.5 s`): si alguien lo tapa o sale brevemente, predice su posición con Kalman y solo re-engancha si reaparece cerca y con apariencia compatible (`umbral_apariencia = 0.30`).
   - **`REIDENTIFICANDO`** (hasta `15.0 s`): si llevó más tiempo perdido, solo re-engancha con una pista **nueva** (que no existía mientras el expositor estaba visible) cuya ropa coincida de forma sostenida. Pasado ese tiempo vuelve a `BUSCANDO`.

### Modelo de MediaPipe Pose requerido

El modelo no se versiona en Git (~9 MB). Descárgalo en `src/captura/pose_landmarker_full.task`:

```bash
curl -L -o src/captura/pose_landmarker_full.task \
  https://storage.googleapis.com/mediapipe-models/pose_landmarker/pose_landmarker_full/float16/latest/pose_landmarker_full.task
```

### Cómo importarlo desde otros módulos (integración con Gestos / Puntero)

```python
from deteccion_personas import DetectorManosRecorte, DetectorPersonas, ampliar_caja, fusionar_manos
from seguimiento_expositor import EstadoSeguimiento, SeguidorExpositor

det_personas = DetectorPersonas(max_personas=4)
det_manos = DetectorManosRecorte()
seguidor = SeguidorExpositor(duracion_inicio_s=5.0)

# En cada frame BGR:
previo = seguidor.ultimo_resultado
zoom = [ampliar_caja(previo.caja, 1.6)] if previo.caja is not None else []
personas = det_personas.detectar(frame_bgr, regiones_zoom=zoom)

manos = []
for j, lado in seguidor.munecas_de_interes(personas, max_recortes=2):
    m = det_manos.detectar(frame_bgr, personas[j], lado)
    if m is not None:
        manos = fusionar_manos(manos, [m])

res = seguidor.actualizar(personas, manos, timestamp=t, frame_bgr=frame_bgr)

# Consumo seguro para posturas, barrido y puntero (solo manos del expositor):
if res.estado == EstadoSeguimiento.SIGUIENDO and res.manos_expositor:
    mano_expositor = res.manos_expositor[0]  # DatosMano estándar
```

### Ejecución y pruebas

```bash
# Demo en vivo con cámara (teclas: 'r' reiniciar, 'q'/Esc salir)
python3 src/captura/prueba_expositor.py

# Demo sobre archivo de video o grabando evidencia anotada
python3 src/captura/prueba_expositor.py --video sala.mp4 --mosaico --grabar evidencia_rf4.mp4

# Pruebas unitarias (no requieren cámara ni modelos de MediaPipe)
python3 -m unittest tests/test_seguimiento_expositor.py -v
```
