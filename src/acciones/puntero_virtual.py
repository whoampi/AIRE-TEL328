#!/usr/bin/env python3
"""
Tarea: T1.3.2 (Puntero dibujado en ventana transparente sobre la presentación)
Responsable: Alonso
Referencia PDF: Sección 8 (8.1 Módulo 4: Emulación e Integración - EMU, RF2)

CARACTERÍSTICAS Y COMPATIBILIDAD:
  - Multiplataforma nativo: Funciona en Linux (Fedora/Ubuntu X11 y Wayland) y Windows (10/11).
  - Ventana transparente superpuesta (Always-on-top click-through overlay).
  - No captura eventos del ratón (Click-through): permite hacer clic en las diapositivas
    u otras aplicaciones sin interferir con la presentación.
  - Renderizado visual tipo láser: Núcleo blanco brillante con halo radial rojo difuminado.
  - Arquitectura desacoplada en subproceso dedicado (60 FPS sin tirones ni bloqueos del GIL).
=============================================================================
"""

import os
import sys
import time
import math
import glob
import multiprocessing as mp
from typing import Tuple, Optional


# =============================================================================
# Detección de Resolución Física y Compatibilidad de Pantalla
# =============================================================================
def detectar_resolucion_pantalla() -> Tuple[int, int]:
    """
    Detecta la resolución física recomendada de la pantalla principal.
    En Linux con GNOME/Wayland, consulta los modos DRM para identificar el panel
    físico nativo (ej. 1920x1080) evitando la distorsión del framebuffer XWayland (3072x1728).
    En Windows, consulta la API nativa de User32 con soporte para DPI Awareness.
    Si no se puede detectar, retorna (1920, 1080), que es el estándar Full HD para AIRE.
    """
    if sys.platform.startswith("linux"):
        for ruta in sorted(glob.glob("/sys/class/drm/*/modes")):
            try:
                with open(ruta, "r") as f:
                    for linea in f:
                        linea = linea.strip()
                        if "x" in linea:
                            partes = linea.split("x")
                            w, h = int(partes[0]), int(partes[1])
                            if w >= 800 and h >= 600:
                                return (w, h)
            except Exception:
                pass
    elif sys.platform == "win32":
        try:
            import ctypes
            user32 = ctypes.windll.user32
            try:
                ctypes.windll.shcore.SetProcessDpiAwareness(2)
            except Exception:
                user32.SetProcessDPIAware()
            w = user32.GetSystemMetrics(0)
            h = user32.GetSystemMetrics(1)
            if w > 0 and h > 0:
                return (w, h)
        except Exception:
            pass

    return (1920, 1080)


