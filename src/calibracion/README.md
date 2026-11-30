## T2.1.3: Índice a pantalla con homografía

`puntero_calibrado.py` conecta el JSON de calibración, `HomographyCalibrator`,
`EstabilizadorPuntero` y el overlay `PunteroVirtual`, sin modificar esas dependencias.
Consulta [preparación, pruebas y guion del video](ENTREGA_T2_1_3.md).
La evidencia real de esta tarea queda pendiente de grabación y enlace privado.

## T2.1.1: Estabilización del puntero en vivo

**Responsable:** Paulo Vargas

### 1. Descripción

Esta tarea implementa la integración de la estabilización del puntero con la captura de cámara, el reconocimiento de la postura de puntero y la ventana transparente del proyecto.

El objetivo es reducir las variaciones de las coordenadas del dedo índice mediante el filtro One Euro desarrollado en T2.2.1 por Benjamín Abde, permitiendo comparar la posición original y la posición filtrada en tiempo real. Se reutilizan los módulos de captura y puntero de Alonso y el clasificador de posturas de Fernanda.

### 2. Archivos implementados

| Archivo | Descripción |
|---|---|
| `estabilizacion_puntero.py` | Contiene la clase `EstabilizadorPuntero`, que administra el filtrado y su reinicio, y la función `mapear_a_pantalla`, utilizada en la demostración. |
| `prueba_estabilizacion.py` | Script de prueba en vivo con cámara, comparación de coordenadas crudas y filtradas, control del puntero y grabación de evidencia. |
| `test_estabilizacion.py` | Pruebas automáticas de reducción de ruido sintético, recuperación del seguimiento, validación de entradas y mapeo de coordenadas. |

El filtro original de T2.2.1 se utiliza como dependencia, sin modificar su implementación.

### 3. Funcionamiento

El sistema obtiene la punta del índice desde `DatosMano` y comprueba que la postura sea `PUNTERO`. Las coordenadas se transforman proporcionalmente a píxeles de pantalla y se procesan con `FiltroOneEuro2D` antes de enviarlas a `PunteroVirtual`.

| Condición | Comportamiento |
|---|---|
| Postura `PUNTERO` | Actualiza la posición del puntero con las coordenadas filtradas. |
| Otra postura o ausencia de mano | Oculta el puntero y reinicia el filtro. |
| Cambio de lateralidad, pausa mayor a 0.25 s o tiempo no creciente | Reinicia el filtro para evitar arrastrar una trayectoria anterior. |
| Coordenadas o tiempo no finitos | Descarta la muestra y reinicia el filtro. |
| Ausencia de nuevos fotogramas durante más de 0.25 s | Oculta el puntero y reinicia el filtro. |

La ventana comparativa representa la posición cruda en **naranja** y la filtrada en **verde**. Es posible alternar cuál de las dos controla el puntero sin interrumpir la comparación.

### 4. Integración

El flujo de procesamiento utilizado es:

1. `modulo1_cap.py`: captura los fotogramas de la cámara.
2. `extraccion_landmarks.py`: entrega la posición del índice y los datos de la mano.
3. `reconocimiento_posturas.py`: identifica la postura `PUNTERO`.
4. `estabilizacion_puntero.py`: realiza el mapeo de demostración y administra el filtro One Euro.
5. `puntero_virtual.py`: muestra el puntero sobre la pantalla.
6. `prueba_estabilizacion.py`: coordina la demostración y registra la evidencia.

Esta versión utiliza un **mapeo proporcional con espejo horizontal**, sin calibración proyectiva. La transformación mediante homografía corresponde a T2.1.3; sus coordenadas de pantalla podrán entregarse a `EstabilizadorPuntero.actualizar` en lugar del mapeo proporcional. La prueba trabaja con una sola mano y no identifica al presentador entre varias personas.

### 5. Ejecución

Se requiere una cámara web, OpenCV, MediaPipe Tasks, NumPy, PyQt5 y el modelo `hand_landmarker.task` ubicado en `src/captura`.

Desde la raíz del repositorio (`AIRE-TEL328`), ejecutar:

```bash
python src/calibracion/prueba_estabilizacion.py
```

