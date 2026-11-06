# AIRE: Apuntado e Interacción en Realidad Expandida
### Módulo de Acciones: Puntero Láser Virtual en Ventana Transparente
## T(1.3.2): Alonso

El objetivo principal de este módulo es abstraer la complejidad de la ventana gráfica y del sistema operativo (Linux y Windows), entregando una interfaz limpia, fuertemente desacoplada y orientada a objetos (`PunteroVirtual`) para que el resto del equipo pueda proyectar, mover y controlar el puntero láser sobre cualquier diapositiva o presentación en tiempo real, sin bloquear el hilo principal ni interceptar los clics del usuario (*click-through*).

## Módulo 4: Puntero Láser Virtual (`puntero_virtual.py`)

Este módulo aísla completamente las dependencias de ventana y plataforma. Se ejecuta en un subproceso en segundo plano (`multiprocessing.Process`), garantizando que la ventana gráfica corra en su propio ciclo de eventos nativo de Qt sin competir por CPU con los módulos de visión.

### Características Técnicas:
1. **Fondo 100% Transparente:** Utiliza `Qt.WA_TranslucentBackground`, de modo que solo el punto láser y su halo de dispersión son visibles sobre las diapositivas.
2. **Ventana Superpuesta Permanente (*Always-on-top*):** Configurada con `Qt.WindowStaysOnTopHint` y `Qt.FramelessWindowHint` para mantenerse visible sobre cualquier aplicación o presentación en pantalla completa.
3. **Traspaso de Clics del Ratón (*Click-Through* Multiplataforma):**
   * **Linux:** Habilitado mediante `Qt.WindowTransparentForInput` y `Qt.WA_TransparentForMouseEvents`.
   * **Windows:** Reforzado a nivel de sistema mediante llamadas directas a la API Win32 (`SetWindowLongW` con `WS_EX_TRANSPARENT | WS_EX_LAYERED`), permitiendo que el usuario haga clic en enlaces o avance diapositivas sin interferencias.
4. **Renderizado Óptico Realista:** Gradiente radial con núcleo central blanco brillante y halo de dispersión difuminado en rojo vivo.

### Métodos y Atributos de `PunteroVirtual`:

Cada vez que se instancia el puntero mediante `puntero = PunteroVirtual()`, se dispone de la siguiente interfaz orientada a objetos:

| Atributo / Método | Tipo / Firma | Descripción |
| :--- | :--- | :--- |
| **`puntero.iniciar()`** | `() -> bool` | Inicia el subproceso independiente y despliega la ventana transparente. |
| **`puntero.mover(x, y)`** | `(int, int) -> None` | Mueve el láser a las coordenadas en píxeles de pantalla (ej: `100, 400`). |
| **`puntero.mover_normalizado(nx, ny)`** | `(float, float) -> None` | Mueve el láser con coordenadas relativas entre `0.0` y `1.0` (ideal para MediaPipe). |
| **`puntero.mostrar()`** | `() -> None` | Hace visible el punto láser en pantalla. |
| **`puntero.ocultar()`** | `() -> None` | Oculta el láser (cuando el usuario baja la mano o entra en postura de reposo). |
| **`puntero.alternar_visibilidad()`** | `() -> bool` | Alterna entre visible e invisible. Retorna el nuevo estado booleano. |
| **`puntero.obtener_posicion()`** | `() -> Tuple[int, int]` | Retorna la posición actual `(x, y)` en el espacio de coordenadas del usuario. |
| **`puntero.cambiar_radio(radio)`** | `(int) -> None` | Modifica dinámicamente el tamaño del halo del láser en píxeles. |
| **`puntero.resolucion`** | `Tuple[int, int]` | Retorna la resolución física activa de pantalla (ej: `(1920, 1080)`). |
| **`puntero.resolucion_canvas`** | `Tuple[int, int]` | Retorna la resolución interna del canvas Qt (ej: `(3072, 1728)` en Wayland). |
| **`puntero.escala`** | `Tuple[float, float]` | Factores de escala aplicados automáticamente para compensar el escritorio. |
| **`puntero.esta_visible()`** | `() -> bool` | Indica si el láser está encendido actualmente en pantalla. |
| **`puntero.esta_activo()`** | `() -> bool` | Indica si el subproceso de la GUI está vivo y en ejecución. |
| **`puntero.generar_captura_demostracion(ruta)`** | `(str) -> bool` | Genera una captura de alta resolución sobre diapositiva (entregable oficial T1.3.2). |
| **`puntero.cerrar()`** | `() -> None` | Cierra la ventana y finaliza el proceso de forma limpia liberando recursos. |

---

## Detección Automática de Pantalla y Escalado

Para evitar que los desarrolladores o usuarios tengan que ingresar manualmente las dimensiones de sus pantallas, el módulo incorpora **detección física automática de hardware** (`detectar_resolucion_pantalla`):

* **En Linux (Fedora / GNOME Wayland):** En entornos con escalado fraccionario (ej. 125%), XWayland proyecta un canvas virtual inflado de `3072x1728` sobre monitores de `1920x1080`. El módulo consulta directamente los modos del monitor en el Kernel de Linux (`/sys/class/drm/*/modes`), detecta los `1920x1080` reales y aplica automáticamente una compensación de escala ($1.60\times$).
* **En Windows (10 / 11):** Consulta nativamente la API de Windows (`User32` con soporte para DPI Awareness), adaptándose automáticamente tanto a laptops estándar de `1366x768` como a monitores 2K/4K.

