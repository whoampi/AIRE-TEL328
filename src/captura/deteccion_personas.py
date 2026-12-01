"""
AIRE - Detección de personas (MediaPipe Pose) y de manos a distancia
Responsable: Alonso Toro

Pensado para una cámara a 4-6 m del expositor:

- `DetectorPersonas`: MediaPipe Pose Landmarker con varias personas a la vez
  (`num_poses`). Además del frame completo puede revisar regiones ampliadas
  (el expositor ya seguido, o un mosaico izquierda/derecha para salas
  grandes) porque a 5 m una persona ocupa pocos píxeles.
- `DetectorManosRecorte`: a esa distancia una mano mide ~20-40 px y MediaPipe
  Hands sobre el frame completo (que además se reduce a 480 px) casi no la ve.
  Por eso se recorta un cuadrado alrededor de la muñeca que entrega Pose, se
  amplía a 256 px y ahí se corre Hands. El resultado es un `DatosMano` normal
  (mismo formato que `ExtractorLandmarks`), en coordenadas del frame completo.

Modelo necesario (no se versiona):
  curl -L -o src/captura/pose_landmarker_full.task \
    https://storage.googleapis.com/mediapipe-models/pose_landmarker/pose_landmarker_full/float16/latest/pose_landmarker_full.task
"""

import os
from typing import List, Optional, Sequence, Tuple

import cv2
import numpy as np

import mediapipe as mp
from mediapipe.tasks import python as mp_python
from mediapipe.tasks.python import vision as mp_vision

from extraccion_landmarks import DatosMano, ExtractorLandmarks, PuntoLandmark
from seguimiento_expositor import LADOS, DatosPersona, iou

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
URL_MODELO_POSE = (
    "https://storage.googleapis.com/mediapipe-models/pose_landmarker/"
    "pose_landmarker_full/float16/latest/pose_landmarker_full.task"
)

Region = Tuple[int, int, int, int]  # (x, y, ancho, alto)


def _recortar_region(region: Sequence[float], ancho: int, alto: int) -> Optional[Region]:
    x, y, w, h = region
    x0, y0 = max(0, int(round(x))), max(0, int(round(y)))
    x1, y1 = min(ancho, int(round(x + w))), min(alto, int(round(y + h)))
    if x1 - x0 < 16 or y1 - y0 < 16:
        return None
    return x0, y0, x1 - x0, y1 - y0


def ampliar_caja(caja: Sequence[float], factor: float) -> Tuple[float, float, float, float]:
    """Agranda una caja (x, y, w, h) alrededor de su centro."""
    x, y, w, h = caja
    cx, cy = x + w / 2, y + h / 2
    w2, h2 = w * factor, h * factor
    return cx - w2 / 2, cy - h2 / 2, w2, h2


