
"""
AIRE - T1.2.1: Reconocimiento de posturas
Responsable: Fernanda

Clasifica una mano detectada por MediaPipe en:
PUNTERO, MANO_ABIERTA, REPOSO o TRANSICION.
"""

def reconocer_postura(mano):
    """
    Recibe un objeto DatosMano del módulo de Alonso.
    Retorna el nombre de la postura reconocida.
    """

    # Si no hay una mano detectada, no se activa ningún control.
    if mano is None:
        return "REPOSO"

    # Obtener el estado de los dedos desde el extractor.
    dedos = mano.detalle_dedos

    indice = dedos["indice"]
    medio = dedos["medio"]
    anular = dedos["anular"]
    menique = dedos["menique"]

    # Puntero: solo el índice extendido entre los cuatro dedos.
    # Se permite que el pulgar esté abierto o cerrado.
    if indice and not medio and not anular and not menique:
        return "PUNTERO"

    # Mano abierta: cuatro o cinco dedos extendidos.
    if mano.es_mano_abierta:
        return "MANO_ABIERTA"

    # Reposo: todos los dedos cerrados.
    if mano.es_puno_cerrado:
        return "REPOSO"

    # Cualquier otra combinación no activa una acción.
    return "TRANSICION"
