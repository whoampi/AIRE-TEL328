"""
AIRE - Hito 1: Prueba de integracion de punta a punta (sin camara)
Responsable: Juan Pablo Prieto

Simula un barrido completo con una mano simulada (igual a las usadas en
prueba_barrido.py) para validar que detectar_barrido (T1.2.2) ->
MaquinaEstados (T1.4.1) -> KeyboardEmulator (T1.3.1) quedan bien conectados,
usando un teclado falso para no enviar teclas reales.
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "acciones"))

from keyboard_emulator import KeyboardEmulator
from deteccion_barrido import DetectorBarrido, detectar_barrido
from maquina_estados import MaquinaEstados, Evento
from prueba_barrido import crear_mano_simulada


class TecladoFalso:
    def __init__(self):
        self.teclas = []

    def tecla_derecha(self):
        self.teclas.append("DERECHA")

    def tecla_izquierda(self):
        self.teclas.append("IZQUIERDA")


def armar_navegacion(maquina, detector):
    """Envia tres confirmaciones de MANO_ABIERTA quieta para pasar a NAVEGACION."""
    t = 0.0
    for _ in range(3):
        mano_quieta = crear_mano_simulada(200, 300, "MANO_ABIERTA")
        barrido = detectar_barrido(mano_quieta, detector, timestamp=t)
        assert barrido is None
        maquina.procesar_evento(Evento.MANO_ABIERTA)
        t += 0.5

    assert maquina.barrido_armado is True
    return t


def probar_barrido_mueve_diapositiva():
    print("\n=== PRUEBA: UN BARRIDO REAL MUEVE LA DIAPOSITIVA (via KeyboardEmulator) ===")

    maquina = MaquinaEstados()
    detector = DetectorBarrido()
    t = armar_navegacion(maquina, detector)

    teclado = TecladoFalso()
    emulador = KeyboardEmulator(cooldown_seconds=0.0, keyboard=teclado)

    accion = None
    for paso in range(8):
        x = 200 + paso * 20  # mismo barrido que prueba_barrido.py: ~1000 px/s
        mano = crear_mano_simulada(x, 300, "MANO_ABIERTA")
        barrido = detectar_barrido(mano, detector, timestamp=t)
        evento = Evento(barrido) if barrido else Evento.MANO_ABIERTA

        accion = maquina.procesar_evento(evento)
        if accion:
            emulador.ejecutar(accion)
            break

        t += 0.02

    print("Accion emitida por la maquina de estados:", accion)
    print("Teclas enviadas por el emulador:", teclado.teclas)

    assert accion == "BARRIDO_DERECHA"
    assert teclado.teclas == ["DERECHA"]
    print("PRUEBA SUPERADA: la accion de la maquina de estados movio la diapositiva real")


if __name__ == "__main__":
    probar_barrido_mueve_diapositiva()