# =============================================================================
# Personas
# =============================================================================
class DetectorPersonas:
    def __init__(self, ruta_modelo: Optional[str] = None, max_personas: int = 4, confianza: float = 0.4):
        if ruta_modelo is None:
            ruta_modelo = os.path.join(BASE_DIR, "pose_landmarker_full.task")
        if not os.path.exists(ruta_modelo):
            raise FileNotFoundError(
                f"No se encontró el modelo de Pose en {ruta_modelo}. Descárgalo con:\n"
                f"  curl -L -o {ruta_modelo} {URL_MODELO_POSE}"
            )
        opciones = mp_vision.PoseLandmarkerOptions(
            base_options=mp_python.BaseOptions(model_asset_path=ruta_modelo),
            # IMAGE: cada llamada es independiente, así se pueden revisar
            # varias regiones del mismo cuadro sin confundir al modelo.
            running_mode=mp_vision.RunningMode.IMAGE,
            num_poses=max_personas,
            min_pose_detection_confidence=confianza,
            min_pose_presence_confidence=confianza,
            output_segmentation_masks=False,
        )
        self.landmarker = mp_vision.PoseLandmarker.create_from_options(opciones)

    def _inferir(self, rgb: np.ndarray, region: Region, lado_zoom: int, desde_zoom: bool) -> List[DatosPersona]:
        x0, y0, w, h = region
        recorte = rgb[y0:y0 + h, x0:x0 + w]
        escala = lado_zoom / max(w, h)
        if desde_zoom and escala > 1.0:
            recorte = cv2.resize(recorte, (int(w * escala), int(h * escala)), interpolation=cv2.INTER_LINEAR)
        imagen = mp.Image(image_format=mp.ImageFormat.SRGB, data=np.ascontiguousarray(recorte))
        resultado = self.landmarker.detect(imagen)

        personas: List[DatosPersona] = []
        for lms in resultado.pose_landmarks or []:
            pts = np.array([[x0 + lm.x * w, y0 + lm.y * h] for lm in lms], dtype=np.float64)
            vis = np.array(
                [lm.visibility if getattr(lm, "visibility", None) is not None else 1.0 for lm in lms],
                dtype=np.float64,
            )
            # Puntos fuera de la región analizada no son confiables
            fuera = (pts[:, 0] < x0) | (pts[:, 0] > x0 + w) | (pts[:, 1] < y0) | (pts[:, 1] > y0 + h)
            vis[fuera] = np.minimum(vis[fuera], 0.2)
            personas.append(DatosPersona(pts, vis, confianza=float(np.mean(vis)), desde_zoom=desde_zoom))
        return personas

    def detectar(
        self,
        frame_bgr: np.ndarray,
        regiones_zoom: Optional[Sequence[Sequence[float]]] = None,
        mosaico: bool = False,
        lado_zoom: int = 640,
    ) -> List[DatosPersona]:
        """
        Detecta personas en el frame completo y, opcionalmente, en regiones
        ampliadas. Las detecciones duplicadas se fusionan (se prefiere la
        ampliada, que es más precisa).
        """
        alto, ancho = frame_bgr.shape[:2]
        rgb = cv2.cvtColor(frame_bgr, cv2.COLOR_BGR2RGB)
        personas = self._inferir(rgb, (0, 0, ancho, alto), lado_zoom, desde_zoom=False)

        regiones = list(regiones_zoom or [])
        if mosaico:
            mitad = int(ancho * 0.6)
            regiones += [(0, 0, mitad, alto), (ancho - mitad, 0, mitad, alto)]
        for region in regiones:
            r = _recortar_region(region, ancho, alto)
            if r is not None:
                personas += self._inferir(rgb, r, lado_zoom, desde_zoom=True)

        return self._fusionar(personas)

    @staticmethod
    def _fusionar(personas: List[DatosPersona]) -> List[DatosPersona]:
        orden = sorted(personas, key=lambda p: (p.desde_zoom, p.confianza), reverse=True)
        finales: List[DatosPersona] = []
        for p in orden:
            duplicada = any(
                np.linalg.norm(p.centro_torso - q.centro_torso) / min(p.escala, q.escala) < 0.6
                or iou(p.caja, q.caja) > 0.5
                for q in finales
            )
            if not duplicada:
                finales.append(p)
        return finales

    def cerrar(self) -> None:
        if getattr(self, "landmarker", None) is not None:
            self.landmarker.close()


