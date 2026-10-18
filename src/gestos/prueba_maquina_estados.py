
"""
AIRE - T1.4.1
Prueba de la maquina de estados con eventos simulados.
Responsable: Fernanda
"""

from maquina_estados import MaquinaEstados, Estado, Evento

def confirmar(maquina, evento):
    """Envia tres detecciones consecutivas de una postura."""
    acciones = []

    for _ in range(3):
        acciones.append(maquina.procesar_evento(evento))

    return acciones



def probar_maquina():
    maquina = MaquinaEstados()

    
    eventos = [
        Evento.REPOSO,
        Evento.PUNTERO,
        Evento.PUNTERO,
        Evento.PUNTERO,
        Evento.TRANSICION,
        Evento.REPOSO,
        Evento.MANO_ABIERTA,
        Evento.BARRIDO_DERECHA,
        Evento.REPOSO,
        Evento.BARRIDO_IZQUIERDA
    ]


    print("\n=== AIRE: PRUEBA MAQUINA DE ESTADOS ===")
    print("Estado inicial:", maquina.estado.value)

    for evento in eventos:
        estado_anterior = maquina.estado
        accion = maquina.procesar_evento(evento)

        print(
            f"Evento: {evento.value:20} | "
            f"Estado: {estado_anterior.value:12} -> "
            f"{maquina.estado.value:12} | "
            f"Accion: {accion}"
        )


def probar_cooldown():
    import time

    maquina = MaquinaEstados()

    print("\n=== PRUEBA DE COOLDOWN ===")

    # Activar el modo navegacion.
    confirmar(maquina, Evento.MANO_ABIERTA)

    # Primer barrido: debe aceptarse.
    accion1 = maquina.procesar_evento(Evento.BARRIDO_DERECHA)
    print("Primer barrido:", accion1)

    # Segundo barrido inmediato: debe ignorarse.
    accion2 = maquina.procesar_evento(Evento.BARRIDO_DERECHA)
    print("Segundo barrido inmediato:", accion2)

    # Esperar a que termine el cooldown.
    time.sleep(1.1)
    confirmar(maquina, Evento.MANO_ABIERTA)

    # Tercer barrido: debe aceptarse nuevamente.
    accion3 = maquina.procesar_evento(Evento.BARRIDO_DERECHA)
    print("Barrido despues de esperar:", accion3)

    assert accion1 == "BARRIDO_DERECHA"
    assert accion2 is None
    assert accion3 == "BARRIDO_DERECHA"

    print("PRUEBA DE COOLDOWN SUPERADA")


def probar_rearme():
    import time

    maquina = MaquinaEstados()

    print("\n=== PRUEBA DE REARME DE BARRIDOS ===")

    # Entrar en modo navegacion.
    confirmar(maquina, Evento.MANO_ABIERTA)

    # Primer barrido: debe aceptarse.
    accion1 = maquina.procesar_evento(Evento.BARRIDO_DERECHA)
    print("Primer barrido:", accion1)

    # Esperar a que termine el cooldown.
    time.sleep(1.1)

    # Repetir el barrido sin rearmar.
    accion2 = maquina.procesar_evento(Evento.BARRIDO_DERECHA)
    print("Barrido sin rearmar:", accion2)

    # Volver a mano abierta para rearmar.
    confirmar(maquina, Evento.MANO_ABIERTA)
    print("Mano abierta: sistema rearmado")

    # Nuevo barrido: debe aceptarse.
    accion3 = maquina.procesar_evento(Evento.BARRIDO_DERECHA)
    print("Barrido despues de rearmar:", accion3)

    assert accion1 == "BARRIDO_DERECHA"
    assert accion2 is None
    assert accion3 == "BARRIDO_DERECHA"

    print("PRUEBA DE REARME SUPERADA")



