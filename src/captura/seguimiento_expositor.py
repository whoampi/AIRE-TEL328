"""
AIRE - Identificación y seguimiento del expositor (RF4)
Responsable: Alonso Toro

Objetivo
--------
Entre todas las personas que ve la cámara (4-6 m de distancia), identificar al
expositor como quien mantiene el gesto de inicio RF4 (palma abierta hacia
arriba durante `duracion_inicio_s`, 5 s por defecto) y seguir su posición
aunque baje la mano, camine, se cruce con otras personas o quede tapado un
momento.

Cómo funciona
-------------
1. Personas, no manos: se sigue el CUERPO (MediaPipe Pose: hombros, caderas,
   muñecas). La posición del expositor existe aunque su mano no se vea.
2. Pistas (tracks) para todas las personas: cada persona detectada se asocia
   cuadro a cuadro con su pista usando un filtro de Kalman (posición +
   velocidad), la escala (ancho de hombros) y un histograma de color de la
   ropa del torso. Todo se mide en unidades de "ancho de hombros", así que no
   depende de la distancia a la cámara.
3. Gesto RF4 por persona: brazo levantado (muñeca sobre el hombro) con la
   palma abierta y los dedos hacia arriba, confirmada por MediaPipe Hands en
   un recorte ampliado de la muñeca. Se toleran cortes breves de detección
   (`tolerancia_interrupcion_s`), típicos a distancia.
4. Expositor fijado: al completar el gesto se guarda su modelo de apariencia.
   - SIGUIENDO: se ve en este cuadro.
   - OCLUIDO: no se ve; se predice su posición con Kalman y se vuelve a
     enganchar solo si aparece cerca de lo predicho Y con ropa parecida.
   - REIDENTIFICANDO: lleva más tiempo perdido; se re-identifica solo con una
     persona NUEVA (que no estaba siendo seguida mientras él estaba visible)
     cuya apariencia coincida de forma sostenida.
   - Pasado `tiempo_max_perdida_s` se libera y hay que repetir RF4.

Este módulo no importa MediaPipe: recibe `DatosPersona` (ver
`deteccion_personas.py`) y manos tipo `DatosMano` (extraccion_landmarks.py),
por lo que se puede probar con datos sintéticos.
"""

from __future__ import annotations

import math
import time
from dataclasses import dataclass, field
from enum import Enum
from typing import Dict, List, Optional, Sequence, Tuple

import cv2
import numpy as np

# Índices de MediaPipe Pose (33 puntos)
NARIZ = 0
HOMBRO_IZQ, HOMBRO_DER = 11, 12
CODO_IZQ, CODO_DER = 13, 14
MUNECA_IZQ, MUNECA_DER = 15, 16
CADERA_IZQ, CADERA_DER = 23, 24

# (nombre, hombro, codo, muñeca)
LADOS = (
    ("izq", HOMBRO_IZQ, CODO_IZQ, MUNECA_IZQ),
    ("der", HOMBRO_DER, CODO_DER, MUNECA_DER),
)

Caja = Tuple[float, float, float, float]  # (x, y, ancho, alto)


