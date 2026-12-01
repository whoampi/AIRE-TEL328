"""
AIRE - Módulo de Seguimiento y Aislamiento del Expositor (RF4 / RNF3)
Soporte para T3.2.1: Pruebas con una a tres personas moviéndose al fondo
Responsable: Benjamín Abde

Identifica a la mano del expositor principal mediante enganche gestual en primer plano
y seguimiento continuo espacio-escala (posición de palma + radio aparente de profundidad),
descartando activamente las manos secundarias de 1 a 3 personas moviéndose al fondo.
"""

from dataclasses import dataclass
import math
import time
from typing import List, Optional, Tuple

from reconocimiento_posturas import reconocer_postura


@dataclass
class ResultadoRF4:
    """Resultado cuadro a cuadro del aislamiento del expositor (RF4)."""
    estado_rf4: str                  # 'ACTIVO', 'MEMORIA_EXPOSITOR', 'BUSCANDO_EXPOSITOR'
    mano_expositor: object           # Instancia DatosMano del expositor o None
    manos_descartadas: List[object]  # Lista de DatosMano de personas del fondo descartadas
    total_manos_escena: int          # Cantidad total de manos vistas en el cuadro


class SeguimientoExpositorRF4:
    """
    Aísla de forma continua al expositor frente a distractores en movimiento (RF4 y RNF3).

    Criterios combinados:
      1. Enganche en primer plano: exige postura intencional (MANO_ABIERTA o PUNTERO) y
         escala mínima de palma (radio_palma) para no enganchar manos lejanas del fondo.
      2. Coherencia cinemática espacial: asocia la mano del expositor dentro de un radio
         máximo respecto a su última posición conocida.
      3. Coherencia de profundidad aparente (radio_palma): evita que cuando el expositor
         baja la mano, el foco salte a una mano pequeña que pasa detrás en la misma zona (x, y).
      4. Memoria espacial del expositor: conserva la zona del expositor durante pausas breves
         (ej. al hablar con los brazos abajo) impidiendo que personas del fondo roben el control.
    """

    def __init__(
        self,
        radio_min_enganche_px: int = 22,
        frames_confirmacion_enganche: int = 3,
        distancia_max_seguimiento_px: float = 260.0,
        distancia_max_reenganche_px: float = 340.0,
        razon_escala_min: float = 0.50,
        tiempo_memoria_s: float = 10.0,
    ):
        self.radio_min_enganche = radio_min_enganche_px
        self.frames_confirmacion = max(1, frames_confirmacion_enganche)
        self.dist_max_seg = distancia_max_seguimiento_px
        self.dist_max_reenganche = distancia_max_reenganche_px
        self.razon_escala_min = razon_escala_min
        self.tiempo_memoria = tiempo_memoria_s

        self.anclado: bool = False
        # Bloqueo de seguridad: exige reinicio manual tras perder al expositor.
        self.requiere_reinicio_manual: bool = False
        self.ultimo_centro: Optional[Tuple[float, float]] = None
        self.zona_expositor: Optional[Tuple[float, float]] = None
        self.radio_ref: float = 0.0
        self.ultimo_visto_t: float = -100.0

        # Candidato durante enganche inicial
        self._cand_centro: Optional[Tuple[float, float]] = None
        self._cand_racha: int = 0

        # Acumuladores estadísticos para evaluar el criterio RF4 (T3.2.1)
        self.cuadros_totales: int = 0
        self.cuadros_expositor_presente: int = 0
        self.cuadros_con_distractores: int = 0
        self.detecciones_distractores_descartadas: int = 0
        self.max_manos_simultaneas: int = 0
        self.saltos_sospechosos: int = 0

    @staticmethod
    def _dist(p1: Tuple[float, float], p2: Tuple[float, float]) -> float:
        return math.hypot(p1[0] - p2[0], p1[1] - p2[1])

    @staticmethod
    def _centro(mano) -> Tuple[float, float]:
        cx, cy = mano.centro_palma
        return float(cx), float(cy)

    @staticmethod
    def _radio(mano) -> float:
        return float(getattr(mano, "radio_palma", 35))

    def reiniciar(self):
        self.anclado = False
        self.ultimo_centro = None
        self.zona_expositor = None
        self.radio_ref = 0.0
        self.ultimo_visto_t = -100.0
        self._cand_centro = None
        self._cand_racha = 0
        self.requiere_reinicio_manual = False

    def actualizar(
        self, manos: List[object], timestamp: Optional[float] = None
    ) -> ResultadoRF4:
        ahora = timestamp if timestamp is not None else time.monotonic()
        self.cuadros_totales += 1
        n_manos = len(manos)
        if n_manos > self.max_manos_simultaneas:
            self.max_manos_simultaneas = n_manos

        # BLOQUEO PERMANENTE DE IDENTIDAD RF4
        # Después de 10 segundos sin reconocer al expositor,
        # se exige reinicio manual. Nunca se libera el anclaje
        # para permitir que otra persona tome el control.

        if (
            self.anclado
            and not self.requiere_reinicio_manual
            and (ahora - self.ultimo_visto_t) > self.tiempo_memoria
        ):
            self.requiere_reinicio_manual = True

            # Cancelar cualquier candidato pendiente.
            self._cand_centro = None
            self._cand_racha = 0

        # Mientras exista el bloqueo manual, todas las manos
        # de la escena se descartan sin excepción.
        if self.requiere_reinicio_manual:
            if n_manos > 0:
                self.cuadros_con_distractores += 1
                self.detecciones_distractores_descartadas += n_manos

            return ResultadoRF4(
                estado_rf4="BLOQUEO_MANUAL",
                mano_expositor=None,
                manos_descartadas=list(manos),
                total_manos_escena=n_manos,
            )

        if not manos:
            self._cand_racha = 0
            estado = "MEMORIA_EXPOSITOR" if self.anclado else "BUSCANDO_EXPOSITOR"
            return ResultadoRF4(
                estado_rf4=estado,
                mano_expositor=None,
                manos_descartadas=[],
                total_manos_escena=0,
            )

        # CASO 1: Expositor ya anclado (seguimiento continuo o re-enganche en memoria)
        if self.anclado and self.ultimo_centro is not None and self.zona_expositor is not None:
            dt_ausencia = ahora - self.ultimo_visto_t
            en_memoria = dt_ausencia > 0.18
            ref_pos = self.zona_expositor if en_memoria else self.ultimo_centro
            umbral_dist = self.dist_max_reenganche if en_memoria else self.dist_max_seg

            mejor_idx = None
            mejor_costo = float("inf")

            for i, m in enumerate(manos):
                r_m = self._radio(m)
                # Descartar manos mucho más pequeñas (personas lejos en el fondo)
                if self.radio_ref > 0 and r_m < (self.radio_ref * self.razon_escala_min):
                    continue

                pos_m = self._centro(m)
                d = self._dist(pos_m, ref_pos)
                if d > umbral_dist:
                    continue

                # Si viene de una pausa en memoria, exigir que no sea una mano fugaz minúscula
                if en_memoria and r_m < self.radio_min_enganche:
                    continue

                # Penalizar diferencias bruscas de escala aparente
                dif_escala = abs(r_m - self.radio_ref) * 1.5
                costo = d + dif_escala
                if costo < mejor_costo:
                    mejor_costo = costo
                    mejor_idx = i

            if mejor_idx is not None:
                elegida = manos[mejor_idx]
                pos_elegida = self._centro(elegida)
                r_elegida = self._radio(elegida)

                if not en_memoria and self._dist(pos_elegida, self.ultimo_centro) > (self.dist_max_seg * 0.92):
                    self.saltos_sospechosos += 1

                self.ultimo_centro = pos_elegida
                # Suavizar el ancla corporal/espacial del expositor
                zx = 0.88 * self.zona_expositor[0] + 0.12 * pos_elegida[0]
                zy = 0.88 * self.zona_expositor[1] + 0.12 * pos_elegida[1]
                self.zona_expositor = (zx, zy)
                self.radio_ref = 0.85 * self.radio_ref + 0.15 * r_elegida
                self.ultimo_visto_t = ahora

                descartadas = [m for idx, m in enumerate(manos) if idx != mejor_idx]
                self.cuadros_expositor_presente += 1
                if descartadas:
                    self.cuadros_con_distractores += 1
                    self.detecciones_distractores_descartadas += len(descartadas)

                return ResultadoRF4(
                    estado_rf4="ACTIVO",
                    mano_expositor=elegida,
                    manos_descartadas=descartadas,
                    total_manos_escena=n_manos,
                )

            # Ninguna mano visible corresponde al expositor: todas son distractores del fondo
            self.cuadros_con_distractores += 1
            self.detecciones_distractores_descartadas += n_manos
            return ResultadoRF4(
                estado_rf4="MEMORIA_EXPOSITOR",
                mano_expositor=None,
                manos_descartadas=list(manos),
                total_manos_escena=n_manos,
            )

        # CASO 2: Aún sin expositor anclado -> buscar candidato en primer plano con gesto intencional
        candidatos = []
        for i, m in enumerate(manos):
            r_m = self._radio(m)
            postura_m = reconocer_postura(m)
            if r_m >= self.radio_min_enganche and postura_m in ("MANO_ABIERTA", "PUNTERO"):
                candidatos.append((r_m, i, m))

        if not candidatos:
            self._cand_racha = 0
            self.cuadros_con_distractores += 1
            self.detecciones_distractores_descartadas += n_manos
            return ResultadoRF4(
                estado_rf4="BUSCANDO_EXPOSITOR",
                mano_expositor=None,
                manos_descartadas=list(manos),
                total_manos_escena=n_manos,
            )

        # Priorizar la mano más cercana a la cámara (mayor radio_palma)
        candidatos.sort(key=lambda item: item[0], reverse=True)
        r_top, idx_top, mano_top = candidatos[0]
        pos_top = self._centro(mano_top)

        if self._cand_centro is not None and self._dist(pos_top, self._cand_centro) <= 140.0:
            self._cand_racha += 1
        else:
            self._cand_racha = 1
        self._cand_centro = pos_top

        if self._cand_racha >= self.frames_confirmacion:
            self.anclado = True
            self.ultimo_centro = pos_top
            self.zona_expositor = pos_top
            self.radio_ref = r_top
            self.ultimo_visto_t = ahora
            self._cand_racha = 0

            descartadas = [m for idx, m in enumerate(manos) if idx != idx_top]
            self.cuadros_expositor_presente += 1
            if descartadas:
                self.cuadros_con_distractores += 1
                self.detecciones_distractores_descartadas += len(descartadas)

            return ResultadoRF4(
                estado_rf4="ACTIVO",
                mano_expositor=mano_top,
                manos_descartadas=descartadas,
                total_manos_escena=n_manos,
            )

        # Todavía confirmando enganche inicial
        return ResultadoRF4(
            estado_rf4="BUSCANDO_EXPOSITOR",
            mano_expositor=None,
            manos_descartadas=[m for idx, m in enumerate(manos) if idx != idx_top],
            total_manos_escena=n_manos,
        )

    def obtener_metricas_rf4(self) -> dict:
        """Retorna métricas acumuladas de la prueba actual."""
        pct_presencia = (
            (self.cuadros_expositor_presente / self.cuadros_totales) * 100.0
            if self.cuadros_totales > 0
            else 0.0
        )
        return {
            "cuadros_totales": self.cuadros_totales,
            "cuadros_expositor_presente": self.cuadros_expositor_presente,
            "pct_seguimiento_expositor": round(pct_presencia, 1),
            "cuadros_con_distractores": self.cuadros_con_distractores,
            "detecciones_distractores_descartadas": self.detecciones_distractores_descartadas,
            "max_manos_simultaneas": self.max_manos_simultaneas,
            "saltos_identidad_fondo": self.saltos_sospechosos,
        }
