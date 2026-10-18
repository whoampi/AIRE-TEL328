
"""
AIRE - T1.4.1: Máquina de estados
Responsable: Fernanda Manríquez

Gestiona los estados del control gestual.
Las acciones se representan mediante eventos para
permitir las primeras pruebas con datos simulados.
"""

from enum import Enum
import time

class Estado(Enum):
    REPOSO = "REPOSO"
    PUNTERO = "PUNTERO"
    NAVEGACION = "NAVEGACION"


class Evento(Enum):
    PUNTERO = "PUNTERO"
    MANO_ABIERTA = "MANO_ABIERTA"
    REPOSO = "REPOSO"
    TRANSICION = "TRANSICION"
    BARRIDO_IZQUIERDA = "BARRIDO_IZQUIERDA"
    BARRIDO_DERECHA = "BARRIDO_DERECHA"



class MaquinaEstados:
    
    def __init__(self):
        # Estado inicial del sistema.
        self.estado = Estado.REPOSO

        # Tiempo mínimo entre acciones de navegación (segundos).
        self.cooldown = 1.0

        # Instante del último barrido aceptado.
        self.ultimo_barrido = float("-inf")

        # Indica si el sistema puede aceptar un nuevo barrido.
        self.barrido_armado = True
        
        # Confirmacion de posturas para evitar cambios accidentales.
        self.confirmaciones_necesarias = 3

        # Ultima postura candidata a ser confirmada.
        self.postura_candidata = None

        # Cantidad de detecciones consecutivas.
        self.contador_postura = 0


    
    def confirmar_postura(self, evento):
        """
        Confirma una postura despues de varias detecciones
        consecutivas para evitar cambios accidentales.
        """

        # Si aparece una postura diferente, reiniciar el contador.
        if evento != self.postura_candidata:
            self.postura_candidata = evento
            self.contador_postura = 1
        else:
            self.contador_postura += 1

        # Verificar si la postura se ha detectado suficientes veces.
        return self.contador_postura >= self.confirmaciones_necesarias




    def procesar_evento(self, evento):
        """
        Recibe un evento y actualiza el estado.
        Devuelve la acción correspondiente o None.
        """

        
        # REPOSO tiene prioridad por seguridad.
        if evento == Evento.REPOSO:
            self.estado = Estado.REPOSO
            self.postura_candidata = None
            self.contador_postura = 0
            self.barrido_armado = False
            return None

        # Las posturas deben mantenerse durante varias detecciones.
        if evento in (Evento.PUNTERO, Evento.MANO_ABIERTA):

            if not self.confirmar_postura(evento):
                return None

            if evento == Evento.PUNTERO:
                if self.estado != Estado.PUNTERO:
                    self.estado = Estado.PUNTERO
                    self.barrido_armado = False
                    return "ACTIVAR_PUNTERO"

                return None

            
            if evento == Evento.MANO_ABIERTA:
                if self.estado != Estado.NAVEGACION:
                    self.estado = Estado.NAVEGACION

                # Rearmar solamente al completar una nueva
                # secuencia de confirmacion de mano abierta.
                if self.contador_postura == self.confirmaciones_necesarias:
                    self.barrido_armado = True

                return None
        
        # Una postura de transicion breve no cambia el estado.
        # Si se mantiene durante 3 detecciones, volver a reposo.
        if evento == Evento.TRANSICION:

            if self.confirmar_postura(evento):
                self.estado = Estado.REPOSO
                self.barrido_armado = False

            return None

        
        # Los barridos solo se aceptan en modo navegacion.
        if self.estado == Estado.NAVEGACION:

            if evento in (
                Evento.BARRIDO_IZQUIERDA,
                Evento.BARRIDO_DERECHA
            ):
                tiempo_actual = time.monotonic()

                if (
                    self.barrido_armado
                    and tiempo_actual - self.ultimo_barrido >= self.cooldown
                ):
                    self.ultimo_barrido = tiempo_actual
                    self.barrido_armado = False
                    self.postura_candidata = None
                    self.contador_postura = 0
                    return evento.value

                return None


        # Cualquier otro evento no genera acciones.
        return None


