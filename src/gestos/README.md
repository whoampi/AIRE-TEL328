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

---

## T1.2.2: Detección del barrido lateral a izquierda y derecha

**Responsable:** Benjamín Abde

### 1. Descripción

Esta tarea implementa la detección cinemática de gestos dinámicos de barrido horizontal (*swipe* hacia la izquierda y hacia la derecha) a partir del seguimiento temporal del centroide de la palma (`centro_palma`) entregado por el módulo de extracción de landmarks (`T1.1.1`) y la postura clasificada (`T1.2.1`).

Su objetivo es identificar desplazamientos laterales intencionales de la mano abierta para avanzar o retroceder diapositivas (`RF1`), discriminando movimientos naturales de gesticulación, transiciones desde el modo puntero y el movimiento de retorno de la mano hacia el centro (`RNF3`).

### 2. Archivos implementados

| Archivo | Descripción |
|---|---|
| `deteccion_barrido.py` | Contiene la clase `DetectorBarrido` y la función `detectar_barrido(mano, detector)`, encargadas de evaluar la trayectoria y velocidad horizontal de la palma. |
| `prueba_barrido.py` | Script de pruebas que incluye validaciones automáticas con trayectorias simuladas (`assert`) y modo de prueba interactiva en vivo con cámara web (`--camara`). |
| `evidencia/video_demo_T1_2_2.mp4` | Video corto demostrativo del reconocimiento de barridos laterales en tiempo real. |

### 3. Funcionamiento

El detector mantiene una ventana temporal deslizante de hasta `0.45 s` con las muestras recientes `(timestamp, x, y, postura)` del centro de la palma (`mano.centro_palma`). En cada fotograma evalúa sub-trazos activos dentro del rango `0.08 s <= dt <= 0.40 s` que finalizan en el cuadro actual, evitando que periodos previos de reposo diluyan el cálculo de la velocidad.

Para confirmar un barrido válido se exigen las siguientes condiciones:

| Criterio | Condición evaluada | Propósito |
|---|---|---|
| Postura habilitadora | Inicio y término del trazo en `MANO_ABIERTA` ($\ge 75\%$ del trazo abierto y sin cuadros en `PUNTERO`). | Evitar disparos al mover el dedo apuntando o con el puño cerrado. |
| Desplazamiento mínimo | $|\Delta x| \ge 75\text{ px}$ | Descartar micro-movimientos o temblores de la mano. |
| Velocidad mínima | $v_x = |\Delta x| / \Delta t \ge 240\text{ px/s}$ | Confirmar que el gesto sea un barrido rápido e intencional. |
| Predominancia horizontal | $|\Delta x| \ge 1.5 \cdot |\Delta y|$ | Rechazar elevaciones o bajadas diagonales del brazo. |
| Monotonía direccional | Sin retrocesos $> 5\text{ px}$ en sentido contrario dentro del trazo. | Descartar movimientos erráticos de ida y vuelta. |
| Filtro de saltos y *cooldown* | Reinicio ante saltos $> 260\text{ px}$ e inhibición de buffer durante `0.8 s` tras un disparo. | Impedir que el retorno de la mano al centro o un cambio de mano dispare el barrido opuesto. |

Según el signo del desplazamiento horizontal $\Delta x$, el módulo emite:
- `BARRIDO_DERECHA` ($\Delta x > 0$)
- `BARRIDO_IZQUIERDA` ($\Delta x < 0$)
- `None` (si no se cumple un barrido intencional)

### 4. Integración

El flujo de procesamiento sigue la estructura modular del repositorio:

1. `modulo1_cap.py`: captura los fotogramas de la cámara web.
2. `extraccion_landmarks.py`: obtiene el objeto `DatosMano` con `centro_palma` y el estado de los dedos.
3. `reconocimiento_posturas.py`: determina la postura actual (`MANO_ABIERTA`, `PUNTERO`, `REPOSO`, `TRANSICION`).
4. `deteccion_barrido.py`: analiza la cinemática de `centro_palma` y emite `BARRIDO_DERECHA` o `BARRIDO_IZQUIERDA`, compatibles directamente con `Evento` de `maquina_estados.py`.

### 5. Ejecución

Para ejecutar la batería de pruebas simuladas desde la raíz del repositorio:

```bash
python src/gestos/prueba_barrido.py
```

Para ejecutar la prueba interactiva en vivo utilizando la cámara web:

```bash
python src/gestos/prueba_barrido.py --camara
```

### 6. Pruebas y resultados