# =============================================================================
# Datos de entrada
# =============================================================================
@dataclass
class DatosPersona:
    """Una persona detectada por MediaPipe Pose, en píxeles del frame completo."""

    landmarks: np.ndarray       # (33, 2) coordenadas (x, y) en píxeles
    visibilidad: np.ndarray     # (33,) entre 0 y 1
    confianza: float = 1.0
    desde_zoom: bool = False    # True si salió de un recorte ampliado (más preciso)

    escala: float = field(init=False)
    centro_torso: np.ndarray = field(init=False)
    caja: Caja = field(init=False)

    def __post_init__(self) -> None:
        self.landmarks = np.asarray(self.landmarks, dtype=np.float64).reshape(-1, 2)
        self.visibilidad = np.asarray(self.visibilidad, dtype=np.float64).reshape(-1)

        visibles = self.visibilidad >= 0.3
        pts = self.landmarks[visibles] if visibles.any() else self.landmarks
        x0, y0 = pts.min(axis=0)
        x1, y1 = pts.max(axis=0)

        # Escala = ancho de hombros (invariante a la distancia a la cámara)
        if self.visible(HOMBRO_IZQ) and self.visible(HOMBRO_DER):
            escala = float(np.linalg.norm(self.landmarks[HOMBRO_IZQ] - self.landmarks[HOMBRO_DER]))
        else:
            escala = 0.0
        if escala < 0.12 * max(y1 - y0, 1.0):  # hombros de perfil o no visibles
            escala = 0.25 * max(y1 - y0, x1 - x0)
        self.escala = max(escala, 8.0)

        # Centro del torso: promedio de hombros y caderas visibles
        ids = [i for i in (HOMBRO_IZQ, HOMBRO_DER, CADERA_IZQ, CADERA_DER) if self.visible(i)]
        if ids:
            self.centro_torso = self.landmarks[ids].mean(axis=0)
        else:
            self.centro_torso = np.array([(x0 + x1) / 2.0, (y0 + y1) / 2.0])

        m = 0.15 * self.escala
        self.caja = (float(x0 - m), float(y0 - m), float(x1 - x0 + 2 * m), float(y1 - y0 + 2 * m))

    def visible(self, idx: int, umbral: float = 0.5) -> bool:
        return bool(self.visibilidad[idx] >= umbral)

    def punto(self, idx: int) -> np.ndarray:
        return self.landmarks[idx]


class EstadoSeguimiento(str, Enum):
    BUSCANDO = "BUSCANDO"                # esperando el gesto RF4
    SIGUIENDO = "SIGUIENDO"              # expositor visible en este cuadro
    OCLUIDO = "OCLUIDO"                  # perdido hace poco: posición predicha
    REIDENTIFICANDO = "REIDENTIFICANDO"  # perdido más tiempo: re-identificación por apariencia


@dataclass
class Candidato:
    id_pista: int
    progreso: float
    caja: Caja
    palma_confirmada: bool


@dataclass
class ResultadoSeguimiento:
    estado: EstadoSeguimiento = EstadoSeguimiento.BUSCANDO
    id_expositor: Optional[int] = None
    expositor: Optional[DatosPersona] = None       # detección de este cuadro (None si no se ve)
    manos_expositor: List = field(default_factory=list)
    posicion: Optional[Tuple[float, float]] = None  # centro del torso (filtrado o predicho)
    caja: Optional[Caja] = None
    progreso_inicio: float = 0.0                    # 0..1 del mejor candidato (1.0 si ya está fijado)
    candidatos: List[Candidato] = field(default_factory=list)
    similitud_apariencia: Optional[float] = None
    tiempo_perdido_s: float = 0.0


# =============================================================================
# Utilidades geométricas y de apariencia
# =============================================================================
def iou(a: Caja, b: Caja) -> float:
    ax1, ay1, ax2, ay2 = a[0], a[1], a[0] + a[2], a[1] + a[3]
    bx1, by1, bx2, by2 = b[0], b[1], b[0] + b[2], b[1] + b[3]
    iw = max(0.0, min(ax2, bx2) - max(ax1, bx1))
    ih = max(0.0, min(ay2, by2) - max(ay1, by1))
    inter = iw * ih
    union = a[2] * a[3] + b[2] * b[3] - inter
    return inter / union if union > 0 else 0.0


