"""
AIRE - T1.3.1: Prueba de envío de teclas al programa de presentación
Responsable: Juan Pablo Prieto

Simula las acciones que entrega la máquina de estados (T1.4.1) y las envía
como flechas al programa que tenga el foco, usando KeyboardEmulator.

Uso (desde la raíz del repo, con el grupo uinput configurado, ver README):
  python src/acciones/prueba_teclas.py
Durante la cuenta regresiva, hacer clic en la presentación (en modo pantalla completa).
"""

import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from keyboard_emulator import KeyboardEmulator

SECUENCIA = ["BARRIDO_DERECHA", "BARRIDO_DERECHA", "BARRIDO_IZQUIERDA"]


def main():
    emulador = KeyboardEmulator(on_action_callback=lambda a: print(f"  tecla enviada: {a}"))

    for s in range(5, 0, -1):
        print(f"Haz clic en la presentación... {s}")
        time.sleep(1)

    for accion in SECUENCIA:
        print(f"Acción simulada: {accion}")
        emulador.ejecutar(accion)
        time.sleep(1.5)  # mayor que el cooldown para que ninguna se descarte

    print("Listo: la presentación debió avanzar 2 diapositivas y retroceder 1.")


if __name__ == "__main__":
    main()
