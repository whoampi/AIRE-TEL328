# AIRE: Apuntado e Interacción en Realidad Expandida (TEL328 - PDI)

Sistema de interacción gestual sin contacto basado en visión por computador para el control fluido y profesional de presentaciones digitales (PowerPoint, PDF, Google Slides, Keynote), utilizando una cámara web convencional.

---

## 🚀 Arquitectura del Sistema

El proyecto implementa una arquitectura modular desacoplada de 4 capas:

1. **Módulo 1: Captura y Adquisición de Video (`CAP` - `src/captura/`)**
   - Hilo independiente en segundo plano (`CameraCapture`) para adquisición a 30 FPS sin bloquear la UI ni acumular latencia de buffer.
   - Conversión de color BGR a RGB y estandarización de resolución matricial.

2. **Módulo 2: Detección y Reconocimiento de Gestos (`GES` - `src/gestos/`)**
   - Inferencia en tiempo real de los 21 puntos anatómicos con **MediaPipe Hands**.
   - **Aislamiento del expositor (RF4):** Algoritmo de filtrado espacial y seguimiento de centroide para suprimir manos secundarias y personas en el fondo.
   - **Clasificador geométrico:**
     - `MODO_PUNTERO`: Dedo índice extendido con falanges de los demás dedos contraídas.
     - `MANO_ABIERTA`: Todos los dedos extendidos.
     - `REPOSO`: Puño cerrado o mano baja.
   - **Cinemática de barrido:** Detección de barrido horizontal (*Swipe Izquierdo / Derecho*) mediante buffer de inercia ($dx/dt$) con enfriamiento (*cooldown* de 800 ms).
   - **Máquina de estados finitos (`GestureStateMachine`):** Histéresis y debouncing para eliminar parpadeo (*flicker*).

3. **Módulo 3: Calibración y Filtrado Espacio-Temporal (`EST` - `src/calibracion/`)**
   - **Homografía 2D (`HomographyCalibrator`):** Cálculo de la matriz proyectiva $3\times3$ ($H$) entre los 4 puntos de la cámara y los vértices de la pantalla proyectada mediante transformación lineal directa (DLT / `cv2.getPerspectiveTransform`).
   - **One Euro Filter (`Point2DOneEuroFilter`):** Filtro adaptativo de baja latencia que cumple el requisito **RNF2** (oscilación $< \pm 5\text{ px}$ en reposo sin latencia perceptible en movimiento rápido).
   - Persistencia automática de calibración en `calibracion.json`.

4. **Módulo 4: Emulación e Integración con el Sistema Operativo (`EMU` - `src/acciones/`)**
   - **Inyección de eventos (`KeyboardEmulator`):** Teclas `Right` / `Left` a nivel de SO con `pynput` y *cooldown* de 800 ms sin robar el foco de la ventana activa.
   - **Laser Overlay (`LaserOverlay`):** Capa gráfica transparente `always-on-top` y `click-through` con PyQt5, renderizando un haz láser rojo con dispersión radial y halo de brillo en pantalla completa.

---

## 📦 Instalación

Requisitos: Python 3.10 o superior (compatible con Python 3.12).

```bash
# Instalar dependencias requeridas
pip install -r requirements.txt
```

---

## 🖥️ Ejecución del Sistema

### 1. Aplicación Principal con Interfaz Gráfica (GUI)
Lanza la interfaz de usuario de Calibración y Control (según la Figura 5 del documento de diseño):

```bash
python main.py
```

*Opcional:* Si cuentas con múltiples cámaras o deseas probar un video pregrabado:
```bash
python main.py --source 1           # Cámara secundaria
python main.py --source video.mp4   # Video de prueba
```

### 2. Flujo de Uso en Presentación
1. **Activar cámara:** La vista previa mostrará el video en vivo con el tracking de MediaPipe.
2. **Calibrar Proyección (4 clics):** Haz clic sobre el video en las 4 esquinas del área de proyección:
   - Punto 1: Superior Izquierda
   - Punto 2: Superior Derecha
   - Punto 3: Inferior Derecha
   - Punto 4: Inferior Izquierda
3. **Guardar calibración:** Haz clic en *Guardar calibración actual* (se guardará en `calibracion.json` para no tener que repetir el proceso).
4. **Iniciar control:** Presiona *Iniciar control gestual*. Abre tu presentación en pantalla completa y controla las diapositivas y el láser con la mano.

---

## 🧪 Pruebas Automatizadas

El proyecto cuenta con una suite completa de pruebas unitarias con `pytest` que valida todos los algoritmos sin necesidad de tener una cámara conectada:

```bash
python -m pytest -v
```

---

## 📊 Scripts de Evaluación y Entregables

- **Benchmark del Filtro One Euro (RNF2):**
  ```bash
  python scripts/benchmark_filter.py
  ```
  *Genera métricas de temblor y el gráfico de validación en `docs/one_euro_benchmark.png`.*

- **Prueba de Homografía Estática (Actividad A2.1):**
  ```bash
  python scripts/test_homography_static.py
  ```
  *Genera la evidencia visual del cálculo de la matriz $H$ en `docs/homografia_prueba_estatica.png`.*

- **Diagnóstico Rápido de Cámara y Landmarks (T1.1.1):**
  ```bash
  python scripts/test_camera_stream.py
  ```