def histograma_apariencia(frame_bgr: Optional[np.ndarray], persona: DatosPersona) -> Optional[np.ndarray]:
    """
    Firma de color de la ropa del torso: histograma H-S (16x8) + V (8),
    normalizados. Se usa para distinguir personas y re-identificar al expositor.
    """
    if frame_bgr is None:
        return None
    alto, ancho = frame_bgr.shape[:2]
    lm, s = persona.landmarks, persona.escala

    if not (persona.visible(HOMBRO_IZQ) and persona.visible(HOMBRO_DER)):
        return None
    hi, hd = lm[HOMBRO_IZQ], lm[HOMBRO_DER]
    if persona.visible(CADERA_IZQ) and persona.visible(CADERA_DER):
        ci, cd = lm[CADERA_IZQ], lm[CADERA_DER]
    else:  # caderas tapadas (atril, mesa): zona bajo los hombros
        abajo = np.array([0.0, 1.3 * s])
        ci, cd = hi + abajo, hd + abajo

    poli = np.array([hi, hd, cd, ci], dtype=np.float64)
    centro = poli.mean(axis=0)
    poli = centro + 0.75 * (poli - centro)  # encoger: evita fondo y brazos
    poli[:, 0] = np.clip(poli[:, 0], 0, ancho - 1)
    poli[:, 1] = np.clip(poli[:, 1], 0, alto - 1)

    # Trabajar solo en el rectángulo del torso (mucho más rápido que el frame completo)
    x0, y0 = np.floor(poli.min(axis=0)).astype(int)
    x1, y1 = np.ceil(poli.max(axis=0)).astype(int) + 1
    if (x1 - x0) * (y1 - y0) < 40:
        return None
    mascara = np.zeros((y1 - y0, x1 - x0), dtype=np.uint8)
    cv2.fillConvexPoly(mascara, (poli - [x0, y0]).astype(np.int32), 255)
    if cv2.countNonZero(mascara) < 40:
        return None

    hsv = cv2.cvtColor(frame_bgr[y0:y1, x0:x1], cv2.COLOR_BGR2HSV)
    h_hs = cv2.calcHist([hsv], [0, 1], mascara, [16, 8], [0, 180, 0, 256]).flatten()
    h_v = cv2.calcHist([hsv], [2], mascara, [8], [0, 256]).flatten()
    h_hs /= max(h_hs.sum(), 1e-9)
    h_v /= max(h_v.sum(), 1e-9)
    return np.concatenate([0.7 * h_hs, 0.3 * h_v]).astype(np.float32)


def similitud_apariencia(h1: Optional[np.ndarray], h2: Optional[np.ndarray]) -> Optional[float]:
    """1.0 = misma ropa, 0.0 = nada que ver (1 - distancia de Bhattacharyya)."""
    if h1 is None or h2 is None:
        return None
    d = cv2.compareHist(h1.astype(np.float32), h2.astype(np.float32), cv2.HISTCMP_BHATTACHARYYA)
    return float(max(0.0, 1.0 - d))


def _puntos_mano(mano) -> Optional[List[Tuple[float, float]]]:
    pts = getattr(mano, "puntos_px", None)
    if pts:
        return [(float(p[0]), float(p[1])) for p in pts]
    lms = getattr(mano, "landmarks", None)
    if lms:
        return [(float(p.x), float(p.y)) for p in lms]
    return None


def es_palma_abierta_arriba(mano) -> bool:
    """Palma abierta (4-5 dedos) con el dedo medio por encima de la muñeca."""
    if mano is None or not getattr(mano, "es_mano_abierta", False):
        return False
    pts = _puntos_mano(mano)
    if pts is None or len(pts) < 13:
        return True
    return pts[12][1] < pts[0][1]


def brazo_levantado(persona: DatosPersona, lado: str, margen: float = 0.25) -> bool:
    """Muñeca por encima del hombro (en unidades de ancho de hombros)."""
    for nombre, ih, _, im in LADOS:
        if nombre != lado:
            continue
        if not (persona.visible(ih) and persona.visible(im)):
            return False
        return persona.landmarks[im][1] < persona.landmarks[ih][1] - margen * persona.escala
    return False


