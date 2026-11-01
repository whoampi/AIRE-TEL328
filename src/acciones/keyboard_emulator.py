"""
Módulo 4: Emulación e Integración con el SO (EMU)
Inyección de eventos de teclado a nivel del sistema operativo para control
independiente y universal de presentaciones (PowerPoint, Acrobat, Google Slides).
"""

import os
import time
from typing import Optional, Callable
from pynput.keyboard import Controller, Key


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
        :param keyboard: Controlador de teclado alternativo (por defecto pynput). Útil en pruebas.
        """
        if keyboard is None and os.environ.get("XDG_SESSION_TYPE") == "wayland":
            print("[KeyboardEmulator] AVISO: sesión Wayland. Las teclas no llegan a otras ventanas, "
                  "usar la sesión 'Ubuntu en Xorg'.")
        self.keyboard = keyboard if keyboard is not None else Controller()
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
            self.keyboard.press(Key.right)
            self.keyboard.release(Key.right)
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
            self.keyboard.press(Key.left)
            self.keyboard.release(Key.left)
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