Se verificó el detector tanto mediante escenarios simulados como con pruebas en vivo frente a la cámara:

| Prueba realizada | Resultado observado |
|---|---|
| Desplazamiento rápido a la derecha con mano abierta | `BARRIDO_DERECHA` detectado correctamente. |
| Desplazamiento rápido a la izquierda con mano abierta | `BARRIDO_IZQUIERDA` detectado correctamente. |
| Barrido inmediatamente después de estar en reposo | Detectado sin dilución de velocidad. |
| Movimiento rápido en modo `PUNTERO` abriendo la mano al final | Rechazado correctamente (`None`). |
| Retorno de la mano al centro durante el período de *cooldown* | Ignorado sin disparar el barrido inverso. |
| Salto brusco de coordenadas por cambio de mano | Buffer reiniciado sin falso positivo. |

### 7. Evidencia y estado de la tarea

**T1.2.2 — Implementada y validada (Código + video corto).**

El video demostrativo se encuentra en [`src/gestos/evidencia/video_demo_T1_2_2.mp4`](./evidencia/video_demo_T1_2_2.mp4).

---

## T1.4.1: Máquina de estados para integración de posturas, barridos y acciones

**Responsable:** Fernanda Manríquez

### 1. Descripción

Esta tarea implementa una máquina de estados para gestionar la interacción gestual del sistema AIRE, integrando las posturas reconocidas por la tarea T1.2.1 con eventos de barrido lateral y acciones de control de presentaciones.

Su objetivo es controlar las transiciones entre distintos modos de funcionamiento, evitando activaciones accidentales o la ejecución repetida de comandos.

La implementación permite realizar pruebas mediante eventos simulados, sin depender inicialmente de los módulos de navegación y control de diapositivas desarrollados por otros integrantes del equipo.

### 2. Archivos implementados

| Archivo | Descripción |
|---|---|
| `maquina_estados.py` | Implementa los estados del sistema, las transiciones, el procesamiento de eventos y los mecanismos de seguridad. |
| `prueba_maquina_estados.py` | Contiene pruebas automáticas con eventos simulados para verificar el comportamiento de la máquina. |
| `prueba_integracion.py` | Permite comprobar la integración entre el reconocimiento de posturas T1.2.1 y la máquina de estados utilizando la cámara web. |

### 3. Funcionamiento

La máquina de estados se implementa mediante la clase `MaquinaEstados`, que recibe eventos y determina el estado correspondiente y las acciones que deben generarse.

Se definieron tres estados:

| Estado | Descripción |
|---|---|
| `REPOSO` | Estado inicial del sistema. No se generan comandos de navegación. |
| `PUNTERO` | Modo asociado al reconocimiento de la postura de puntero. |
| `NAVEGACION` | Modo que permite procesar eventos de barrido lateral. |

Los eventos reconocidos son:

- `PUNTERO`
- `MANO_ABIERTA`
- `REPOSO`
- `TRANSICION`
- `BARRIDO_IZQUIERDA`
- `BARRIDO_DERECHA`

La función `procesar_evento(evento)` recibe uno de estos eventos, actualiza el estado cuando corresponde y devuelve una acción o `None` si no debe ejecutarse ninguna.

### 4. Mecanismos de seguridad implementados

**Confirmación de posturas**

Se requiere detectar una postura durante tres evaluaciones consecutivas antes de activar los modos `PUNTERO` o `NAVEGACION`, reduciendo cambios provocados por detecciones aisladas.

**Control de activaciones repetidas**

La acción `ACTIVAR_PUNTERO` se genera únicamente al ingresar al modo puntero, evitando emitir continuamente la misma solicitud mientras se mantiene la postura.

**Cooldown de barridos**

Se establece un intervalo mínimo de un segundo entre barridos aceptados para evitar cambios consecutivos de diapositiva.

**Rearme de barridos**

Después de aceptar un barrido, la máquina se desarma y requiere una nueva confirmación de mano abierta antes de permitir otra acción de navegación.

**Transiciones de seguridad**

- `REPOSO` provoca el retorno inmediato al estado de reposo.
- Una o dos detecciones consecutivas de `TRANSICION` conservan temporalmente el estado anterior.
- Tres detecciones consecutivas de `TRANSICION` provocan el retorno a `REPOSO`.

### 5. Integración con el reconocimiento de posturas

La integración utiliza los módulos previamente desarrollados en el proyecto:

