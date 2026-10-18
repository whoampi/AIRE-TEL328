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