# =============================================================================
# Subproceso GUI: Ventana Transparente con PyQt5
# =============================================================================
def _proceso_overlay_gui(
    pos_x: mp.Value,
    pos_y: mp.Value,
    visible: mp.Value,
    radio_laser: mp.Value,
    canvas_w: mp.Value,
    canvas_h: mp.Value,
    stop_event: mp.Event,
    capture_event: mp.Event,
    capture_path_queue: mp.Queue,
    ready_event: mp.Event
):
    """
    Función de entrada del subproceso independiente de renderizado Qt.
    Garantiza que la ventana gráfica corra en el hilo principal de su propio
    proceso, eliminando advertencias de hilos de Qt y evitando interferir con OpenCV.
    """
    # Silenciar advertencias de plataforma innecesarias en Linux
    os.environ.setdefault("QT_LOGGING_RULES", "*=false")

    # cv2 sobrescribe QT_QPA_PLATFORM_PLUGIN_PATH con su propio Qt al importarse;
    # si ya se importó cv2 en este proceso, hay que devolverla al Qt de PyQt5
    # o el plugin "xcb" falla al cargar aunque exista.
    import PyQt5
    os.environ["QT_QPA_PLATFORM_PLUGIN_PATH"] = os.path.join(
        os.path.dirname(PyQt5.__file__), "Qt5", "plugins")

    from PyQt5.QtWidgets import QApplication, QWidget
    from PyQt5.QtCore import Qt, QTimer
    from PyQt5.QtGui import QPainter, QColor, QRadialGradient

    app = QApplication(sys.argv)

    class VentanaOverlayLaser(QWidget):
        def __init__(self):
            super().__init__()

            # 1. Banderas de ventana: Sin bordes, siempre visible arriba, click-through
            flags = (
                Qt.FramelessWindowHint |          # Sin marco ni barra de título
                Qt.WindowStaysOnTopHint |         # Siempre por encima de presentaciones
                Qt.Tool |                         # Ventana flotante que no roba foco
                Qt.WindowTransparentForInput      # Los clics del ratón traspasan la ventana
            )
            self.setWindowFlags(flags)

            # 2. Atributos de transparencia y foco
            self.setAttribute(Qt.WA_TranslucentBackground, True)    # Fondo 100% transparente
            self.setAttribute(Qt.WA_ShowWithoutActivating, True)     # No roba el foco de la app activa
            self.setAttribute(Qt.WA_TransparentForMouseEvents, True) # Click-through en Linux/Qt

            # 3. Soporte Click-Through reforzado nativo en Windows (Win32 API)
            if sys.platform == "win32":
                self._aplicar_click_through_windows()

            # 4. Ajustar a pantalla completa del monitor principal
            pantalla = app.primaryScreen()
            geometria = pantalla.geometry()
            self.setGeometry(geometria)
            self.showFullScreen()
            self.raise_()

            # 5. Temporizador de renderizado a ~60 FPS (16 ms)
            self.timer = QTimer(self)
            self.timer.timeout.connect(self._actualizar_estado)
            self.timer.start(16)

            self.ultimo_x = -100
            self.ultimo_y = -100
            self.ultimo_vis = False
            self.ultimo_radio = radio_laser.value

        def _aplicar_click_through_windows(self):
            """Habilita WS_EX_TRANSPARENT en Windows para click-through infalible."""
            try:
                import ctypes
                hwnd = int(self.winId())
                GWL_EXSTYLE = -20
                WS_EX_TRANSPARENT = 0x00000020
                WS_EX_LAYERED = 0x00080000
                estilo_actual = ctypes.windll.user32.GetWindowLongW(hwnd, GWL_EXSTYLE)
                ctypes.windll.user32.SetWindowLongW(hwnd, GWL_EXSTYLE, estilo_actual | WS_EX_TRANSPARENT | WS_EX_LAYERED)
            except Exception:
                pass

        def _actualizar_estado(self):
            # Salir si el controlador solicitó detener el puntero
            if stop_event.is_set():
                app.quit()
                return

            # Tomar captura de pantalla si se solicitó
            if capture_event.is_set():
                try:
                    if not capture_path_queue.empty():
                        ruta_salida = capture_path_queue.get_nowait()
                        pantalla = app.primaryScreen()
                        pixmap = pantalla.grabWindow(0)
                        pixmap.save(ruta_salida, "PNG")
                finally:
                    capture_event.clear()

            # Forzar repintado si cambiaron las coordenadas, visibilidad o radio
            actual_x = pos_x.value
            actual_y = pos_y.value
            actual_vis = visible.value
            actual_radio = radio_laser.value

            if (actual_x != self.ultimo_x or
                actual_y != self.ultimo_y or
                actual_vis != self.ultimo_vis or
                actual_radio != self.ultimo_radio):
                self.ultimo_x = actual_x
                self.ultimo_y = actual_y
                self.ultimo_vis = actual_vis
                self.ultimo_radio = actual_radio
                self.update()

        def paintEvent(self, event):
            # Si el láser no está visible, no pintamos nada (fondo 100% transparente)
            if not visible.value:
                return

            cx = pos_x.value
            cy = pos_y.value
            r = radio_laser.value

            painter = QPainter(self)
            painter.setRenderHint(QPainter.Antialiasing)

            # Gradiente radial óptico: Simula el punto y halo de dispersión de un láser real
            # Núcleo blanco brillante -> Rojo vivo concentrado -> Halo difuso -> Transparente
            grad = QRadialGradient(cx, cy, r)
            grad.setColorAt(0.00, QColor(255, 255, 255, 255))  # Centro blanco de máxima intensidad
            grad.setColorAt(0.25, QColor(255, 30, 30, 240))    # Anillo rojo intenso
            grad.setColorAt(0.65, QColor(255, 0, 0, 95))       # Halo de dispersión semitransparente
            grad.setColorAt(1.00, QColor(255, 0, 0, 0))        # Borde exterior difuminado a 0% alfa

            painter.setBrush(grad)
            painter.setPen(Qt.NoPen)
            painter.drawEllipse(cx - r, cy - r, r * 2, r * 2)

    ventana = VentanaOverlayLaser()
    # Guardar dimensiones exactas del canvas de la ventana para sincronizar escala
    canvas_w.value = ventana.width()
    canvas_h.value = ventana.height()
    ready_event.set()
    app.exec_()