1. `modulo1_cap.py`: obtiene los fotogramas desde la cámara web.
2. `extraccion_landmarks.py`: detecta la mano y extrae los landmarks mediante MediaPipe.
3. `reconocimiento_posturas.py`: clasifica la postura detectada.
4. `maquina_estados.py`: recibe el evento correspondiente y gestiona las transiciones.
5. `prueba_integracion.py`: visualiza la postura reconocida y el estado actual de AIRE.

Esta integración permite comprobar el cambio entre los modos `REPOSO`, `PUNTERO` y `NAVEGACION` mediante gestos capturados en tiempo real.

### 6. Ejecución

Para ejecutar las pruebas simuladas, utilizar Python desde la raíz del repositorio:

```bash
python src/gestos/prueba_maquina_estados.py
```

Para ejecutar la integración con cámara:

```bash
python src/gestos/prueba_integracion.py
```

La prueba de integración requiere OpenCV, MediaPipe, NumPy, una cámara web y el modelo `hand_landmarker.task` ubicado en `src/captura`.

Para cerrar la ventana de la cámara, presionar `Q` o `Esc`.

### 7. Pruebas y resultados

Se realizaron pruebas utilizando eventos simulados y pruebas de integración con cámara.

| Prueba | Resultado |
|---|---|
| Transiciones básicas entre estados | Comportamiento esperado |
| Activación única del puntero | Correcta |
| Cooldown de un segundo | Superada |
| Rearme de barridos | Superada |
| Confirmación de posturas | Superada |
| Prevención de rearme continuo | Superada |
| Transición de seguridad hacia reposo | Superada |
| Integración con reconocimiento de posturas mediante cámara | Funcionamiento inicial comprobado |

Las pruebas simuladas permitieron verificar las condiciones implementadas mediante instrucciones `assert`, mientras que la integración con cámara permitió observar directamente los cambios de estado al realizar distintas posturas.

### 8. Estado de la tarea

**T1.4.1 — Implementación funcional y validada inicialmente mediante eventos simulados.**

Se desarrolló una máquina de estados que integra el reconocimiento de posturas, los eventos de barrido y la generación de acciones lógicas.

**Pendiente para integración completa:**

- Conectar los eventos de barrido con el detector real desarrollado por el equipo.
- Vincular las acciones emitidas con el módulo de control de presentaciones.
- Validar el funcionamiento conjunto con movimientos reales y distintas condiciones de uso.
- Realizar pruebas adicionales de estabilidad, seguridad y rendimiento.

La implementación actual constituye una base funcional para la posterior integración del sistema AIRE.


---

## T3.2.1: Pruebas con una a tres personas moviéndose al fondo, midiendo el criterio de RF4

**Responsable:** Benjamín Abde

### 1. Descripción

Esta tarea implementa y evalúa el aislamiento y seguimiento continuo del expositor principal frente a escenas con personas caminando y gesticulando al fondo, verificando cuantitativamente el cumplimiento de **RF4 (Seguimiento del Expositor)** y **RNF3 (Robustez ante manos secundarias)**.

### 2. Archivos implementados

| Archivo | Descripción |
|---|---|
| `seguimiento_expositor_rf4.py` | Implementa `SeguimientoExpositorRF4` mediante enganche gestual en primer plano, coherencia cinemática espacial, consistencia de profundidad aparente (`radio_palma`) y ventana de memoria del expositor. |
| `evaluar_rf4_fondo.py` | Herramienta de evaluación en vivo o sobre videos grabados (`max_manos=8`), que renderiza los videos con etiquetas diferenciadas (`EXPOSITOR ACTIVO` vs `FONDO DESCARTADO`) y genera la Tabla de Resultados. |
| `../../tests/test_t2_2_3_y_t3_2_1.py` | Pruebas automatizadas validando retención del expositor y bloqueo de hasta 3 distractores simultáneos cruzando por detrás. |
| `evidencia/T3_2_1/video_T3_2_1_3_personas_fondo.mp4` | Video anotado de prueba en escena real con múltiples personas moviéndose al fondo. |
| `evidencia/T3_2_1/tabla_resultados_T3_2_1.*` | Tabla consolidada de métricas RF4 exportada en `.csv`, `.md` y `.png`. |

### 3. Funcionamiento del criterio RF4

| Etapa | Mecanismo implementado | Efecto |
|---|---|---|
| **Enganche inicial** | Exige postura intencional (`MANO_ABIERTA` o `PUNTERO`) y tamaño aparente de primer plano (`radio_palma >= 22 px`) durante 3 cuadros consecutivos. | Evita enganchar manos pequeñas de personas lejanas al iniciar. |
| **Seguimiento continuo** | Asocia la mano del expositor combinando distancia euclidiana al centroide previo y razón de escala aparente ($\ge 50\%$ del radio de referencia). | Impide que una persona que cruza por detrás en la misma coordenada $(x, y)$ robe el foco. |
| **Memoria temporal** | Conserva la zona base del expositor durante `3.5 s` si baja momentáneamente el brazo. | Bloquea manos del fondo mientras el expositor habla sin gesticular. |

