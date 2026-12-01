# Manual de instalación y de usuario de AIRE (T3.3.2)

AIRE permite controlar una presentación con gestos de una mano frente a una cámara web:
avanzar y retroceder diapositivas con un barrido lateral y mostrar un puntero láser
virtual con el dedo índice. El sistema responde solo al expositor, aunque haya otras
personas moviéndose en la escena.

El programa principal es `src/aire.py` (T3.3.1).

---

## Parte 1 · Instalación

### 1.1 Requisitos

| Elemento | Detalle |
|---|---|
| Sistema | Linux (probado en Ubuntu con Wayland) o Windows 10/11 |
| Python | 3.12 (la versión con que se desarrolló y probó el proyecto) |
| Gestor de entornos | [`uv`](https://docs.astral.sh/uv/) |
| Cámara | Cámara web común; se recomienda 1280×720 |
| Hardware | No necesita GPU. En un notebook con CPU reciente procesa unos 10 cuadros por segundo |
| Presentación | LibreOffice Impress, PowerPoint o un PDF a pantalla completa (cualquier programa que avance con las flechas ← →) |

### 1.2 Descargar el código y crear el entorno

```bash
git clone git@github.com:whoampi/AIRE-TEL328.git
cd AIRE-TEL328

uv venv --python 3.12
source .venv/bin/activate          # Windows (PowerShell): .venv\Scripts\Activate.ps1

uv pip install -r requirements.txt
```

`requirements.txt` instala: `mediapipe` (que ya incluye `opencv-contrib-python`),
`numpy`, `PyQt5` (puntero transparente), `evdev` (teclas en Linux), `pynput`
(teclas en Windows y respaldo) y `pytest`.

> **No instales `opencv-python`.** MediaPipe ya trae `opencv-contrib-python` y tener los
> dos paquetes de OpenCV a la vez rompe la importación de `cv2`.

### 1.3 Descargar los modelos de MediaPipe

AIRE usa dos modelos que **no** se descargan solos. Deben quedar en `src/captura/`:

```bash
# Landmarks de la mano (~8 MB)
curl -L -o src/captura/hand_landmarker.task \
  https://storage.googleapis.com/mediapipe-models/hand_landmarker/hand_landmarker/float16/latest/hand_landmarker.task

# Pose del cuerpo, usada para identificar y seguir al expositor (~9 MB)
curl -L -o src/captura/pose_landmarker_full.task \
  https://storage.googleapis.com/mediapipe-models/pose_landmarker/pose_landmarker_full/float16/latest/pose_landmarker_full.task
```

En Windows, `curl.exe` viene incluido desde Windows 10: escribe cada comando en una sola
línea, sin la `\` final, y usa `curl.exe` en vez de `curl` en PowerShell.

### 1.4 Permisos para enviar teclas (solo Linux, una vez)

AIRE envía las flechas con `python-evdev` (UInput), que funciona tanto en Xorg como en
Wayland. Necesita acceso a `/dev/uinput`:

```bash
sudo apt install build-essential libxcb-xinerama0
sudo groupadd -f uinput
sudo usermod -aG uinput $USER
echo 'KERNEL=="uinput", GROUP="uinput", MODE="0660", OPTIONS+="static_node=uinput"' \
  | sudo tee /etc/udev/rules.d/99-uinput.rules
sudo udevadm control --reload-rules && sudo udevadm trigger
```

Cierra sesión y vuelve a entrar. Comprueba con `id -nG` que aparece `uinput`.
`libxcb-xinerama0` la necesita la ventana transparente del puntero (PyQt5).

En Windows no hace falta este paso: las teclas se envían con `pynput`.

### 1.5 Verificar la instalación

```bash
pytest -q
```

Las pruebas no usan cámara, no abren ventanas y no presionan teclas reales.
En un equipo sin pantalla (por ejemplo, por SSH) usa `QT_QPA_PLATFORM=offscreen pytest -q`.

---

## Parte 2 · Uso

Todos los comandos se ejecutan desde la raíz del repositorio con el entorno activado.

### 2.1 Preparar el montaje

1. Ubica la cámara de frente al expositor y de modo que **vea la proyección completa**
   (o el área de la pantalla donde se quiere apuntar).
2. Fija la cámara: si se mueve después de calibrar, hay que calibrar de nuevo.
3. Asegura buena iluminación sobre el expositor. Con poca luz la detección de la mano
   pierde estabilidad.
4. Conecta el proyector como **pantalla principal**: AIRE dibuja el puntero en la
   pantalla principal y usa su resolución. Funciona en modo **espejo** o en modo
   **unir**; en modo unir, en Configuración → Pantallas elige el proyector como
   pantalla principal (`xrandr | grep primary` debe mostrar el proyector).
5. Si hay más de una cámara (por ejemplo, la integrada y una USB), busca su índice con
   `v4l2-ctl --list-devices` o probando `--cam 0`, `--cam 1`, `--cam 2`. Usa **siempre
   la misma cámara** para calibrar y para usar AIRE.

### 2.2 Prueba sin controlar el escritorio (recomendada la primera vez)

```bash
python src/aire.py --cam 0 --prueba
```

Abre una ventana con la imagen de la cámara, el estado del seguimiento, la postura y la
última acción, pero **no envía teclas ni dibuja el puntero** sobre el escritorio. Sirve
para practicar los gestos. Si la cámara no abre, prueba `--cam 1`.

### 2.3 Calibrar la proyección (una vez por sala)

```bash
python src/aire.py --cam 0 --calibrar
```

1. Se abre la ventana de calibración con la imagen de la cámara.
2. Haz **clic izquierdo** en las 4 esquinas de la proyección (en cualquier orden; el
   programa las ordena solo). `Z` deshace la última y `R` borra todas.
3. Presiona **S** para guardar (`src/calibracion/calibracion.json`). Espera el mensaje
   `[CALIB] Calibración guardada` en la terminal y recién ahí presiona **Q**. Si cierras
   con Q sin guardar, AIRE sigue usando la calibración anterior.
4. AIRE arranca automáticamente con la calibración nueva.

**Si la cámara no ve la pantalla** (por ejemplo, presentando desde el notebook con la
cámara mirando al expositor), marca en lugar de la proyección un rectángulo al lado del
cuerpo, a la altura del pecho: es la zona donde se moverá la mano y funciona como un
touchpad en el aire. Hazlo de un tercio del ancho de la imagen, más o menos; si es muy
chico, el puntero tiembla más. Con la cámara de frente, el movimiento horizontal del
puntero queda invertido respecto del expositor (la imagen no está en espejo).

#### Calibración automática con marcadores ArUco (T2.1.4 / T2.1.5)

Con la cámara viendo la proyección, el calibrador detecta 4 marcadores y guarda el mismo
`calibracion.json` sin clics:

```bash
# Terminal 1: queda esperando los marcadores (ancho y alto de la pantalla principal)
python src/calibracion/calibrar_aruco.py --camara 2 --ancho 1024 --alto 768
# Terminal 2: muestra los marcadores a pantalla completa en la pantalla principal
python src/calibracion/proyectar_aruco.py
```

`--ancho` y `--alto` deben ser los que AIRE detecta para la pantalla principal:
`python -c "import sys;sys.path.insert(0,'src/acciones');from puntero_virtual import detectar_resolucion_pantalla as d;print(*d())"`.
Cuando la terminal 1 diga `Calibración ArUco exitosa`, cierra los marcadores con Esc.
Si no detecta los 4 marcadores, presiona `m` para pasar a la calibración manual.

En Linux con Wayland, `proyectar_aruco.py` puede cerrarse con el error
`Could not load the Qt platform plugin "xcb"`. En ese caso, guarda la misma imagen como
PNG y ábrela a pantalla completa (F11) en la pantalla principal:

```bash
python -c "import sys,cv2;sys.path.insert(0,'src/calibracion');from proyectar_aruco import crear_pantalla;cv2.imwrite('aruco.png',crear_pantalla(1024,768,160,25))"
loupe aruco.png
```

### 2.4 Usar AIRE en una presentación

1. Abre la presentación a **pantalla completa** (F5 en Impress/PowerPoint).
2. En una terminal: `python src/aire.py --cam 0`
3. Vuelve a la presentación con **Alt+Tab**: las flechas llegan a la ventana que
   tiene el foco, no a la terminal.
4. Haz los gestos de la tabla siguiente.

En modo **unir**, LibreOffice Impress muestra la presentación en el proyector y la
consola del presentador en el notebook: haz clic en la consola para que reciba las
flechas. Deja la ventana de AIRE en el notebook (Super+Shift+← la mueve de pantalla).

### 2.5 Gestos

| Paso | Gesto | Qué hace el sistema |
|---|---|---|
| 1 | **Palma abierta sobre la cabeza durante 5 s** | Te identifica como expositor (estado `SIGUIENDO`). Desde ese momento solo responde a tus manos |
| 2 | **Solo el índice extendido** | Postura `PUNTERO`: aparece el láser rojo sobre la proyección y sigue tu dedo. Si el dedo sale de la zona calibrada, el puntero queda en el borde de la pantalla |
| 3 | **Mano abierta quieta un momento** | Postura `MANO_ABIERTA`: activa el modo `NAVEGACION` |
| 4 | **Barrido lateral** con la mano abierta | Hacia la derecha **de la imagen** avanza (→) y hacia la izquierda retrocede (←). Con la cámara de frente al expositor, eso es un barrido hacia **su izquierda** para avanzar |
| — | Mano en reposo o fuera de cuadro | Oculta el puntero y no hace nada |

- Entre dos barridos espera **al menos 1,5 s** y vuelve a mostrar la mano abierta quieta.
- Las direcciones se miden en la imagen original de la cámara (sin espejo).
- Si otra persona pasa o levanta la mano al fondo, el sistema la ignora.

### 2.6 Teclas en la ventana de AIRE

| Tecla | Acción |
|---|---|
| `R` | Reinicia el seguimiento del expositor, el filtro y los gestos (hay que repetir el gesto de inicio) |
| `Q` / `Esc` | Cierra AIRE |
| `Ctrl+C` en la terminal | Cierra AIRE |

### 2.7 Opciones de `src/aire.py`

| Opción | Uso |
|---|---|
| `--cam N` | Índice de la cámara (0, 1, …) |
| `--calibrar` | Abre primero la calibración de 4 esquinas |
| `--calibracion RUTA` | Usa otro archivo JSON de calibración |
| `--prueba` | Modo diagnóstico: sin teclas ni puntero sobre el escritorio |
| `--video RUTA` | Procesa un video grabado (siempre en modo diagnóstico; requiere `--calibracion` hecho sobre ese video) |
| `--sin-ventana` | Sin vista previa (solo con `--prueba` o `--video`) |
| `--max-cuadros N` | Detiene después de N cuadros |
| `--mosaico` | Busca personas pequeñas o lejanas en mosaico mientras no hay expositor identificado (más lento) |
| `--ocultar-fuera` | Oculta el puntero cuando el dedo sale de la zona calibrada (por defecto queda en el borde) |

---

## Parte 3 · Solución de problemas

| Síntoma | Causa probable | Solución |
|---|---|---|
| `No se pudo iniciar la cámara` | Índice equivocado o la cámara la usa otro programa | Probar `--cam 1`; cerrar otras apps de video |
| `La resolución de entrada difiere del JSON` / `distinta resolución` | La cámara entrega otra resolución que la calibrada | Ejecutar con `--calibrar` |
| `La pantalla principal no coincide con el JSON` | Cambió la pantalla o el proyector, o la calibración no se guardó | Ejecutar con `--calibrar` y guardar con **S** antes de cerrar |
| El puntero aparece en el notebook y no en el proyector | El proyector no es la pantalla principal | Configuración → Pantallas → pantalla principal: el proyector |
| El círculo rojo se ve en la ventana de AIRE pero no en el proyector | Ese círculo es solo una referencia; el puntero real puede estar tapado por la presentación | Dar el foco a la consola del presentador (modo unir) o usar la presentación en ventana |
| `proyectar_aruco.py` termina con `Could not load the Qt platform plugin "xcb"` | Choque entre el Qt de OpenCV y el de PyQt5 | Abrir los marcadores como PNG (sección 2.3) |
| Error al abrir `pose_landmarker_full.task` o `hand_landmarker.task` | Falta un modelo | Paso 1.3 |
| El barrido se reconoce pero las diapositivas no cambian | La presentación no tiene el foco, o falta el permiso de `uinput` | Alt+Tab a la presentación; paso 1.4. Si la terminal muestra `AVISO: no se pudo usar UInput`, revisar el grupo |
| No aparece el puntero transparente | Falta `libxcb-xinerama0` o problema con Wayland | Instalarla (paso 1.4); si persiste, entrar con la sesión "Ubuntu en Xorg" |
| El estado nunca llega a `SIGUIENDO` | Poca luz, mano fuera de cuadro o gesto muy corto | Mejorar la luz, alejarse para que se vea el torso y la mano sobre la cabeza, mantener 5 s |
| Se confunden las posturas | Mano muy lejos, de canto o a contraluz | Mostrar la palma de frente a la cámara, acercarse |
| Mensajes `W0000 ... inference_feedback_manager` o `NORM_RECT without IMAGE_DIMENSIONS` | Avisos internos de MediaPipe | Se pueden ignorar |
| `pytest` termina con `Fatal Python error: Aborted` en un equipo sin pantalla | matplotlib intenta usar Qt | `QT_QPA_PLATFORM=offscreen pytest -q` |

---

## Parte 4 · Limitaciones conocidas

- Procesa unos 10 cuadros por segundo en CPU, porque usa dos modelos (pose del cuerpo y
  mano). El puntero tiene algo de retraso y los gestos muy rápidos pueden perderse.
- Con poca luz baja la detección de la mano y del expositor.
- La calibración vale para una posición de cámara y una resolución; si cambian, hay que
  recalibrar.
- El puntero trabaja sobre la pantalla principal.
- El puntero no sigue la dirección en que apunta el brazo: lleva a la pantalla la posición
  de la punta del índice tal como la ve la cámara. Se usa como un mouse: se mira el punto
  rojo y se corrige con la mano.
- El temblor medido con la mano quieta es de unos 5 px (σ, con filtro One Euro) y el
  procesamiento toma unos 34 ms por cuadro (T2.2.2,
  `src/calibracion/evidencia/T2_2_2/README.md`).