def asociar_manos(personas: Sequence[DatosPersona], manos: Sequence, max_dist: float = 0.8) -> Dict[int, Dict[str, object]]:
    """
    Asigna cada mano detectada a la muñeca (de Pose) más cercana de alguna
    persona. Retorna {indice_persona: {"izq"/"der": mano}}.
    """
    mejores: Dict[Tuple[int, str], Tuple[float, object]] = {}
    for mano in manos:
        pts = _puntos_mano(mano)
        if not pts:
            continue
        muneca = np.array(pts[0])
        mejor = None
        for j, p in enumerate(personas):
            for nombre, _, _, im in LADOS:
                if p.visibilidad[im] < 0.3:
                    continue
                d = float(np.linalg.norm(muneca - p.landmarks[im])) / p.escala
                if d <= max_dist and (mejor is None or d < mejor[0]):
                    mejor = (d, j, nombre)
        if mejor is not None:
            clave = (mejor[1], mejor[2])
            if clave not in mejores or mejor[0] < mejores[clave][0]:
                mejores[clave] = (mejor[0], mano)

    salida: Dict[int, Dict[str, object]] = {}
    for (j, lado), (_, mano) in mejores.items():
        salida.setdefault(j, {})[lado] = mano
    return salida


# =============================================================================
# Filtro de Kalman (velocidad constante) para el centro del torso
# =============================================================================
class FiltroKalmanPosicion:
    def __init__(self, pos: np.ndarray, t: float, sigma_acel: float = 400.0, sigma_med: float = 6.0):
        self.x = np.array([pos[0], pos[1], 0.0, 0.0], dtype=np.float64)
        self.P = np.diag([sigma_med ** 2, sigma_med ** 2, 300.0 ** 2, 300.0 ** 2])
        self.sigma_acel = sigma_acel
        self.R = np.eye(2) * sigma_med ** 2
        self.t = t
        self.t_correccion = t

    def predecir(self, t: float) -> np.ndarray:
        dt = max(0.0, t - self.t)
        if dt > 0:
            F = np.eye(4)
            F[0, 2] = F[1, 3] = dt
            G = np.array([[dt * dt / 2, 0], [0, dt * dt / 2], [dt, 0], [0, dt]])
            self.x = F @ self.x
            self.P = F @ self.P @ F.T + G @ G.T * self.sigma_acel ** 2
            self.t = t
            # Sin mediciones recientes: frenar la velocidad para no "salir disparado"
            if t - self.t_correccion > 0.4:
                self.x[2:] *= math.exp(-dt / 0.6)
        return self.x[:2].copy()

    def corregir(self, pos: np.ndarray, t: float) -> None:
        H = np.array([[1.0, 0, 0, 0], [0, 1.0, 0, 0]])
        y = np.asarray(pos, dtype=np.float64) - H @ self.x
        S = H @ self.P @ H.T + self.R
        K = self.P @ H.T @ np.linalg.inv(S)
        self.x = self.x + K @ y
        self.P = (np.eye(4) - K @ H) @ self.P
        self.t_correccion = t

    @property
    def posicion(self) -> np.ndarray:
        return self.x[:2].copy()


# =============================================================================
# Pista de una persona
# =============================================================================
@dataclass
class PistaPersona:
    id: int
    kalman: FiltroKalmanPosicion
    persona: DatosPersona
    escala: float
    histograma: Optional[np.ndarray]
    creada: float
    ultimo_visto: float
    vista_este_cuadro: bool = True
    # Gesto RF4
    gesto_inicio: Optional[float] = None
    gesto_ultimo_valido: Optional[float] = None
    gesto_frames: int = 0
    gesto_frames_palma: int = 0
    # Re-identificación
    racha_reid: int = 0

    def reiniciar_gesto(self) -> None:
        self.gesto_inicio = None
        self.gesto_ultimo_valido = None
        self.gesto_frames = 0
        self.gesto_frames_palma = 0