Si el modelo se encuentra en otra carpeta, indicar su ruta real mediante `--modelo`. Para seleccionar la cámara, utilizar `--cam 0` o `--cam 1`.

Para ejecutar únicamente la ventana comparativa, sin el puntero transparente:

```bash
python src/calibracion/prueba_estabilizacion.py --sin-overlay
```

En este modo se utiliza una referencia de pantalla de 1280 × 720 píxeles. Con el puntero transparente se usa la resolución de la pantalla principal.

Los parámetros iniciales son `min_cutoff=1.2` y `beta=0.015`. Se pueden ajustar al iniciar:

```bash
python src/calibracion/prueba_estabilizacion.py --min-cutoff 1.0 --beta 0.01
```

La ventana de AIRE debe estar enfocada para recibir los controles:

| Tecla | Acción |
|---|---|
| `F` | Activa o desactiva el filtrado de la salida enviada al puntero. |
| `R` | Inicia o detiene la grabación MP4 y el registro CSV. |
| `E` | Marca el inicio o fin de una fase de apuntado quieto en el CSV. |
| `S` | Guarda una captura PNG de la ventana comparativa. |
| `Q` / `Esc` | Finaliza la prueba y libera los recursos. |

### 6. Pruebas y resultados

Se implementaron cinco pruebas automáticas, ejecutables sin cámara ni interfaz gráfica:

```bash
python -m unittest discover -s src/calibracion -p test_estabilizacion.py -v
```

| Prueba realizada | Resultado |
|---|---|
| Reducción de ruido sintético en apuntado fijo | Desviación estándar filtrada inferior al 50 % de la señal de entrada, después del tramo inicial. |
| Recuperación tras pérdida de mano, cambio de postura, pausa, lateralidad o retroceso temporal | Reinicio sin arrastrar la posición anterior. |
| Entrada no finita y recuperación posterior | Muestra descartada y seguimiento recuperado. |
| Mapeo de esquinas, espejo y límites de pantalla | Coordenadas dentro del rango esperado. |
| Parámetros inválidos del filtro | Rechazados mediante `ValueError`. |

Las cinco pruebas automáticas fueron superadas. También se realizó una ejecución inicial con cámara y generación de video y CSV. La evaluación cuantitativa de estabilidad y latencia con cámara real y proyector queda pendiente; las pruebas sintéticas no demuestran por sí solas el cumplimiento de RNF2 en sala.

### 7. Evidencia y estado de la tarea

**T2.1.1 — Implementada y probada inicialmente; pendiente de medición en sala e incorporación de la evidencia de entrega.**

La demostración guarda los archivos en `src/calibracion/evidencia/T2_1_1/`, o en la carpeta indicada mediante `--salida`:

| Formato | Contenido |
|---|---|
| MP4 | Cámara y panel comparativo, grabados a 20 FPS, sin audio ni captura completa del escritorio. Puede repetir imágenes cuando la inferencia es más lenta. |
| CSV | Tiempo, postura, coordenadas crudas y filtradas en píxeles de pantalla, estado del filtro, fases quietas y tiempo de procesamiento. |
| PNG | Captura de la ventana comparativa. |

Para la evidencia se propone mostrar apuntado fijo, movimientos lentos y rápidos, comparación con el filtro desactivado y recuperación tras retirar la mano. El CSV permite comparar la dispersión de las coordenadas durante cada fase quieta por separado. El tiempo de procesamiento mostrado no representa la latencia completa desde la captura hasta la visualización.

---

## T2.2.1: Filtro de suavizado del puntero (EMA o One Euro) probado con trayectorias grabadas

**Responsable:** Benjamín Abde

### 1. Descripción

Este módulo implementa la etapa de filtrado adaptativo espacio-temporal (`M3: EST`) destinada a suprimir el temblor involuntario del pulso humano y el ruido de alta frecuencia de la cámara sobre las coordenadas del dedo índice (`mano.punta_indice` o coordenadas proyectadas por homografía).

El objetivo principal es dar cumplimiento al requisito no funcional **RNF2 (Estabilidad del Puntero)** —mantener una oscilación menor a $\pm 5\text{ px}$ cuando el usuario apunta a una posición fija— sin introducir el retraso (*phase lag*) propio de los filtros de media móvil tradicionales durante desplazamientos rápidos (**RNF1: Latencia $< 100\text{ ms}$**).