### 4. Integración

1. `extraccion_landmarks.py` (`max_manos=8`) $\rightarrow$ detecta todas las manos presentes en la escena.
2. `seguimiento_expositor_rf4.py` $\rightarrow$ separa `mano_expositor` y bloquea `manos_descartadas`.
3. `reconocimiento_posturas.py` + `deteccion_barrido.py` + `maquina_estados.py` $\rightarrow$ procesan exclusivamente las acciones del expositor.

### 5. Ejecución

```bash
# Prueba en vivo con cámara web (indicando cantidad de personas al fondo)
python src/gestos/evaluar_rf4_fondo.py --personas 3 --duracion 14

# Procesamiento de un video grabado con celular o cámara
python src/gestos/evaluar_rf4_fondo.py --video ruta_video.mp4 --personas 3
```

### 6. Tabla de resultados obtenidos (Criterio RF4)

| Escenario | Personas al Fondo | Duración (s) | Cuadros Evaluados | Retención Expositor (%) | Máx. Manos en Escena | Detecciones Fondo Descartadas | Tasa Descarte Fondo (%) | Saltos de Foco (Hijacks) | Falsos Positivos Fondo | Gestos Válidos Expositor | Cumple RF4 |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|
| Escena multiusuario (3 pers. fondo) | 3 | 14.1 | 100 | **98.0%** | 6 | 261 | **100.0%** | **0** | **0** | 1 | **CUMPLE** |

### 7. Evidencia y estado de la tarea

**T3.2.1 — Evaluada y validada con personas en movimiento al fondo (Tabla de resultados + video).**

La tabla de resultados (`.csv`, `.md`, `.png`) y el video anotado se encuentran en [`src/gestos/evidencia/T3_2_1/`](./evidencia/T3_2_1/).

---

## T3.1.3: Descartar las manos de otras personas en posturas, barrido y puntero

**Responsable:** Fernanda Manríquez

### 1. Descripción

Esta tarea integra el seguimiento del expositor RF4 con el reconocimiento de posturas y la detección de barridos laterales, con el objetivo de evitar que las manos de otras personas presentes en la escena puedan controlar la presentación.

El sistema identifica al expositor autorizado y permite que únicamente sus gestos generen eventos y acciones sobre la presentación.

### 2. Archivos relacionados

| Archivo | Descripción |
|---|---|
| `control_presentacion.py` | Integra el seguimiento RF4 con el reconocimiento de posturas, detección de barridos y máquina de estados. |
| `seguimiento_expositor_rf4.py` | Módulo de seguimiento del expositor utilizado como dependencia para identificar y aislar sus manos. |
| `reconocimiento_posturas.py` | Clasifica las posturas de la mano autorizada. |
| `deteccion_barrido.py` | Detecta los barridos laterales realizados por el expositor. |
| `maquina_estados.py` | Procesa los eventos y determina las acciones correspondientes. |

### 3. Funcionamiento

1. El extractor de landmarks detecta hasta 8 manos simultáneamente.
2. El seguimiento RF4 identifica y mantiene al expositor autorizado.
3. Solamente la mano seleccionada por RF4 se entrega al reconocimiento de posturas.
4. La detección de barridos procesa exclusivamente la mano del expositor.
5. Las manos secundarias se descartan y no pueden generar comandos.
6. Si no existe una mano autorizada, el sistema vuelve a REPOSO y reinicia el detector de barridos.

Se incorpora un reinicio manual mediante la tecla `R`, que permite identificar nuevamente al expositor y reiniciar los componentes de navegación.

### 4. Pruebas y resultados

Se ejecutó el controlador de presentación con cámara web para comprobar la integración del seguimiento del expositor con las posturas y los barridos.

También se ejecutó la batería general de pruebas automatizadas del proyecto:

- 36 pruebas aprobadas.
- 5 subtests aprobados.
- Compilación de los módulos modificados sin errores.
- `git diff --check` sin errores.

### 5. Estado de la tarea

**T3.1.3 — Integración implementada y probada funcionalmente.**

Se integró el aislamiento del expositor en el flujo de control gestual, restringiendo el reconocimiento de posturas y barridos a la mano autorizada.