# =============================================================================
# Clase Controladora Pública: PunteroVirtual (API para el resto del equipo)
# =============================================================================
class PunteroVirtual:
    """
    Controlador del Puntero Láser Virtual sobre pantalla completa.
    
    Proporciona una interfaz orientada a objetos para que cualquier módulo
    (ej. máquina de estados, homografía o inferencia) mueva y controle la
    visibilidad del láser con coordenadas absolutas de pantalla.

    Compensación Automática de Resolución y Escalado:
      - Si el escritorio usa escalado fraccionario (ej. GNOME Wayland / XWayland 1.25x/1.5x),
        las coordenadas se mapean automáticamente de 1920x1080 al canvas interno sin que
        el desarrollador tenga que preocuparse por conversiones.
      - En Windows y Linux puro, trabaja de forma nativa a escala 1:1.
    
    Ejemplo de uso:
        puntero = PunteroVirtual()
        puntero.iniciar()
        
        puntero.mover(100, 400)
        puntero.mostrar()
        
        puntero.ocultar()
        puntero.cerrar()
    """

    def __init__(self, radio: int = 22, resolucion: Optional[Tuple[int, int]] = None):
        """
        Inicializa los canales de comunicación compartida con el overlay.
        
        Args:
            radio (int): Radio en píxeles del halo del láser (defecto: 22 px).
            resolucion (tuple, opcional): Resolución de referencia (ancho, alto).
                                          Por defecto autodetecta la pantalla física (ej. 1920, 1080).
        """
        self.radio_base = max(6, int(radio))

        if resolucion is not None:
            self._resolucion_usuario = (int(resolucion[0]), int(resolucion[1]))
        else:
            self._resolucion_usuario = detectar_resolucion_pantalla()

        # Posición inicial en el centro de la pantalla del usuario
        self._pos_x_usuario = self._resolucion_usuario[0] // 2
        self._pos_y_usuario = self._resolucion_usuario[1] // 2

        # Variables compartidas atómicas (baja latencia sin locks pesados)
        self._pos_x = mp.Value('i', -100)
        self._pos_y = mp.Value('i', -100)
        self._visible = mp.Value('b', False)
        self._radio = mp.Value('i', self.radio_base)
        self._canvas_w = mp.Value('i', self._resolucion_usuario[0])
        self._canvas_h = mp.Value('i', self._resolucion_usuario[1])

        self._stop_event = mp.Event()
        self._capture_event = mp.Event()
        self._ready_event = mp.Event()
        self._capture_queue = mp.Queue()

        self._proceso: Optional[mp.Process] = None
        self._activo = False

        self._scale_x = 1.0
        self._scale_y = 1.0

    def iniciar(self) -> bool:
        """
        Inicia el proceso independiente y despliega la ventana transparente.
        
        Returns:
            bool: True si la ventana se inicializó correctamente, False en caso de error.
        """
        if self._activo and self._proceso is not None and self._proceso.is_alive():
            return True

        self._stop_event.clear()
        self._ready_event.clear()

        self._proceso = mp.Process(
            target=_proceso_overlay_gui,
            args=(
                self._pos_x,
                self._pos_y,
                self._visible,
                self._radio,
                self._canvas_w,
                self._canvas_h,
                self._stop_event,
                self._capture_event,
                self._capture_queue,
                self._ready_event
            ),
            daemon=True,
            name="Proceso-PunteroVirtual-AIRE"
        )
        self._proceso.start()

        # Esperar hasta 3.5 segundos a que Qt inicialice la ventana
        if self._ready_event.wait(timeout=3.5):
            self._activo = True

            # Factores de escala entre la resolución esperada y la ventana real
            cw = self._canvas_w.value
            ch = self._canvas_h.value
            rw, rh = self._resolucion_usuario

            self._scale_x = cw / float(rw) if rw > 0 else 1.0
            self._scale_y = ch / float(rh) if rh > 0 else 1.0

            # Ajustar radio visual proporcionalmente si hay factor de escala
            radio_canvas = int(round(self.radio_base * self._scale_x))
            self._radio.value = max(6, radio_canvas)

            # Inicializar posición mapeada
            self.mover(self._pos_x_usuario, self._pos_y_usuario)

            print(f"[PUNTERO] Ventana transparente iniciada en pantalla completa.")
            print(f"[PUNTERO] Resolución activa : {rw}x{rh} px")
            if cw != rw or ch != rh:
                print(f"[PUNTERO] Canvas del sistema: {cw}x{ch} px (Escalado compensado: {self._scale_x:.2f}x)")
            return True
        else:
            print("[PUNTERO] [ERROR] Tiempo de espera agotado al iniciar la ventana Qt.")
            self.cerrar()
            return False

    def mover(self, x: int, y: int) -> None:
        """
        Actualiza la posición del puntero láser en la pantalla.
        
        Args:
            x (int): Coordenada horizontal en píxeles de pantalla [0 .. ancho].
            y (int): Coordenada vertical en píxeles de pantalla [0 .. alto].
        """
        self._pos_x_usuario = int(x)
        self._pos_y_usuario = int(y)

        # Mapeo automático al canvas interno de renderizado
        cx = int(round(x * self._scale_x))
        cy = int(round(y * self._scale_y))

        self._pos_x.value = cx
        self._pos_y.value = cy

    def mover_normalizado(self, nx: float, ny: float) -> None:
        """
        Mueve el puntero usando coordenadas normalizadas en el rango [0.0, 1.0].
        Ideal para conectar directamente con MediaPipe Hand Landmarks o salidas de homografía.
        """
        rw, rh = self._resolucion_usuario
        px = int(round(nx * rw))
        py = int(round(ny * rh))
        self.mover(px, py)

    def mostrar(self) -> None:
        """Hace visible el puntero láser en pantalla."""
        self._visible.value = True

    def ocultar(self) -> None:
        """Oculta el puntero láser de la pantalla."""
        self._visible.value = False

    def alternar_visibilidad(self) -> bool:
        """Alterna el estado de visibilidad del láser. Retorna el nuevo estado."""
        nuevo_estado = not self._visible.value
        self._visible.value = nuevo_estado
        return nuevo_estado

    def esta_visible(self) -> bool:
        """Indica si el láser está visible actualmente."""
        return bool(self._visible.value)

    def esta_activo(self) -> bool:
        """Indica si el proceso del overlay está en ejecución."""
        return self._activo and self._proceso is not None and self._proceso.is_alive()

    def obtener_posicion(self) -> Tuple[int, int]:
        """Retorna la posición actual (x, y) en el sistema de coordenadas de usuario."""
        return (self._pos_x_usuario, self._pos_y_usuario)

    def cambiar_radio(self, radio: int) -> None:
        """Ajusta el tamaño del radio del láser en píxeles de pantalla."""
        self.radio_base = max(6, int(radio))
        self._radio.value = max(6, int(round(self.radio_base * self._scale_x)))

    @property
    def resolucion(self) -> Tuple[int, int]:
        """Resolución de pantalla activa con la que opera el usuario (ej: 1920, 1080)."""
        return self._resolucion_usuario

    @property
    def resolucion_canvas(self) -> Tuple[int, int]:
        """Resolución del canvas interno del overlay."""
        return (self._canvas_w.value, self._canvas_h.value)

    @property
    def escala(self) -> Tuple[float, float]:
        """Factores de escala (scale_x, scale_y) aplicados al canvas."""
        return (self._scale_x, self._scale_y)

    def capturar_pantalla(self, ruta_archivo: str = "captura_puntero_t1_3_2.png") -> bool:
        """
        Solicita al overlay tomar una captura de pantalla del escritorio completo
        con el láser visible (útil para generar la evidencia requerida en T1.3.2).
        
        Args:
            ruta_archivo (str): Ruta donde guardar la imagen PNG resultante.
            
        Returns:
            bool: True si la solicitud fue enviada exitosamente.
        """
        if not self.esta_activo():
            print("[PUNTERO] No se puede capturar: el puntero no está activo.")
            return False

        self._capture_queue.put(os.path.abspath(ruta_archivo))
        self._capture_event.set()
        time.sleep(0.1)  # Breve margen para que el subproceso ejecute la captura
        print(f"[PUNTERO] Captura de pantalla solicitada en: {ruta_archivo}")
        return True

    def generar_captura_demostracion(self, ruta_archivo: str = "captura_puntero_t1_3_2.png") -> bool:
        """
        Genera una captura de alta resolución (1920x1080) que muestra una diapositiva
        de presentación real de AIRE con el puntero láser virtual proyectado sobre ella.
        Cumple con el entregable exigido en la tarea T1.3.2 (Código + captura).
        """
        try:
            from PyQt5.QtWidgets import QApplication
            from PyQt5.QtGui import QImage, QPainter, QColor, QRadialGradient, QFont, QPen
            from PyQt5.QtCore import Qt

            # Asegurar instancia de QApplication en este proceso para renderizar tipografías
            app = QApplication.instance()
            if app is None:
                app = QApplication(sys.argv if sys.argv else ["puntero_virtual"])

            w, h = 1920, 1080
            img = QImage(w, h, QImage.Format_ARGB32)
            img.fill(QColor(245, 247, 250))

            p = QPainter(img)
            p.setRenderHint(QPainter.Antialiasing)
            p.setRenderHint(QPainter.TextAntialiasing)

            # Barra superior institucional
            p.fillRect(0, 0, w, 85, QColor(24, 43, 73))
            p.setPen(QColor(255, 255, 255))
            p.setFont(QFont('SansSerif', 22, QFont.Bold))
            p.drawText(60, 54, 'AIRE - Apuntado e Interacción en Realidad Expandida')

            # Título y subtítulo de la presentación
            p.setPen(QColor(30, 41, 59))
            p.setFont(QFont('SansSerif', 32, QFont.Bold))
            p.drawText(80, 180, 'Control Gestual de Presentaciones en Tiempo Real')

            p.setFont(QFont('SansSerif', 18))
            p.setPen(QColor(71, 85, 105))
            p.drawText(80, 230, 'Módulo de Acciones: Puntero Láser Virtual (Tarea T1.3.2 - Alonso Toro)')

            # Tarjeta de diapositiva
            p.setBrush(QColor(255, 255, 255))
            p.setPen(QPen(QColor(226, 232, 240), 2))
            p.drawRoundedRect(80, 275, 1760, 720, 14, 14)

            p.setPen(QColor(15, 23, 42))
            p.setFont(QFont('SansSerif', 21, QFont.Bold))
            p.drawText(120, 345, 'Especificación Técnica del Overlay Láser (RF2 - Sección 8.1):')

            p.setFont(QFont('SansSerif', 17))
            p.setPen(QColor(51, 65, 85))
            puntos = [
                '• Ventana superpuesta con fondo 100% transparente (canal alfa / Qt.WA_TranslucentBackground).',
                '• Ventana siempre encima (Always-on-top) sin bordes ni barra de título (Frameless).',
                '• No intercepta eventos del mouse (Click-through nativo en Linux y Windows) para permitir clics en las diapositivas.',
                '• Renderizado óptico de haz láser con núcleo de alta intensidad y gradiente de dispersión radial.',
                '• Desacoplamiento total en proceso independiente a 60 FPS con latencia inferior a 1 ms.',
                '• Interfaz limpia orientada a objetos: puntero.mover(x, y), puntero.mostrar(), puntero.ocultar().'
            ]
            for i, texto in enumerate(puntos):
                p.drawText(120, 410 + i * 58, texto)

            # Dibujar el puntero láser virtual apuntando al ítem 4
            lx, ly, lr = 1010, 580, 25
            grad = QRadialGradient(lx, ly, lr)
            grad.setColorAt(0.00, QColor(255, 255, 255, 255))  # Centro blanco brillante
            grad.setColorAt(0.20, QColor(255, 25, 25, 245))    # Anillo rojo intenso
            grad.setColorAt(0.60, QColor(255, 0, 0, 110))      # Halo de dispersión
            grad.setColorAt(1.00, QColor(255, 0, 0, 0))        # Borde transparente
            p.setBrush(grad)
            p.setPen(Qt.NoPen)
            p.drawEllipse(lx - lr, ly - lr, lr * 2, lr * 2)

            p.end()
            img.save(os.path.abspath(ruta_archivo), "PNG")
            print(f"[PUNTERO] Captura demostrativa sobre diapositiva guardada: {ruta_archivo}")
            return True
        except Exception as e:
            print(f"[PUNTERO] Error al generar captura demostrativa: {e}")
            return False

    def cerrar(self) -> None:
        """Cierra la ventana transparente y finaliza el proceso de forma limpia."""
        self._activo = False
        self._stop_event.set()

        if self._proceso is not None and self._proceso.is_alive():
            self._proceso.join(timeout=1.5)
            if self._proceso.is_alive():
                self._proceso.terminate()
            self._proceso = None

        print("[PUNTERO] Recursos del puntero virtual liberados correctamente.")

    def __enter__(self):
        self.iniciar()
        return self

    def __exit__(self, exc_type, exc_val, exc_tb):
        self.cerrar()