### 2. Archivos implementados

| Archivo | Descripción |
|---|---|
| `filtro_one_euro.py` | Implementa las clases `FiltroPasoBajo`, `FiltroOneEuro`, `FiltroOneEuro2D` y `FiltroEMA2D` para el suavizado bidimensional $(x, y)$ del cursor virtual. |
| `prueba_filtro.py` | Script de validación que evalúa el filtro sobre trayectorias grabadas (`evidencia/trayectoria_grabada.csv`), comprueba las métricas mediante `assert` y genera la gráfica comparativa. |
| `evidencia/captura_benchmark_one_euro.png` | Captura experimental comparando Señal Bruta, Filtro EMA fijo y Filtro One Euro ($1€$). |
| `evidencia/trayectoria_grabada.csv` | Trayectoria grabada de 180 muestras utilizada para la evaluación reproducible de estabilidad y latencia. |

### 3. Funcionamiento

El algoritmo **One Euro Filter** (Casiez et al., CHI 2012) es un filtro de paso bajo de primer orden cuya frecuencia de corte $f_c$ se adapta dinámicamente en cada fotograma en función de la velocidad instantánea $|\hat{\dot{x}}|$ del dedo:

$$f_c = f_{c,\min} + \beta \cdot |\hat{\dot{x}}|$$

$$\alpha = \frac{1}{1 + \frac{\tau}{\Delta t}}, \quad \text{con } \tau = \frac{1}{2\pi f_c}$$

$$\hat{x}_i = \alpha x_i + (1 - \alpha)\hat{x}_{i-1}$$

| Régimen de movimiento | Comportamiento de $f_c$ | Efecto sobre el puntero virtual |
|---|---|---|
| **Apuntado fijo** ($|\dot{x}| \approx 0$) | $f_c \to f_{c,\min} = 1.2\text{ Hz}$ | Suavizado intenso que elimina el *jitter* y mantiene el cursor dentro del círculo de $\pm 5\text{ px}$ (RNF2). |
| **Desplazamiento rápido** ($|\dot{x}| \gg 0$) | $f_c$ crece proporcionalmente a $\beta = 0.015$ | El peso $\alpha \to 1$, permitiendo que el cursor siga inmediatamente al dedo sin retraso perceptible (RNF1). |

### 4. Integración

El módulo está diseñado para integrarse de forma directa entre el extractor de landmarks / homografía y el puntero virtual (`puntero_virtual.py`):

```python
from src.calibracion.filtro_one_euro import FiltroOneEuro2D

filtro = FiltroOneEuro2D(min_cutoff=1.2, beta=0.015)

# En cada fotograma cuando el estado es PUNTERO:
x_crudo, y_crudo = mano.punta_indice
x_estable, y_estable = filtro.filtrar(x_crudo, y_crudo)
puntero.mover(int(x_estable), int(y_estable))
```

### 5. Ejecución

Desde la raíz del repositorio, ejecutar:

```bash
python src/calibracion/prueba_filtro.py
```

El script cargará `src/calibracion/evidencia/trayectoria_grabada.csv`, ejecutará las verificaciones de estabilidad y actualizará la captura en `src/calibracion/evidencia/captura_benchmark_one_euro.png`.

### 6. Pruebas y resultados

Se evaluó el comportamiento del `FiltroOneEuro2D` frente a la señal bruta sin filtrar y frente a un `FiltroEMA2D` ($\alpha = 0.18$) sobre la trayectoria grabada:

| Métrica evaluada | Señal Bruta (Sin filtro) | Filtro EMA fijo ($\alpha=0.18$) | Filtro One Euro ($1€$) | Criterio de éxito |
|---|---|---|---|---|
| **Oscilación máxima en apuntado fijo** | $11.59\text{ px}$ | $3.55\text{ px}$ | **$4.54\text{ px}$** | **Cumple RNF2 ($< \pm 5.0\text{ px}$)** |
| **Desviación estándar en reposo ($\sigma$)** | $2.68\text{ px}$ | $0.82\text{ px}$ | **$0.96\text{ px}$ (-64%)** | **Alta estabilidad** |
| **Desfase medio en movimiento rápido** | $0.0\text{ px}$ | $68.8\text{ px}$ *(alto retraso)* | **$7.0\text{ px}$** *(sin retraso)* | **Cumple RNF1 ($< 100\text{ ms}$)** |

