"""
Módulo 4: Emulación e Integración con el SO (EMU)
Inyección de eventos de teclado a nivel del sistema operativo para control
independiente y universal de presentaciones (PowerPoint, Acrobat, Google Slides).
"""

import platform
import time
from typing import Optional, Callable


class _ControladorEvdev:
    """
    Envía las flechas por UInput (python-evdev): inyección a nivel de kernel,
    funciona igual en Xorg y en Wayland y no depende de ningún servicio externo.
    Requiere pertenecer al grupo del dispositivo /dev/uinput (ver README).
    """

    def __init__(self):
        from evdev import UInput, ecodes
        self._ecodes = ecodes
        self._dispositivo = UInput(
            {ecodes.EV_KEY: [ecodes.KEY_RIGHT, ecodes.KEY_LEFT]},
            name="aire-keyboard-emulator",
        )

    def _pulsar(self, codigo: int) -> None:
        self._dispositivo.write(self._ecodes.EV_KEY, codigo, 1)
        self._dispositivo.syn()
        self._dispositivo.write(self._ecodes.EV_KEY, codigo, 0)
        self._dispositivo.syn()

    def tecla_derecha(self) -> None:
        self._pulsar(self._ecodes.KEY_RIGHT)

    def tecla_izquierda(self) -> None:
        self._pulsar(self._ecodes.KEY_LEFT)


class _ControladorPynput:
    """Respaldo multiplataforma con pynput (usado en Windows y Mac, o si falla UInput)."""

    def __init__(self):
        from pynput.keyboard import Controller, Key
        self._controlador = Controller()
        self._Key = Key

    def tecla_derecha(self) -> None:
        self._controlador.press(self._Key.right)
        self._controlador.release(self._Key.right)

    def tecla_izquierda(self) -> None:
        self._controlador.press(self._Key.left)
        self._controlador.release(self._Key.left)


def _crear_controlador_por_defecto():
    """
    En Linux usa UInput (python-evdev): no necesita sesión Xorg ni servicio de fondo.
    Si no está disponible (falta el paquete o el permiso sobre /dev/uinput), cae a pynput.
    En Windows y Mac usa pynput directamente.
    """
    if platform.system() == "Linux":
        try:
            return _ControladorEvdev()
        except Exception as e:
            print(f"[KeyboardEmulator] AVISO: no se pudo usar UInput ({e}), se usa pynput como respaldo.")
    return _ControladorPynput()


class KeyboardEmulator:
    """
    Emula pulsaciones de teclas para avanzar y retroceder diapositivas
    con un periodo de enfriamiento (cooldown) de 800 ms para evitar repeticiones.
    """

    # Acción de la máquina de estados (T1.4.1) -> método que la ejecuta
    ACCIONES = {
        "BARRIDO_DERECHA": "next_slide",
        "BARRIDO_IZQUIERDA": "previous_slide",
    }

    def __init__(self, cooldown_seconds: float = 0.8, on_action_callback: Optional[Callable[[str], None]] = None,
                 keyboard=None):
        """
        :param cooldown_seconds: Tiempo mínimo de espera entre comandos (por defecto 0.8s según especificación).
        :param on_action_callback: Función opcional para notificar a la interfaz de una acción emitida.
        :param keyboard: Controlador de teclado alternativo (por defecto UInput/pynput según la plataforma).
                          Útil en pruebas: debe tener los métodos tecla_derecha() y tecla_izquierda().
        """
        self.keyboard = keyboard if keyboard is not None else _crear_controlador_por_defecto()
        self.cooldown_seconds = cooldown_seconds
        self.last_action_time: float = 0.0
        self.on_action_callback = on_action_callback

    def can_trigger(self) -> bool:
        """Verifica si ha pasado el tiempo de enfriamiento."""
        return (time.time() - self.last_action_time) >= self.cooldown_seconds

    def next_slide(self) -> bool:
        """
        Avanza a la siguiente diapositiva (Right Arrow).
        Retorna True si la acción se ejecutó con éxito.
        """
        if not self.can_trigger():
            return False

        try:
            self.keyboard.tecla_derecha()
            self.last_action_time = time.time()
            if self.on_action_callback:
                self.on_action_callback("NEXT_SLIDE")
            return True
        except Exception as e:
            print(f"[KeyboardEmulator] Error al emitir tecla Siguiente: {e}")
            return False

    def previous_slide(self) -> bool:
        """
        Retrocede a la diapositiva anterior (Left Arrow).
        Retorna True si la acción se ejecutó con éxito.
        """
        if not self.can_trigger():
            return False

        try:
            self.keyboard.tecla_izquierda()
            self.last_action_time = time.time()
            if self.on_action_callback:
                self.on_action_callback("PREV_SLIDE")
            return True
        except Exception as e:
            print(f"[KeyboardEmulator] Error al emitir tecla Anterior: {e}")
            return False

    def ejecutar(self, accion: Optional[str]) -> bool:
        """
        Ejecuta la acción entregada por la máquina de estados (T1.4.1):
        BARRIDO_DERECHA avanza y BARRIDO_IZQUIERDA retrocede. Otras acciones se ignoran.
        """
        if accion is None:
            return False
        metodo = self.ACCIONES.get(accion)
        if metodo is None:
            return False
        return getattr(self, metodo)()