> **Resultado:** Cualquier módulo del proyecto puede enviar simplemente `puntero.mover(100, 400)` o `puntero.mover(960, 540)` y el puntero aparecerá en el píxel físico exacto en cualquier computador.

---

## ¿Cómo usar este módulo para el resto del proyecto?

La API expuesta está pensada para implementarse con muy pocas líneas de código. A continuación, un ejemplo de cómo consumir los datos para integrarlos con la lógica de clasificación de posturas o la matriz de homografía:

```python
from src.acciones.puntero_virtual import PunteroVirtual

# 1. Iniciar puntero (autodetecta la resolución de pantalla del usuario)
puntero = PunteroVirtual(radio=22)
puntero.iniciar()

# 2. Control dentro del bucle principal de la aplicación:
while True:
    # Ejemplo de integración con la Máquina de Estados:
    if estado_actual == "MODO_PUNTERO":
        # Opción A: Mover mediante píxeles de pantalla (ej: calculados por homografía)
        puntero.mover(x=coord_pantalla_x, y=coord_pantalla_y)
        
        # Opción B: Mover directo con coordenadas normalizadas [0.0 - 1.0] de MediaPipe
        # puntero.mover_normalizado(nx=dedo.x_norm, ny=dedo.y_norm)
        
        puntero.mostrar()
    else:
        # Si la mano entra en puño cerrado o reposo, apagar el puntero
        puntero.ocultar()

# 3. Al terminar la aplicación, liberar memoria de forma limpia
puntero.cerrar()
```

---

## Ejecución de Prueba Interactiva por Consola (`prueba_consola.py`)

Para validar el funcionamiento del módulo y generar la evidencia solicitada de la tarea T1.3.2, se utiliza la herramienta interactiva por terminal:

```bash
python3 src/acciones/prueba_consola.py
```

Permite ingresar coordenadas en tiempo real para verificar el posicionamiento inmediato del puntero sobre la pantalla:

### Comandos interactivos por teclado:
| Comando | Acción |
| :---: | :--- |
| **`<x>, <y>`** | **Mover puntero** inmediatamente a esa coordenada (ej: `100, 400` ó `960, 540`) |
| **`centro`** / **`c`** | **Mover al centro** exacto de la pantalla (ej: `960, 540`) |
| **`esquinas`** | **Recorrer suavemente** las 4 esquinas de tu pantalla física |
| **`norm <nx> <ny>`** | **Mover con coordenadas normalizadas** de `0.0` a `1.0` (ej: `norm 0.5 0.5`) |
| **`mostrar`** / **`ocultar`** | **Activar / Desactivar** el haz láser en pantalla |
| **`radio <px>`** | **Cambiar el tamaño** del haz láser en tiempo real (ej: `radio 32`) |
| **`captura`** | **Generar la captura de evidencia oficial** (`captura_puntero_t1_3_2.png`) |
| **`info`** | **Ver estado**, resolución detectada y coordenadas actuales |
| **`salir`** / **`q`** | **Cerrar** el puntero y liberar la memoria de forma segura |

*(También soporta paso directo de argumentos: `python3 src/acciones/prueba_consola.py 100 400`)*

---

## Evidencia Oficial de Entrega (T1.3.2)

la evidencia se encuentra en la carpeta https://github.com/whoampi/AIRE-TEL328/tree/main/src/acciones/evidencia

---

---

## T1.3.1: Envío de teclas de avance y retroceso

**Responsable:** Juan Pablo Prieto

`keyboard_emulator.py` (`KeyboardEmulator`) envía flecha derecha o izquierda al programa que tenga el foco, con un cooldown de 0.8 s para evitar repeticiones. El método `ejecutar(accion)` recibe directamente lo que entrega la máquina de estados (T1.4.1): `BARRIDO_DERECHA` avanza y `BARRIDO_IZQUIERDA` retrocede.

```python
from keyboard_emulator import KeyboardEmulator
emulador = KeyboardEmulator()
accion = maquina.procesar_evento(evento)
emulador.ejecutar(accion)
```

Envía las teclas con `python-evdev` (UInput) en Linux, que inyecta a nivel de kernel y funciona igual en Xorg y en Wayland sin necesitar ninguna sesión en particular ni un servicio de fondo. En Windows y Mac usa `pynput` directamente. Si falta el paquete o el permiso sobre `/dev/uinput`, cae automáticamente a `pynput` como respaldo (bajo Wayland eso no llega a otras ventanas).

Requisitos en Linux (una sola vez):
```bash
sudo apt install build-essential   # python-evdev compila una extensión en C
uv pip install evdev
sudo groupadd -f uinput
sudo usermod -aG uinput $USER
echo 'KERNEL=="uinput", GROUP="uinput", MODE="0660", OPTIONS+="static_node=uinput"' | sudo tee /etc/udev/rules.d/99-uinput.rules
sudo udevadm control --reload-rules && sudo udevadm trigger
```
Cerrar sesión y volver a entrar para que el grupo `uinput` tome efecto.

Prueba con una presentación abierta en pantalla completa: `python src/acciones/prueba_teclas.py`

Pruebas unitarias (usan un teclado falso): `python -m pytest tests/test_keyboard_emulator.py`