### 7. Evidencia y estado de la tarea

**T2.2.1 — Implementada y validada con trayectorias grabadas (Código + captura).**

La evidencia gráfica y los datos de la trayectoria evaluada se encuentran en la carpeta [`src/calibracion/evidencia/`](./evidencia/).

---

## T2.1.2: Calibración de la proyección con 4 esquinas

**Responsable:** Juan Pablo Prieto

`calibrar_esquinas.py` muestra la cámara (módulo de captura de Alonso) y permite marcar con el mouse las 4 esquinas de la proyección, en cualquier orden. Con ellas `homography.py` (`HomographyCalibrator`, de Benjamín) calcula la homografía cámara → pantalla y se guarda en `calibracion.json` (no se sube al repo: depende de cada sala).

```bash
python src/calibracion/calibrar_esquinas.py --ancho 1920 --alto 1080   # resolución de la presentación
python src/calibracion/calibrar_esquinas.py --imagen foto.jpg          # sobre una imagen fija
```

Controles: clic = esquina, `z` deshacer, `r` borrar, `s` guardar, `q` salir. Con las 4 esquinas se abre una *vista rectificada* para comprobar que la proyección queda bien encuadrada.

Uso desde T2.1.3:

```python
from homography import HomographyCalibrator
calib = HomographyCalibrator()
calib.load_from_file("src/calibracion/calibracion.json")
x_pantalla, y_pantalla = calib.transform_point(*mano.punta_indice)  # en píxeles de cámara
```

Pruebas: `python -m pytest tests/test_homography.py`

---
## T2.1.4: Pantalla de calibración con 4 marcadores ArUco proyectados en las esquinas

**Responsable:** Fernanda

### 1. Descripción

Esta tarea implementa una pantalla de calibración que proyecta cuatro marcadores ArUco en las esquinas de una pantalla secundaria o TV. Estos marcadores sirven como referencias visuales para que el sistema pueda detectar los límites de la proyección y realizar posteriormente la calibración automática mediante homografía (T2.1.5).

### 2. Archivo implementado

| Archivo | Descripción |
|---|---|
| `proyectar_aruco.py` | Genera los cuatro marcadores ArUco, construye la imagen de proyección y la muestra en la segunda pantalla en modo pantalla completa. |

### 3. Funcionamiento

El programa utiliza el diccionario `DICT_4X4_50` y genera cuatro marcadores con los siguientes identificadores:

| ID | Posición |
|---|---|
| 0 | Superior izquierda |
| 1 | Superior derecha |
| 2 | Inferior derecha |
| 3 | Inferior izquierda |

Los marcadores se distribuyen sobre un fondo blanco, manteniendo un orden fijo para facilitar su identificación desde la cámara.

La ventana se posiciona en la segunda pantalla, se ajusta a la resolución configurada y se muestra en pantalla completa.

### 4. Parámetros configurables

El script permite modificar los siguientes parámetros:

| Parámetro | Valor predeterminado | Descripción |
|---|---:|---|
| `--ancho` | 1360 | Ancho de la pantalla |
| `--alto` | 768 | Alto de la pantalla |
| `--x` | 1360 | Posición horizontal de la ventana |
| `--y` | 0 | Posición vertical de la ventana |
| `--tamano` | 180 | Tamaño de cada marcador |
| `--margen` | 25 | Margen respecto de los bordes |

### 5. Ejecución

Desde la raíz del repositorio:

```bash
python src/calibracion/proyectar_aruco.py
```

También se pueden especificar los parámetros:

```bash
python src/calibracion/proyectar_aruco.py --ancho 1360 --alto 768 --x 1360 --y 0 --tamano 180 --margen 25
```

Para cerrar la proyección, presionar `Q` o `Esc`.

### 6. Pruebas y resultados

Se realizó una prueba funcional utilizando una TV con resolución de 1360 × 768 píxeles.

Se verificó visualmente la proyección de los cuatro marcadores ArUco en las esquinas de la pantalla, respetando sus identificadores y distribución.

