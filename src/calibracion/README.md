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