# =============================================================================
# Seguidor del expositor
# =============================================================================
class SeguidorExpositor:
    """
    Uso por cuadro:
        resultado = seguidor.actualizar(personas, manos, timestamp=t, frame_bgr=frame)
        resultado.estado, resultado.posicion, resultado.manos_expositor
    """

    def __init__(
        self,
        duracion_inicio_s: float = 5.0,
        requiere_palma: bool = True,
        min_fraccion_palma: float = 0.15,
        tolerancia_interrupcion_s: float = 0.8,
        margen_brazo: float = 0.0,
        tiempo_vida_pista_s: float = 1.0,
        tiempo_ocultamiento_s: float = 3.5,
        tiempo_max_perdida_s: float = 15.0,
        umbral_apariencia: float = 0.30,
        umbral_reid: float = 0.6,
        frames_confirmacion_reid: int = 6,
        permitir_cambio_expositor: bool = False,
    ):
        self.duracion_inicio_s = duracion_inicio_s
        self.requiere_palma = requiere_palma
        self.min_fraccion_palma = min_fraccion_palma
        self.tolerancia_interrupcion_s = tolerancia_interrupcion_s
        self.margen_brazo = margen_brazo
        self.tiempo_vida_pista_s = tiempo_vida_pista_s
        self.tiempo_ocultamiento_s = tiempo_ocultamiento_s
        self.tiempo_max_perdida_s = tiempo_max_perdida_s
        self.umbral_apariencia = umbral_apariencia
        self.umbral_reid = umbral_reid
        self.frames_confirmacion_reid = frames_confirmacion_reid
        self.permitir_cambio_expositor = permitir_cambio_expositor
        self.reiniciar()

    # ------------------------------------------------------------------ estado
    def reiniciar(self) -> None:
        self._pistas: Dict[int, PistaPersona] = {}
        self._siguiente_id = 1
        self.id_expositor: Optional[int] = None
        self._hist_expositor: Optional[np.ndarray] = None
        self._escala_expositor: Optional[float] = None
        self.ultimo_resultado = ResultadoSeguimiento()

    @property
    def expositor_identificado(self) -> bool:
        return self.id_expositor is not None

    @property
    def posicion_expositor(self) -> Optional[Tuple[float, float]]:
        return self.ultimo_resultado.posicion

    def munecas_de_interes(self, personas: Sequence[DatosPersona], max_recortes: int = 6) -> List[Tuple[int, str]]:
        """
        Qué muñecas conviene revisar con MediaPipe Hands en un recorte ampliado:
        las del expositor (para entregar sus manos) y, mientras se busca, las de
        quien tenga el brazo levantado (posible gesto RF4).
        """
        salida: List[Tuple[int, str]] = []
        previo = self.ultimo_resultado
        if previo.posicion is not None:
            ref = np.array(previo.posicion)
            dists = [np.linalg.norm(p.centro_torso - ref) / p.escala for p in personas]
            if dists and min(dists) < 2.0:
                j = int(np.argmin(dists))
                for nombre, _, _, im in LADOS:
                    if personas[j].visibilidad[im] >= 0.3:
                        salida.append((j, nombre))
        if not self.expositor_identificado or self.permitir_cambio_expositor:
            for j, p in enumerate(personas):
                for nombre, _, _, _ in LADOS:
                    if (j, nombre) not in salida and brazo_levantado(p, nombre, self.margen_brazo * 0.5):
                        salida.append((j, nombre))
        return salida[:max_recortes]

    def es_mano_del_expositor(self, mano) -> bool:
        return any(mano is m for m in self.ultimo_resultado.manos_expositor)

    # --------------------------------------------------------------- principal
    def actualizar(
        self,
        personas: Sequence[DatosPersona],
        manos: Optional[Sequence] = None,
        timestamp: Optional[float] = None,
        frame_bgr: Optional[np.ndarray] = None,
    ) -> ResultadoSeguimiento:
        t = time.monotonic() if timestamp is None else float(timestamp)
        personas = list(personas)
        manos = list(manos or [])
        hists = [histograma_apariencia(frame_bgr, p) for p in personas]
        manos_por_persona = asociar_manos(personas, manos)

        for pista in self._pistas.values():
            pista.kalman.predecir(t)
            pista.vista_este_cuadro = False

        asignacion = self._asociar(personas, hists, t)  # id_pista -> índice persona
        asignadas = set(asignacion.values())

        for pid, j in asignacion.items():
            self._actualizar_pista(self._pistas[pid], personas[j], hists[j], t)

        for j, persona in enumerate(personas):
            if j not in asignadas:
                self._crear_pista(persona, hists[j], t)

        self._eliminar_pistas_viejas(t)

        # Mapa inverso pista -> persona para este cuadro
        persona_de_pista: Dict[int, int] = dict(asignacion)
        for pid, pista in self._pistas.items():
            if pid not in persona_de_pista and pista.vista_este_cuadro:
                persona_de_pista[pid] = next(j for j, p in enumerate(personas) if p is pista.persona)

        self._reidentificar(hists, persona_de_pista, t)
        self._evaluar_gestos(personas, manos_por_persona, persona_de_pista, t)

        self.ultimo_resultado = self._construir_resultado(personas, hists, manos_por_persona, persona_de_pista, t)
        return self.ultimo_resultado

    # ------------------------------------------------------------- asociación
    def _asociar(self, personas: List[DatosPersona], hists: List[Optional[np.ndarray]], t: float) -> Dict[int, int]:
        candidatos: List[Tuple[float, int, int]] = []
        for pid, pista in self._pistas.items():
            dt = t - pista.ultimo_visto
            es_expositor = pid == self.id_expositor
            if es_expositor and dt > self.tiempo_ocultamiento_s:
                continue  # fase de re-identificación: solo por apariencia
            pred = pista.kalman.posicion
            compuerta = min(6.0, 2.0 + 4.0 * dt)  # en anchos de hombro; crece si lleva rato sin verse
            hist_ref = self._hist_expositor if es_expositor else pista.histograma

            for j, persona in enumerate(personas):
                razon = persona.escala / max(pista.escala, 1e-6)
                if not 0.5 <= razon <= 2.0:
                    continue
                d = float(np.linalg.norm(persona.centro_torso - pred)) / pista.escala
                if d > compuerta:
                    continue
                costo = d / compuerta
                sim = similitud_apariencia(hist_ref, hists[j])
                if sim is not None:
                    if es_expositor and dt > 0.3 and sim < self.umbral_apariencia:
                        continue  # tras perderlo, solo se acepta alguien con ropa parecida
                    costo += (1.2 if es_expositor else 0.8) * (1.0 - sim)
                candidatos.append((costo, pid, j))

        candidatos.sort()
        asignacion: Dict[int, int] = {}
        usadas = set()
        for _, pid, j in candidatos:
            if pid in asignacion or j in usadas:
                continue
            asignacion[pid] = j
            usadas.add(j)
        return asignacion

    def _actualizar_pista(self, pista: PistaPersona, persona: DatosPersona, hist: Optional[np.ndarray], t: float) -> None:
        pista.kalman.corregir(persona.centro_torso, t)
        pista.persona = persona
        pista.escala = 0.7 * pista.escala + 0.3 * persona.escala
        pista.ultimo_visto = t
        pista.vista_este_cuadro = True
        if hist is not None:
            pista.histograma = hist if pista.histograma is None else 0.7 * pista.histograma + 0.3 * hist

    def _crear_pista(self, persona: DatosPersona, hist: Optional[np.ndarray], t: float) -> PistaPersona:
        pista = PistaPersona(
            id=self._siguiente_id,
            kalman=FiltroKalmanPosicion(persona.centro_torso, t),
            persona=persona,
            escala=persona.escala,
            histograma=hist,
            creada=t,
            ultimo_visto=t,
        )
        self._pistas[pista.id] = pista
        self._siguiente_id += 1
        return pista

    def _eliminar_pistas_viejas(self, t: float) -> None:
        for pid in list(self._pistas):
            pista = self._pistas[pid]
            dt = t - pista.ultimo_visto
            if pid == self.id_expositor:
                if dt > self.tiempo_max_perdida_s:
                    self._liberar_expositor()
                    del self._pistas[pid]
            elif dt > self.tiempo_vida_pista_s:
                del self._pistas[pid]

    def _liberar_expositor(self) -> None:
        self.id_expositor = None
        self._hist_expositor = None
        self._escala_expositor = None
        for pista in self._pistas.values():
            pista.reiniciar_gesto()
            pista.racha_reid = 0

    # ------------------------------------------------------ re-identificación
    def _reidentificar(self, hists: List[Optional[np.ndarray]], persona_de_pista: Dict[int, int], t: float) -> None:
        if self.id_expositor is None or self._hist_expositor is None:
            return
        pista_exp = self._pistas.get(self.id_expositor)
        if pista_exp is None or pista_exp.vista_este_cuadro:
            return

        perdido_desde = pista_exp.ultimo_visto
        for pid, pista in list(self._pistas.items()):
            if pid == self.id_expositor:
                continue
            # Regla clave: solo puede ser el expositor alguien que apareció DESPUÉS
            # de perderlo. Una persona seguida a la vez que el expositor es otra.
            if pista.creada < perdido_desde - 0.2 or not pista.vista_este_cuadro:
                pista.racha_reid = 0
                continue
            j = persona_de_pista.get(pid)
            sim = similitud_apariencia(self._hist_expositor, hists[j]) if j is not None else None
            razon = pista.escala / max(self._escala_expositor or pista.escala, 1e-6)
            if sim is not None and sim >= self.umbral_reid and 0.5 <= razon <= 2.0:
                pista.racha_reid += 1
            else:
                pista.racha_reid = 0

            if pista.racha_reid >= self.frames_confirmacion_reid:
                del self._pistas[self.id_expositor]
                self.id_expositor = pid
                pista.racha_reid = 0
                pista.reiniciar_gesto()
                return

    # ----------------------------------------------------------- gesto RF4
    def _estado_gesto(self, persona: DatosPersona, manos_lado: Dict[str, object]) -> Tuple[str, bool]:
        """
        Retorna (estado, palma_confirmada) con estado en:
          'valido'   brazo arriba + palma abierta confirmada
          'neutro'   brazo arriba pero la mano no se pudo ver (frecuente a 5 m)
          'invalido' brazo abajo, o brazo arriba con la mano cerrada
        """
        neutro = False
        for nombre, _, _, _ in LADOS:
            if not brazo_levantado(persona, nombre, self.margen_brazo):
                continue
            mano = manos_lado.get(nombre)
            if mano is None:
                neutro = True
            elif es_palma_abierta_arriba(mano):
                return "valido", True
        if neutro:
            return ("neutro" if self.requiere_palma else "valido"), False
        return "invalido", False

    def _evaluar_gestos(self, personas, manos_por_persona, persona_de_pista: Dict[int, int], t: float) -> None:
        if self.id_expositor is not None and not self.permitir_cambio_expositor:
            return

        completados: List[Tuple[float, int]] = []
        for pid, pista in self._pistas.items():
            if pid == self.id_expositor:
                continue
            j = persona_de_pista.get(pid)
            if j is None:
                # No se ve este cuadro: se tolera un corte breve
                if pista.gesto_inicio is not None and t - pista.gesto_ultimo_valido > self.tolerancia_interrupcion_s:
                    pista.reiniciar_gesto()
                continue

            estado, palma = self._estado_gesto(personas[j], manos_por_persona.get(j, {}))
            if estado in ("valido", "neutro"):
                if pista.gesto_inicio is None:
                    pista.gesto_inicio = t
                pista.gesto_ultimo_valido = t
                pista.gesto_frames += 1
                pista.gesto_frames_palma += int(palma)
            elif pista.gesto_inicio is not None and t - pista.gesto_ultimo_valido > self.tolerancia_interrupcion_s:
                pista.reiniciar_gesto()

            if pista.gesto_inicio is not None and self._gesto_completo(pista, t):
                completados.append((pista.gesto_inicio, pid))

        if completados:
            completados.sort()  # gana quien empezó primero
            self._fijar_expositor(completados[0][1])

    def _fraccion_palma(self, pista: PistaPersona) -> float:
        return pista.gesto_frames_palma / max(pista.gesto_frames, 1)

    def _gesto_completo(self, pista: PistaPersona, t: float) -> bool:
        if t - pista.gesto_inicio < self.duracion_inicio_s:
            return False
        if not self.requiere_palma:
            return True
        return pista.gesto_frames_palma >= 1 and self._fraccion_palma(pista) >= self.min_fraccion_palma

    def _progreso(self, pista: PistaPersona, t: float) -> float:
        if pista.gesto_inicio is None:
            return 0.0
        p = min(1.0, (t - pista.gesto_inicio) / max(self.duracion_inicio_s, 1e-6))
        if self.requiere_palma and p >= 1.0 and not self._gesto_completo(pista, t):
            p = 0.99  # tiempo cumplido pero falta confirmar la palma abierta
        return p

    def _fijar_expositor(self, pid: int) -> None:
        pista = self._pistas[pid]
        self.id_expositor = pid
        self._hist_expositor = None if pista.histograma is None else pista.histograma.copy()
        self._escala_expositor = pista.escala
        for otra in self._pistas.values():
            otra.reiniciar_gesto()
            otra.racha_reid = 0

    # ------------------------------------------------------------- resultado
    def _construir_resultado(self, personas, hists, manos_por_persona, persona_de_pista, t) -> ResultadoSeguimiento:
        res = ResultadoSeguimiento()
        for pid, pista in self._pistas.items():
            prog = self._progreso(pista, t)
            if prog > 0 and pid != self.id_expositor:
                res.candidatos.append(Candidato(pid, prog, pista.persona.caja, pista.gesto_frames_palma > 0))
        res.progreso_inicio = max((c.progreso for c in res.candidatos), default=0.0)

        if self.id_expositor is None:
            return res

        pista = self._pistas[self.id_expositor]
        res.id_expositor = self.id_expositor
        res.progreso_inicio = 1.0
        res.posicion = tuple(float(v) for v in pista.kalman.posicion)
        res.tiempo_perdido_s = 0.0 if pista.vista_este_cuadro else t - pista.ultimo_visto

        if pista.vista_este_cuadro:
            j = persona_de_pista[self.id_expositor]
            res.estado = EstadoSeguimiento.SIGUIENDO
            res.expositor = personas[j]
            res.caja = personas[j].caja
            res.manos_expositor = list(manos_por_persona.get(j, {}).values())
            sim = similitud_apariencia(self._hist_expositor, hists[j])
            res.similitud_apariencia = sim
            # Actualizar la apariencia lentamente, solo si no se superpone con otra persona
            if hists[j] is not None:
                solapado = any(iou(personas[j].caja, p.caja) > 0.15 for k, p in enumerate(personas) if k != j)
                if self._hist_expositor is None:
                    self._hist_expositor = hists[j].copy()
                elif not solapado and (sim is None or sim >= self.umbral_apariencia):
                    self._hist_expositor = 0.95 * self._hist_expositor + 0.05 * hists[j]
            self._escala_expositor = pista.escala
        else:
            ancho = pista.persona.caja[2]
            alto = pista.persona.caja[3]
            res.caja = (res.posicion[0] - ancho / 2, res.posicion[1] - alto / 2, ancho, alto)
            res.estado = (
                EstadoSeguimiento.OCLUIDO
                if res.tiempo_perdido_s <= self.tiempo_ocultamiento_s
                else EstadoSeguimiento.REIDENTIFICANDO
            )
        return res