La prueba permitió comprobar la generación y visualización de los marcadores en la segunda pantalla.

La detección de los marcadores desde la cámara y el cálculo de la homografía corresponden a la tarea T2.1.5.

### 7. Estado de la tarea

**T2.1.4 — Implementada y probada funcionalmente en una TV de 1360 × 768 píxeles.**


## T2.1.5: Detección automática de marcadores ArUco y respaldo manual

**Responsable:** Alonso Toro

### Qué se hizo

1. **Detección automática de ArUco (`calibrar_aruco.py`):**
   - Usa `cv2.aruco.ArucoDetector` sobre el frame de la cámara (o una imagen fija) para detectar los 4 marcadores en las esquinas de la proyección.
   - Toma la esquina exterior de cada marcador según su ID en orden horario (`[Sup. Izq, Sup. Der, Inf. Der, Inf. Izq]`) para cubrir exactamente el área proyectada.
2. **Cálculo de homografía (`HomographyCalibrator`):**
   - Pasa los 4 puntos detectados a `HomographyCalibrator` (`homography.py`, T2.1.1) para calcular la matriz `H` (3×3) cámara → pantalla (`1920×1080` por defecto) y guardarla en `calibracion.json`.
3. **Respaldo manual (T2.1.2):**
   - Si no se detectan los 4 marcadores (por oclusión, luz o porque la proyección no los tiene), o si en vivo se presiona `m`, el flujo cae automáticamente a `calibrar_esquinas.py` (T2.1.2) para marcar las 4 esquinas con el mouse.
4. **Demo visual e interacción (`demo_t2_1_5.py` y `ajustar_esquinas.py`):**
   - Interfaz en PyQt5 para probar sobre `imagenes_pruebas/`: al presionar **"Calibrar"** detecta los 4 ArUco (o activa el respaldo manual), dibuja el cuadrilátero de la homografía, permite **arrastrar cada esquina con el mouse** y muestra la matriz `H` (3×3) actualizándose en tiempo real.
5. **Pruebas unitarias (`tests/test_calibrar_aruco.py`):**
   - Valida la detección de 4 marcadores sintéticos, el cálculo de `H` y que retorne `None` cuando falta algún marcador.

### Dependencia con T2.1.4

La proyección de los cuatro marcadores corresponde al archivo `proyectar_aruco.py` (T2.1.4). Para la detección automática, esta tarea utiliza el diccionario `DICT_4X4_50` y los IDs `0, 1, 2, 3`, distribuidos en orden horario: superior izquierda, superior derecha, inferior derecha e inferior izquierda.

### Archivos

- [`calibrar_aruco.py`](./calibrar_aruco.py): detección automática en vivo desde cámara o sobre imagen fija, cálculo de homografía y respaldo manual T2.1.2.
- [`demo_t2_1_5.py`](./demo_t2_1_5.py): interfaz visual en PyQt5 para probar sobre `imagenes_pruebas/`, visualizar el polígono de homografía, ajustar esquinas arrastrando con el mouse y ver la matriz `H` (3×3) en tiempo real.
- [`ajustar_esquinas.py`](./ajustar_esquinas.py): editor ligero en OpenCV para arrastrar las 4 esquinas sobre una imagen.
- [`tests/test_calibrar_aruco.py`](../../tests/test_calibrar_aruco.py): pruebas unitarias con marcadores ArUco sintéticos.

### Ejecución

```bash
# Calibración automática en vivo (presiona 'm' para respaldo manual T2.1.2)
python3 src/calibracion/calibrar_aruco.py

# Demo visual con imágenes de prueba y matriz H en vivo
python3 src/calibracion/demo_t2_1_5.py

# Pruebas unitarias
python3 -m unittest tests/test_calibrar_aruco.py -v
```


---

## T2.2.3: Integrar el filtro en vivo con la cámara, la postura de puntero y la ventana transparente

**Responsable:** Benjamín Abde

### 1. Descripción

Esta tarea integra en tiempo real la captura de video (`modulo1_cap.py`), la extracción de landmarks (`extraccion_landmarks.py`), el reconocimiento de la postura `PUNTERO` (`reconocimiento_posturas.py`), el filtro adaptativo `FiltroOneEuro2D` (`filtro_one_euro.py`) y el despliegue del láser sobre la ventana transparente *click-through* (`puntero_virtual.py`).