def probar_confirmacion():
    maquina = MaquinaEstados()

    print("\n=== PRUEBA DE CONFIRMACION DE POSTURAS ===")

    # Una sola deteccion no debe activar el puntero.
    accion1 = maquina.procesar_evento(Evento.PUNTERO)
    assert maquina.estado == Estado.REPOSO
    assert accion1 is None

    # Segunda deteccion: todavia no se confirma.
    accion2 = maquina.procesar_evento(Evento.PUNTERO)
    assert maquina.estado == Estado.REPOSO
    assert accion2 is None

    # Tercera deteccion: activar puntero.
    accion3 = maquina.procesar_evento(Evento.PUNTERO)
    assert maquina.estado == Estado.PUNTERO
    assert accion3 == "ACTIVAR_PUNTERO"

    print("Puntero confirmado tras 3 detecciones")

    # Reposo debe desactivar inmediatamente.
    maquina.procesar_evento(Evento.REPOSO)
    assert maquina.estado == Estado.REPOSO

    
    # Una interrupcion persistente debe reiniciar el contador.
    maquina.procesar_evento(Evento.MANO_ABIERTA)
    maquina.procesar_evento(Evento.MANO_ABIERTA)

    for _ in range(3):
        maquina.procesar_evento(Evento.TRANSICION)


    # Confirmar nuevamente mano abierta.
    confirmar(maquina, Evento.MANO_ABIERTA)
    assert maquina.estado == Estado.NAVEGACION

    print("Navegacion confirmada tras 3 detecciones")
    print("PRUEBA DE CONFIRMACION SUPERADA")



def probar_rearme_continuo():
    import time

    maquina = MaquinaEstados()

    print("\n=== PRUEBA DE REARME CONTINUO ===")

    # Confirmar mano abierta y activar navegacion.
    confirmar(maquina, Evento.MANO_ABIERTA)
    assert maquina.estado == Estado.NAVEGACION
    assert maquina.barrido_armado is True

    # Mantener la mano abierta durante varias detecciones.
    for _ in range(10):
        maquina.procesar_evento(Evento.MANO_ABIERTA)

    # Primer barrido: debe aceptarse.
    accion1 = maquina.procesar_evento(Evento.BARRIDO_DERECHA)
    assert accion1 == "BARRIDO_DERECHA"
    assert maquina.barrido_armado is False

    # Esperar a que termine el cooldown.
    time.sleep(1.1)

    # Sin nueva confirmacion, no debe aceptar otro barrido.
    accion2 = maquina.procesar_evento(Evento.BARRIDO_DERECHA)
    assert accion2 is None

    print("Primer barrido:", accion1)
    print("Barrido repetido sin rearmar:", accion2)

    # Confirmar una nueva secuencia de mano abierta.
    confirmar(maquina, Evento.MANO_ABIERTA)
    assert maquina.barrido_armado is True

    accion3 = maquina.procesar_evento(Evento.BARRIDO_DERECHA)
    assert accion3 == "BARRIDO_DERECHA"

    print("Nuevo barrido despues de rearmar:", accion3)
    print("PRUEBA DE REARME CONTINUO SUPERADA")


def probar_transicion_seguridad():
    maquina = MaquinaEstados()

    print("\n=== PRUEBA DE TRANSICION DE SEGURIDAD ===")

    # Confirmar el modo puntero.
    confirmar(maquina, Evento.PUNTERO)
    assert maquina.estado == Estado.PUNTERO

    # Primera deteccion de transicion.
    maquina.procesar_evento(Evento.TRANSICION)
    assert maquina.estado == Estado.PUNTERO
    print("Primera transicion: permanece en PUNTERO")

    # Segunda deteccion de transicion.
    maquina.procesar_evento(Evento.TRANSICION)
    assert maquina.estado == Estado.PUNTERO
    print("Segunda transicion: permanece en PUNTERO")

    # Tercera deteccion: volver a reposo.
    maquina.procesar_evento(Evento.TRANSICION)
    assert maquina.estado == Estado.REPOSO
    print("Tercera transicion: cambia a REPOSO")

    # Verificar que un evento aislado no reactive el puntero.
    maquina.procesar_evento(Evento.PUNTERO)
    assert maquina.estado == Estado.REPOSO

    print("PRUEBA DE TRANSICION DE SEGURIDAD SUPERADA")


if __name__ == "__main__":
    probar_maquina()
    probar_cooldown()
    probar_rearme()
    probar_confirmacion()
    probar_rearme_continuo()
    probar_transicion_seguridad()
