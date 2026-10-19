"""
Módulo 2 / Arquitectura: Máquina de Estados Finitos Gestual (FSM)
Controla las transiciones entre REPOSO, MODO PUNTERO y NAVEGACIÓN,
garantizando estabilidad temporal (histéresis / debouncing) para cumplir RNF3.
"""

from typing import Optional, Tuple, Callable
from .gesture_recognizer import GestureResult


class GestureStateMachine:
    """
    Máquina de estados finitos que gobierna la interacción del expositor.
    Estados posibles: 'REPOSO', 'PUNTERO', 'NAVEGACION'
    """

    def __init__(
        self,
        pointer_enter_frames: int = 2,
        pointer_exit_frames: int = 3,
        navigation_hold_frames: int = 10,
        on_action: Optional[Callable[[str, Optional[Tuple[float, float]]], None]] = None,
    ):
        """
        :param pointer_enter_frames: Fotogramas continuos requeridos para activar el puntero.
        :param pointer_exit_frames: Fotogramas continuos para desactivar el puntero al bajar la mano.
        :param navigation_hold_frames: Fotogramas durante los que se mantiene visible el estado NAVEGACION tras un swipe.
        :param on_action: Callback que recibe (nombre_accion, parametros_opcionales).
        """
        self.current_state: str = "REPOSO"
        self.pointer_enter_frames = pointer_enter_frames
        self.pointer_exit_frames = pointer_exit_frames
        self.navigation_hold_frames = navigation_hold_frames
        self.on_action = on_action

        self._pointer_streak: int = 0
        self._non_pointer_streak: int = 0
        self._nav_hold_counter: int = 0

    def update(self, result: GestureResult) -> str:
        """
        Procesa el resultado del análisis gestual del fotograma actual
        y ejecuta las transiciones y acciones correspondientes.
        """
        # 1. Comprobar si ocurrió un evento dinámico de navegación (Swipe)
        if result.dynamic_gesture == "SWIPE_DERECHO":
            self.current_state = "NAVEGACION"
            self._pointer_streak = 0
            self._non_pointer_streak = 0
            self._nav_hold_counter = self.navigation_hold_frames
            if self.on_action:
                self.on_action("NEXT_SLIDE", None)
            return self.current_state

        elif result.dynamic_gesture == "SWIPE_IZQUIERDO":
            self.current_state = "NAVEGACION"
            self._pointer_streak = 0
            self._non_pointer_streak = 0
            self._nav_hold_counter = self.navigation_hold_frames
            if self.on_action:
                self.on_action("PREV_SLIDE", None)
            return self.current_state

        # 2. Transición y estabilización del Modo Puntero
        if result.posture == "PUNTERO" and result.pointer_tip_px is not None:
            self._pointer_streak += 1
            self._non_pointer_streak = 0
            self._nav_hold_counter = 0

            if self._pointer_streak >= self.pointer_enter_frames:
                self.current_state = "PUNTERO"
                if self.on_action:
                    self.on_action("UPDATE_POINTER", result.pointer_tip_px)

        else:
            self._pointer_streak = 0

            if self.current_state == "NAVEGACION" and self._nav_hold_counter > 0:
                self._nav_hold_counter -= 1
                if self._nav_hold_counter == 0:
                    self.current_state = "REPOSO"
                    if self.on_action:
                        self.on_action("HIDE_POINTER", None)
            else:
                self._non_pointer_streak += 1

                if self._non_pointer_streak >= self.pointer_exit_frames:
                    if self.current_state != "REPOSO":
                        self.current_state = "REPOSO"
                        if self.on_action:
                            self.on_action("HIDE_POINTER", None)

        return self.current_state

    def reset(self):
        """Reinicia la máquina de estados a reposo."""
        self.current_state = "REPOSO"
        self._pointer_streak = 0
        self._non_pointer_streak = 0
        self._nav_hold_counter = 0
        if self.on_action:
            self.on_action("HIDE_POINTER", None)
