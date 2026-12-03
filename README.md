# AIRE — Apuntado e Interacción en Realidad Expandida

AIRE controla una presentación (avanzar/retroceder diapositivas y mostrar un puntero láser
virtual) usando solo gestos de una mano frente a una cámara web común. No requiere control
remoto, mouse ni teclado durante la exposición.

Proyecto del curso TEL-328 (Procesamiento Digital de Imágenes, UTFSM, 2026-2). Equipo:
Benjamín Abde, Fernanda Manríquez, Alonso Toro, Juan Pablo Prieto, Paulo Vargas.

## Bitácora

https://1drv.ms/x/c/a8e7db61aaf97441/IQD1UBp_re1bR4c6AYehQb2hASoYoHRqZ1HH3LsWm26UQuU?e=ogDtgM

## Demo Vídeo
https://1drv.ms/v/c/a8e7db61aaf97441/IQBN7J1XVYT7R7xj2V7SZ3tvAdzgFEH7mNbVABp8VK9Fq0I?e=NN55fD

Este es el link que compartimos para revisar el avance: responsables, fechas,
% de logro y los enlaces a la evidencia de cada tarea.

## Cómo funciona

![Diagrama de bloques de AIRE: cámara → captura → landmarks → reconocimiento de postura y barrido, que se bifurca en cambio de diapositiva (RF1) y puntero láser virtual (RF2 + RF3)](docs/aire-diagrama-bloques.svg)

El pipeline usa OpenCV para capturar video y MediaPipe Hands (Tasks API) para obtener los
21 puntos (*landmarks*) de la mano en tiempo real. A partir de esos puntos, reglas
geométricas simples clasifican la postura (`PUNTERO`, `MANO_ABIERTA`, `REPOSO`) y detectan
el barrido lateral. Una homografía calculada a partir de 4 esquinas marcadas a mano mapea
la punta del índice a coordenadas de pantalla, que se estabilizan con un filtro One Euro
antes de dibujar el puntero.

Cada módulo vive en su propia carpeta bajo `src/`, con su propio README y pruebas:

| Carpeta | Qué hace | Detalle |
|---|---|---|
| [`src/captura`](src/captura/Readme.md) | Captura de video, extracción de landmarks (MediaPipe) y seguimiento del expositor (RF4) | T1.1.1, T3.1.2 |
| [`src/gestos`](src/gestos/README.md) | Reconocimiento de postura, barrido lateral, máquina de estados y evaluación RF4 | T1.2.1, T1.2.2, T1.4.1, T1.4.2, T3.2.1 |
| [`src/acciones`](src/acciones/README.md) | Envío de teclas y puntero en ventana transparente | T1.3.1, T1.3.2 |
| [`src/calibracion`](src/calibracion/README.md) | Calibración de 4 esquinas, homografía, filtro de estabilización e integración en vivo | T2.1.1–T2.2.3 |

## Bitácora y Estado del proyecto