Si existe una calibración proyectiva válida (`calibracion.json`) para la resolución activa, proyecta las coordenadas mediante homografía; en caso contrario, aplica automáticamente el mapeo proporcional con espejo horizontal para operar en cualquier monitor.

### 2. Archivos implementados

| Archivo | Descripción |
|---|---|
| `integracion_filtro_vivo.py` | Implementa `IntegradorPunteroEnVivo` y el bucle en vivo con panel comparativo (crudo vs One Euro), control del overlay transparente y exportación sincronizada de `.mp4` y `.csv`. |
| `../../tests/test_t2_2_3_y_t3_2_1.py` | Pruebas automatizadas de confirmación de postura `PUNTERO`, atenuación de oscilaciones y ocultamiento inmediato al pasar a `REPOSO`. |
| `evidencia/T2_2_3/video_corto_T2_2_3.mp4` | Video corto demostrativo en vivo (apuntado fijo, desplazamiento continuo y ocultamiento/reactivación en reposo). |
| `evidencia/T2_2_3/registro_en_vivo_T2_2_3.csv` | Registro cuantitativo cuadro a cuadro de 346 muestras capturadas en tiempo real. |
| `evidencia/T2_2_3/captura_T2_2_3_en_vivo.png` | Gráfica generada desde el CSV real comparando coordenadas crudas vs filtradas y estado de visibilidad del overlay. |

### 3. Funcionamiento

| Condición en vivo | Comportamiento del integrador y overlay |
|---|---|
| Postura `PUNTERO` confirmada ($\ge 2$ cuadros consecutivos) | Proyecta `mano.punta_indice` a pantalla, filtra con `FiltroOneEuro2D` (`min_cutoff=1.2`, `beta=0.015`) y muestra/mueve `PunteroVirtual`. |
| Cambio a `REPOSO`, `MANO_ABIERTA` o ausencia de mano | Oculta inmediatamente el láser de la ventana transparente y reinicia el estado interno del filtro para no arrastrar posiciones previas. |
| Pausa de captura $> 0.25\text{ s}$ o cambio de mano | Reinicia el estabilizador y apaga el cursor por seguridad. |

### 4. Integración

1. `modulo1_cap.py` $\rightarrow$ entrega `PaqueteFotograma` a 30 FPS sin bloqueo.
2. `extraccion_landmarks.py` $\rightarrow$ detecta `DatosMano` y extrae `punta_indice` (Landmark 8).
3. `reconocimiento_posturas.py` $\rightarrow$ clasifica `PUNTERO`, `MANO_ABIERTA`, `REPOSO` o `TRANSICION`.
4. `integracion_filtro_vivo.py` $\rightarrow$ aplica homografía/mapeo + `EstabilizadorPuntero` (`FiltroOneEuro2D`).
5. `puntero_virtual.py` $\rightarrow$ dibuja el haz láser sobre la ventana transparente sin interceptar clics.

### 5. Ejecución

```bash
# Modo guiado automático (15 segundos -> exporta video corto MP4 + CSV)
python src/calibracion/integracion_filtro_vivo.py --auto

# Modo interactivo libre (R: grabar/detener, F: filtro ON/OFF, E: marcar quieto, Q: salir)
python src/calibracion/integracion_filtro_vivo.py
```

### 6. Pruebas y resultados en vivo

En la sesión experimental registrada en [`evidencia/T2_2_3/registro_en_vivo_T2_2_3.csv`](./evidencia/T2_2_3/registro_en_vivo_T2_2_3.csv) se obtuvieron las siguientes métricas:

| Métrica medida en vivo | Valor obtenido | Criterio evaluado |
|---|---|---|
| **Muestras totales registradas** | `346` fotogramas (~15 s) | Flujo continuo en tiempo real |
| **Cuadros con puntero transparente activo** | `249` visibles / `97` ocultos en `REPOSO` | Encendido en `PUNTERO` y apagado limpio en `REPOSO` |
| **Tiempo medio de procesamiento por cuadro** | **`22.81 ms`** | **Cumple RNF1 ($< 100\text{ ms}$)** |
| **Corrección media instantánea $\|\mathbf{p}_{\text{crudo}} - \mathbf{p}_{1€}\|$** | `6.99 px` | Supresión de temblor sin retraso perceptible |