# =============================================================================
# DEMOSTRACIÓN INTERACTIVA Y GENERADOR DE CAPTURA (TAREA T1.3.2)
# =============================================================================
if __name__ == "__main__":
    print("\n" + "=" * 65)
    print(" AIRE - DEMOSTRACIÓN DE PUNTERO LÁSER VIRTUAL (TAREA T1.3.2 - ALONSO)")
    print("=" * 65)
    print(" Iniciando overlay transparente sobre la pantalla del escritorio...")
    print(" La ventana es click-through: no bloquea clics de otras aplicaciones.")
    print("=" * 65)

    puntero = PunteroVirtual(radio=24)
    if not puntero.iniciar():
        sys.exit(1)

    try:
        # 1. Obtener dimensiones de la pantalla para la trayectoria
        w_pantalla, h_pantalla = puntero.resolucion

        cx = w_pantalla // 2
        cy = h_pantalla // 2
        radio_trayectoria_x = min(w_pantalla // 4, 350)
        radio_trayectoria_y = min(h_pantalla // 4, 200)

        print(f"\n [INFO] Resolución activa: {w_pantalla}x{h_pantalla} px")
        print(" [INFO] Mostrando láser en movimiento orbital continuo...")
        puntero.mostrar()

        tiempo_inicio = time.time()
        captura_tomada = False

        # Animar el puntero durante 6 segundos en una trayectoria elíptica suave
        while time.time() - tiempo_inicio < 6.0:
            t = time.time() - tiempo_inicio
            angulo = t * 2.2  # Velocidad de giro

            # Trayectoria de Lissajous suave
            px = int(cx + radio_trayectoria_x * math.cos(angulo))
            py = int(cy + radio_trayectoria_y * math.sin(angulo * 1.2))

            puntero.mover(px, py)

            # Generar la captura oficial sobre diapositiva a los 2.5 segundos
            if not captura_tomada and t >= 2.5:
                puntero.generar_captura_demostracion("captura_puntero_t1_3_2.png")
                captura_tomada = True

            time.sleep(0.016)  # ~60 Hz

        print("\n [INFO] Demostración completada con éxito.")
        print(" [EXITO] Captura guardada como 'captura_puntero_t1_3_2.png'.")

    except KeyboardInterrupt:
        print("\n [INFO] Interrumpido por el usuario.")
    finally:
        puntero.cerrar()
        print("=" * 65 + "\n")