# =============================================================================
# Manos a distancia (recorte ampliado alrededor de la muñeca)
# =============================================================================
class DetectorManosRecorte:
    LADO_ZOOM = 256

    def __init__(self, ruta_modelo: Optional[str] = None, confianza: float = 0.3):
        if ruta_modelo is None:
            ruta_modelo = os.path.join(BASE_DIR, "hand_landmarker.task")
        if not os.path.exists(ruta_modelo):
            raise FileNotFoundError(f"No se encontró el modelo de manos en {ruta_modelo}")
        opciones = mp_vision.HandLandmarkerOptions(
            base_options=mp_python.BaseOptions(model_asset_path=ruta_modelo),
            running_mode=mp_vision.RunningMode.IMAGE,
            num_hands=1,
            min_hand_detection_confidence=confianza,
            min_hand_presence_confidence=confianza,
        )
        self.landmarker = mp_vision.HandLandmarker.create_from_options(opciones)

    @staticmethod
    def region_mano(persona: DatosPersona, lado: str) -> Optional[Tuple[float, float, float, float]]:
        """Cuadrado donde debería estar la mano: prolongando el antebrazo más allá de la muñeca."""
        for nombre, _, ic, im in LADOS:
            if nombre != lado:
                continue
            if persona.visibilidad[im] < 0.2:
                return None
            muneca = persona.landmarks[im]
            if persona.visibilidad[ic] >= 0.2:
                antebrazo = muneca - persona.landmarks[ic]
            else:
                antebrazo = np.array([0.0, -0.8 * persona.escala])
            largo = max(float(np.linalg.norm(antebrazo)), 0.5 * persona.escala)
            centro = muneca + 0.45 * antebrazo
            lado_px = max(2.0 * largo, 1.6 * persona.escala, 120.0)
            return centro[0] - lado_px / 2, centro[1] - lado_px / 2, lado_px, lado_px
        return None

    def detectar(self, frame_bgr: np.ndarray, persona: DatosPersona, lado: str) -> Optional[DatosMano]:
        region = self.region_mano(persona, lado)
        if region is None:
            return None
        alto, ancho = frame_bgr.shape[:2]
        r = _recortar_region(region, ancho, alto)
        if r is None:
            return None
        x0, y0, w, h = r

        escala = self.LADO_ZOOM / max(w, h)
        rw, rh = max(1, int(w * escala)), max(1, int(h * escala))
        recorte = cv2.resize(frame_bgr[y0:y0 + h, x0:x0 + w], (rw, rh), interpolation=cv2.INTER_CUBIC)
        rgb = cv2.cvtColor(recorte, cv2.COLOR_BGR2RGB)
        resultado = self.landmarker.detect(mp.Image(image_format=mp.ImageFormat.SRGB, data=rgb))
        if not resultado.hand_landmarks:
            return None

        lms = resultado.hand_landmarks[0]
        # Usar el lado anatómico de Pose ('der'/'izq') evita que el modo IMAGE
        # de MediaPipe Hands parpadee Derecha<->Izquierda al girar la muñeca.
        tipo = "Derecha" if lado == "der" else "Izquierda"
        score = 1.0
        if resultado.handedness:
            cat = resultado.handedness[0][0]
            score = float(cat.score)

        # Los dedos se evalúan en el recorte ampliado (más píxeles = más estable).
        # _evaluar_dedos solo usa constantes de clase, por eso se llama sobre la clase.
        pts_zoom = [(int(lm.x * rw), int(lm.y * rh)) for lm in lms]
        dedos, n_abiertos, nombres, estado = ExtractorLandmarks._evaluar_dedos(ExtractorLandmarks, pts_zoom)

        puntos_px: List[Tuple[int, int]] = []
        landmarks: List[PuntoLandmark] = []
        for i, lm in enumerate(lms):
            px, py = int(x0 + lm.x * w), int(y0 + lm.y * h)
            puntos_px.append((px, py))
            landmarks.append(PuntoLandmark(
                id=i, nombre=ExtractorLandmarks.NOMBRES_LANDMARKS[i], x=px, y=py,
                z=float(lm.z), x_norm=px / ancho, y_norm=py / alto,
            ))

        palma = [puntos_px[i] for i in ExtractorLandmarks.INDICES_PALMA]
        cx, cy = int(np.mean([p[0] for p in palma])), int(np.mean([p[1] for p in palma]))
        radio = int(np.mean([np.hypot(p[0] - cx, p[1] - cy) for p in palma]))
        xs, ys = [p[0] for p in puntos_px], [p[1] for p in puntos_px]

        return DatosMano(
            tipo_mano=tipo,
            confianza=score,
            landmarks=landmarks,
            puntos_px=puntos_px,
            punta_indice=puntos_px[ExtractorLandmarks.INDEX_TIP],
            centro_palma=(cx, cy),
            radio_palma=max(radio, 1),
            caja=(min(xs), min(ys), max(xs) - min(xs), max(ys) - min(ys)),
            dedos_abiertos=n_abiertos,
            nombres_dedos_abiertos=nombres,
            detalle_dedos={
                "pulgar": dedos[0], "indice": dedos[1], "medio": dedos[2],
                "anular": dedos[3], "menique": dedos[4],
            },
            estado=estado,
            es_puno_cerrado=(n_abiertos == 0),
            es_mano_abierta=(n_abiertos >= 4),
        )

    def cerrar(self) -> None:
        if getattr(self, "landmarker", None) is not None:
            self.landmarker.close()


def fusionar_manos(manos_a: List[DatosMano], manos_b: List[DatosMano]) -> List[DatosMano]:
    """Une dos listas de manos quitando duplicados (misma muñeca). Prefiere `manos_b` (recortes)."""
    salida = list(manos_b)
    for m in manos_a:
        dup = any(
            np.hypot(m.puntos_px[0][0] - n.puntos_px[0][0], m.puntos_px[0][1] - n.puntos_px[0][1])
            < max(m.radio_palma, n.radio_palma, 10)
            for n in salida
        )
        if not dup:
            salida.append(m)
    return salida