La planificación completa, con responsables, fechas y % de avance, está en la
[bitácora](#bitácora).

### Hito 1 — OE1: control gestual básico con fondo blanco

- [x] T1.1.1 Captura OpenCV + landmarks MediaPipe (Alonso)
- [x] T1.1.2 Videos de prueba con fondo blanco (Paulo), pendiente de confirmar, carpeta en OneDrive
- [x] T1.2.1 Reglas geométricas de postura (Fernanda)
- [x] T1.2.2 Barrido lateral izquierda/derecha (Benjamín)
- [x] T1.3.1 Enviar teclas de avance y retroceso (Juan Pablo)
- [x] T1.3.2 Puntero en ventana transparente (Alonso)
- [x] T1.4.1 Máquina de estados (Fernanda)
- [x] T1.4.2 Integración de punta a punta (Juan Pablo), issue #9

Probado con cámara real y una presentación en pantalla completa: el barrido lateral mueve las diapositivas.

### Hito 2 — OE2: puntero calibrado sobre la proyección

- [x] T2.1.1 Estabilización del puntero en vivo (Paulo)
- [x] T2.1.2 Calibración de 4 esquinas con el mouse (Juan Pablo)
- [x] T2.1.3 Punta del índice a la pantalla con homografía + puntero (Paulo)
- [x] T2.1.4 Pantalla de calibración con 4 marcadores ArUco proyectados en las esquinas (Fernanda)
- [x] T2.1.5 Detección automática de los marcadores y cálculo de la homografía, con la selección manual de T2.1.2 como respaldo (Alonso)
- [x] T2.2.1 Filtro de estabilización One Euro (Benjamín)
- [x] T2.2.2 Prueba en sala: medir temblor y retardo (Juan Pablo), [evidencia](src/calibracion/evidencia/T2_2_2/README.md)
- [x] T2.2.3 Integración en vivo del filtro + cámara + postura de puntero + ventana transparente (Benjamín)

### Hito 3 — OE3: detección del presentador con movimiento de fondo

- [x] T3.1.1 Lectura desde archivo de video y set de videos de prueba (Paulo)
- [x] T3.1.2 Identificar al expositor con gesto de inicio en RF4 y seguir su posición (Alonso)
- [x] T3.1.3 Descartar las manos de otras personas en posturas, barrido y puntero (Fernanda)
- [x] T3.2.1 Pruebas con una a tres personas moviéndose al fondo, midiendo el criterio de RF4 (Benjamín)
- [x] T3.3.1 Programa único que une calibración, navegación y puntero: `src/aire.py` (Paulo)
- [x] T3.3.2 Manual de instalación y de usuario: [docs/MANUAL.md](docs/MANUAL.md) (Juan Pablo)
- [x] T3.3.3 Video demo para la Feria (Juan Pablo)

## Instalación

Requisitos: Linux o Windows, Python 3.12, [`uv`](https://docs.astral.sh/uv/) instalado, y una
cámara web.

```bash
git clone git@github.com:whoampi/AIRE-TEL328.git
cd AIRE-TEL328

uv venv --python 3.12
source .venv/bin/activate        # Windows: .venv\Scripts\activate

uv pip install -r requirements.txt
```

**No instales `opencv-python`**: `mediapipe` ya trae `opencv-contrib-python` como
dependencia, y tener ambos paquetes de OpenCV instalados a la vez provoca conflictos.

### Modelos de MediaPipe

AIRE usa dos modelos que se descargan aparte y deben quedar en `src/captura/`:
el de landmarks de mano y el de pose del cuerpo (seguimiento del expositor, RF4).

```bash
curl -L -o src/captura/hand_landmarker.task \
  https://storage.googleapis.com/mediapipe-models/hand_landmarker/hand_landmarker/float16/latest/hand_landmarker.task
curl -L -o src/captura/pose_landmarker_full.task \
  https://storage.googleapis.com/mediapipe-models/pose_landmarker/pose_landmarker_full/float16/latest/pose_landmarker_full.task
```

### Linux: envío de teclas y puntero transparente

- El envío de teclas usa `python-evdev` (UInput), que inyecta a nivel de kernel y funciona
  igual en Xorg y Wayland. Necesita el grupo `uinput` y una regla de udev; el paso a paso
  completo está en [`src/acciones/README.md`](src/acciones/README.md), sección T1.3.1.
  Si no está disponible (falta el paquete o el permiso), `keyboard_emulator.py` cae
  automáticamente a `pynput` (bajo Wayland eso no llega a otras ventanas).
- La ventana transparente del puntero (PyQt5) necesita la librería de sistema
  `libxcb-xinerama0`: `sudo apt install libxcb-xinerama0`.
- Bajo **Wayland** (revisa `echo $XDG_SESSION_TYPE`), PyQt5 cae a XWayland automáticamente;
  si la ventana del puntero no abre, prueba con una sesión "Ubuntu en Xorg" desde la pantalla
  de login.

## Uso del programa final

El programa que une calibración, seguimiento del expositor, navegación y puntero es
`src/aire.py` (T3.3.1). El paso a paso completo, los gestos y la solución de problemas
están en el **[manual de instalación y de usuario](docs/MANUAL.md)** (T3.3.2).

```bash
python src/aire.py --cam 0 --prueba     # practicar los gestos sin controlar el escritorio
python src/aire.py --cam 0 --calibrar   # calibrar la proyección y usar AIRE
python src/aire.py --cam 0              # siguientes veces, con la misma calibración
```

## Probar cada módulo

Con el entorno activado (`source .venv/bin/activate`) y parado en la raíz del repo:

```bash
# Todas las pruebas automatizadas (no necesitan cámara ni pantalla)
pytest -q

# Captura + landmarks en vivo (T1.1.1)
python src/captura/deteccion_mediapipe.py

# Reconocimiento de postura y barrido, con cámara real (T1.2.1 / T1.2.2)
python src/gestos/prueba_posturas.py
python src/gestos/prueba_barrido.py

# Demo de punta a punta del Hito 1: barrido mueve diapositivas de verdad (T1.4.2)
python src/gestos/control_presentacion.py

# Calibrar las 4 esquinas de la proyección (una vez por sala, genera calibracion.json)
python src/calibracion/calibrar_esquinas.py --ancho 1920 --alto 1080 --camara 0

# Puntero calibrado en vivo sobre la proyección (T2.1.3, requiere calibracion.json)
python src/calibracion/puntero_calibrado.py --cam 0

# Filtro One Euro integrado en vivo con postura de puntero y ventana transparente (T2.2.3)
python src/calibracion/integracion_filtro_vivo.py

# Evaluación de seguimiento del expositor (RF4) con personas moviéndose al fondo (T3.2.1)
python src/gestos/evaluar_rf4_fondo.py --personas 3 --duracion 14
```

Cada carpeta de `src/` tiene más scripts de prueba (`prueba_*.py`) y su propio README con
el detalle de cada uno, además de evidencia (videos, capturas) en sus subcarpetas
`evidencia/`.

## Estructura del repo

```
src/
  captura/      Captura de video y extracción de landmarks (MediaPipe Tasks)
  gestos/       Reconocimiento de postura, barrido, máquina de estados y seguimiento RF4
  acciones/     Envío de teclas y puntero en ventana transparente
  calibracion/  Calibración de 4 esquinas, homografía y filtro de estabilización
tests/          Pruebas de integración entre módulos
docs/           Manual de usuario, documentación de T3.3.1 y diagrama de bloques
scripts/        (reservado para scripts auxiliares del equipo)
```

Los videos de prueba y modelos pesados no van en este repo: viven fuera, en carpetas
compartidas del equipo (ver la bitácora para los links).

## Equipo

Benjamín Abde · Fernanda Manríquez · Alonso Toro · Juan Pablo Prieto · Paulo Vargas