### 7. Evidencia y estado de la tarea

**T2.2.3 — Implementada y validada en vivo (Código + video corto + CSV).**

Toda la evidencia se encuentra en [`src/calibracion/evidencia/T2_2_3/`](./evidencia/T2_2_3/).


## Integración RF4: Seguimiento y aislamiento del expositor en vivo

### 1. Descripción

Se integró el módulo `SeguimientoExpositorRF4` al flujo de ejecución en vivo del puntero virtual, permitiendo identificar y mantener el seguimiento del expositor principal frente a otras personas que puedan aparecer en el campo de visión de la cámara.

El objetivo es evitar que las manos de personas ubicadas en el fondo interfieran con el control del puntero, incorporando un mecanismo de memoria temporal y bloqueo de seguridad con recuperación manual.

### 2. Archivos involucrados

| Archivo | Descripción |
|---|---|
| `integracion_filtro_vivo.py` | Integra el seguimiento RF4 al procesamiento en vivo del puntero. |
| `../gestos/seguimiento_expositor_rf4.py` | Identifica al expositor principal, descarta manos distractoras y administra el estado de seguimiento y bloqueo. |
| `../captura/extraccion_landmarks.py` | Extrae landmarks de hasta 8 manos simultáneamente. |
| `../../tests/test_t2_2_3_y_t3_2_1.py` | Contiene pruebas automatizadas de integración y seguimiento RF4. |

### 3. Funcionamiento

1. El extractor detecta hasta 8 manos presentes en la escena.
2. `SeguimientoExpositorRF4` analiza las manos detectadas y selecciona exclusivamente la correspondiente al expositor autorizado.
3. El integrador del puntero recibe únicamente la mano identificada por RF4.
4. Cuando no existe una mano autorizada, el puntero se oculta y no procesa comandos de movimiento.
5. Si el expositor desaparece durante un período inferior a 10 segundos, el sistema conserva su identidad y permite recuperar el seguimiento automáticamente.
6. Si la ausencia supera los 10 segundos, se activa un bloqueo que impide que otra persona tome el control.
7. La recuperación requiere intervención manual mediante la tecla `N`, que reinicia el seguimiento RF4, el estabilizador del puntero y los historiales de coordenadas. Posteriormente, se debe identificar nuevamente al expositor.

### 4. Parámetros y controles

| Parámetro o tecla | Función |
|---|---|
| `max_manos=8` | Permite detectar varias manos simultáneamente. |
| `tiempo_memoria_s=10.0` | Define el tiempo máximo de memoria del expositor. |
| `N` | Libera el bloqueo manual y permite identificar nuevamente al expositor. |
| `R` | Inicia o detiene la grabación. |
| `F` | Activa o desactiva el filtro. |
| `E` | Marca una fase de apuntado quieto. |
| `Q` / `Esc` | Finaliza la ejecución. |

### 5. Pruebas y validación

Se realizaron pruebas automatizadas y pruebas funcionales con cámara real.

**Pruebas automatizadas:**
- Seguimiento del expositor frente a tres personas moviéndose en el fondo.
- Descarte de manos distractoras.
- Bloqueo manual después del tiempo máximo de ausencia.
- Recuperación del seguimiento mediante reinicio manual.
- Integración con el puntero y ocultamiento en estado de reposo.

**Pruebas funcionales en vivo:**

- Identificación inicial del expositor y activación del puntero.
- Ingreso de otra persona al campo de visión sin pérdida del control.
- Recuperación automática después de una pausa inferior a 10 segundos.
- Bloqueo del sistema después de superar los 10 segundos de ausencia.
- Recuperación manual mediante la tecla `N` y nueva identificación del expositor.

Las pruebas funcionales en vivo fueron realizadas satisfactoriamente.

### 6. Estado de implementación

**Integración RF4 en vivo — Implementada y validada funcionalmente.**

La integración permite mantener el control del puntero asociado al expositor autorizado, descartar interferencias de otras personas y aplicar un mecanismo de bloqueo con recuperación manual por seguridad.
