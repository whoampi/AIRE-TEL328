#!/usr/bin/env python3
"""
=============================================================================
PROYECTO AIRE - SISTEMA DE CONTROL GESTUAL PARA PRESENTACIONES
EXTRACCIÓN DE LANDMARKS DE LA MANO (MEDIAPIPE BLAZEHAND)
=============================================================================
Responsable (T1.1.1): Alonso

PROPÓSITO:
  Consumir la matriz RGB estandarizada entregada por el Módulo 1 (CAP),
  ejecutar la inferencia de MediaPipe BlazeHand y entregar una estructura
  de datos en Python ('DatosMano') limpia, fuertemente tipada y accesible.
  Identifica los 21 puntos anatómicos, conteo de dedos abiertos y puño
  cerrado para que el resto del equipo pueda procesar la mano directamente.
=============================================================================
"""

import os
import sys
import time
from dataclasses import dataclass, field
from typing import List, Dict, Tuple, Optional
import cv2
import numpy as np
import tempfile

# Configuración de rutas para paquetes locales y variables de entorno
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
PKG_DIR = os.path.join(BASE_DIR, "packages")
if os.path.exists(PKG_DIR) and PKG_DIR not in sys.path:
    sys.path.insert(0, PKG_DIR)

os.environ.setdefault("MPLCONFIGDIR", tempfile.gettempdir())
os.environ.setdefault("QT_LOGGING_RULES", "*=false")
os.environ.setdefault("OPENCV_LOG_LEVEL", "ERROR")
os.environ.setdefault("GLOG_minloglevel", "2")

# MediaPipe Tasks
import mediapipe as mp
from mediapipe.tasks import python as mp_python
from mediapipe.tasks.python import vision as mp_vision


# =============================================================================
# ESTRUCTURAS DE DATOS DE LA MANO (SALIDA FORMAL DEL EXTRACTOR)
# =============================================================================
@dataclass
class PuntoLandmark:
    """
    Representa un punto anatómico individual (landmark) de la mano.
    
    Atributos:
      id (int): Índice anatómico (0 a 20 según MediaPipe).
      nombre (str): Nombre anatómico legible (ej. 'INDEX_TIP', 'WRIST').
      x (int): Coordenada horizontal en píxeles (resolución nativa).
      y (int): Coordenada vertical en píxeles (resolución nativa).
      z (float): Profundidad relativa estimada por MediaPipe.
      x_norm (float): Coordenada X normalizada entre 0.0 y 1.0.
      y_norm (float): Coordenada Y normalizada entre 0.0 y 1.0.
    """
    id: int
    nombre: str
    x: int
    y: int
    z: float
    x_norm: float
    y_norm: float


@dataclass
class DatosMano:
    """
    Estructura de datos accesible que describe completamente una mano detectada.
    
    Diseñada para que cualquier compañero (Fernanda, Benjamín, Paulo) pueda
    acceder a la información de la mano sin necesidad de interactuar con MediaPipe.
    
    Atributos principales:
      tipo_mano (str): 'Derecha' o 'Izquierda'.
      confianza (float): Porcentaje de certeza de la detección (0.0 a 1.0).
      landmarks (List[PuntoLandmark]): Lista de los 21 puntos anatómicos (acceso por índice: mano.landmarks[8]).
      puntos_px (List[Tuple[int, int]]): Tuplas rápidas (x, y) de los 21 puntos.
      punta_indice (Tuple[int, int]): Coordenadas (x, y) del Landmark 8 (índice). Clave para Alonso (T1.3.2) y Paulo (T2.1.3).
      centro_palma (Tuple[int, int]): Coordenadas (x, y) del centroide de la palma. Clave para Benjamín (T1.2.2).
      radio_palma (int): Radio geométrico estimado de la palma en píxeles.
      caja (Tuple[int, int, int, int]): Bounding box (x, y, ancho, alto) en píxeles.
      dedos_abiertos (int): Cantidad de dedos abiertos detectados (0 a 5).
      nombres_dedos_abiertos (List[str]): Nombres de los dedos que están abiertos (ej: ['Índice', 'Medio']).
      detalle_dedos (Dict[str, bool]): Booleano individual para cada dedo:
                                       {'pulgar': bool, 'indice': bool, 'medio': bool, 'anular': bool, 'menique': bool}
      estado (str): Texto descriptivo del estado ('Puño Cerrado', '1 dedo abierto', ..., 'Palma Abierta (5 dedos)').
      es_puno_cerrado (bool): True si ningún dedo está extendido (0 dedos).
      es_mano_abierta (bool): True si 4 o más dedos están extendidos.
    """
    tipo_mano: str
    confianza: float
    landmarks: List[PuntoLandmark]
    puntos_px: List[Tuple[int, int]]
    punta_indice: Tuple[int, int]
    centro_palma: Tuple[int, int]
    radio_palma: int
    caja: Tuple[int, int, int, int]
    dedos_abiertos: int
    nombres_dedos_abiertos: List[str]
    detalle_dedos: Dict[str, bool]
    estado: str
    es_puno_cerrado: bool
    es_mano_abierta: bool

    def __getitem__(self, item: str):
        """Permite acceder como diccionario (compatibilidad con módulos existentes)."""
        mapeo = {
            'centro': self.centro_palma,
            'radio': self.radio_palma,
            'puntos': self.puntos_px,
            'poligono': [self.puntos_px[idx] for idx in [0, 1, 5, 9, 13, 17]],
            'lista_dedos': list(self.detalle_dedos.values()),
            'nombres_dedos': self.nombres_dedos_abiertos
        }
        if item in mapeo:
            return mapeo[item]
        if hasattr(self, item):
            return getattr(self, item)
        raise KeyError(f"DatosMano no contiene la clave: '{item}'")

    def get(self, item: str, default=None):
        """Método get seguro estilo diccionario."""
        try:
            return self[item]
        except KeyError:
            return default


# =============================================================================
# EXTRACTOR DE LANDMARKS CON MEDIAPIPE BLAZEHAND
# =============================================================================
class ExtractorLandmarks:
    """
    Extractor de puntos anatómicos y clasificador elemental de dedos abiertos.
    Optimizado para trabajar sobre el flujo matricial RGB del Módulo 1 (CAP).
    """

    # Nombres de los 21 landmarks oficiales de MediaPipe Hands
    NOMBRES_LANDMARKS = [
        "WRIST",          # 0
        "THUMB_CMC",      # 1
        "THUMB_MCP",      # 2
        "THUMB_IP",       # 3
        "THUMB_TIP",      # 4  (Punta pulgar)
        "INDEX_MCP",      # 5
        "INDEX_PIP",      # 6
        "INDEX_DIP",      # 7
        "INDEX_TIP",      # 8  (Punta índice - Puntero virtual)
        "MIDDLE_MCP",     # 9
        "MIDDLE_PIP",     # 10
        "MIDDLE_DIP",     # 11
        "MIDDLE_TIP",     # 12 (Punta medio)
        "RING_MCP",       # 13
        "RING_PIP",       # 14
        "RING_DIP",       # 15
        "RING_TIP",       # 16 (Punta anular)
        "PINKY_MCP",      # 17
        "PINKY_PIP",      # 18
        "PINKY_DIP",      # 19
        "PINKY_TIP"       # 20 (Punta meñique)
    ]

    # Constantes de conveniencia
    WRIST = 0
    THUMB_TIP = 4
    THUMB_IP = 3
    INDEX_MCP = 5
    INDEX_PIP = 6
    INDEX_TIP = 8
    MIDDLE_PIP = 10
    MIDDLE_TIP = 12
    RING_PIP = 14
    RING_TIP = 16
    PINKY_MCP = 17
    PINKY_PIP = 18
    PINKY_TIP = 20

    # Polígono perimetral de la palma
    INDICES_PALMA = [0, 1, 5, 9, 13, 17]

    # Conexiones de las articulaciones (esqueleto)
    CONEXIONES = [
        (0, 1), (1, 2), (2, 3), (3, 4),        # Pulgar
        (0, 5), (5, 6), (6, 7), (7, 8),        # Índice
        (9, 10), (10, 11), (11, 12),           # Medio
        (13, 14), (14, 15), (15, 16),          # Anular
        (0, 17), (17, 18), (18, 19), (19, 20), # Meñique
        (5, 9), (9, 13), (13, 17)              # Nudillos MCP
    ]

    def __init__(self, ruta_modelo: Optional[str] = None, max_manos: int = 2,
                 confianza_deteccion: float = 0.32, confianza_seguimiento: float = 0.32):
        """
        Inicializa el detector MediaPipe BlazeHand.
        Umbrales optimizados a 0.32 para seguimiento estable con desenfoque de movimiento.
        """
        if ruta_modelo is None:
            ruta_modelo = os.path.join(BASE_DIR, "hand_landmarker.task")

        if not os.path.exists(ruta_modelo):
            raise FileNotFoundError(
                f"[ERROR] No se encontró el archivo del modelo en: {ruta_modelo}. "
                "Asegúrate de que 'hand_landmarker.task' esté presente."
            )

        self.ruta_modelo = ruta_modelo
        self.max_manos = max_manos
        self.confianza_deteccion = confianza_deteccion
        self.confianza_seguimiento = confianza_seguimiento

        opciones_base = mp_python.BaseOptions(model_asset_path=self.ruta_modelo)
        opciones = mp_vision.HandLandmarkerOptions(
            base_options=opciones_base,
            running_mode=mp_vision.RunningMode.VIDEO,
            num_hands=self.max_manos,
            min_hand_detection_confidence=self.confianza_deteccion,
            min_hand_presence_confidence=self.confianza_deteccion,
            min_tracking_confidence=self.confianza_seguimiento
        )

        self.landmarker = mp_vision.HandLandmarker.create_from_options(opciones)
        self.tiempo_inicio = time.time()
        self.ultimo_timestamp_ms = 0

    def procesar(self, frame_imagen: np.ndarray, es_rgb: bool = True,
                 timestamp_ms: Optional[int] = None) -> List[DatosMano]:
        """
        MÉTODO PRINCIPAL DE ENTRADA / SALIDA:
        
        ENTRADA:
          frame_imagen (np.ndarray): Matriz numérica del fotograma entregado por el Módulo 1.
          es_rgb (bool): True si la imagen ya fue estandarizada en RGB por Módulo 1 (defecto True).
          timestamp_ms (int, opcional): Marca temporal en milisegundos. Si es None, se calcula automáticamente.
          
        SALIDA:
          List[DatosMano]: Lista de manos detectadas en el fotograma con todos sus puntos y dedos.
        """
        alto_orig, ancho_orig = frame_imagen.shape[:2]

        # Inferencia a 480px de ancho para latencia mínima (<25 ms en CPU)
        if ancho_orig > 480:
            escala = 480.0 / ancho_orig
            frame_inf = cv2.resize(frame_imagen, (480, int(alto_orig * escala)), interpolation=cv2.INTER_LINEAR)
        else:
            frame_inf = frame_imagen

        frame_rgb = frame_inf if es_rgb else cv2.cvtColor(frame_inf, cv2.COLOR_BGR2RGB)
        mp_image = mp.Image(image_format=mp.ImageFormat.SRGB, data=frame_rgb)

        if timestamp_ms is None:
            ts = int((time.time() - self.tiempo_inicio) * 1000)
        else:
            ts = timestamp_ms

        if ts <= self.ultimo_timestamp_ms:
            ts = self.ultimo_timestamp_ms + 1
        self.ultimo_timestamp_ms = ts

        resultado = self.landmarker.detect_for_video(mp_image, ts)
        manos_salida: List[DatosMano] = []

        if not resultado.hand_landmarks:
            return manos_salida

        for i, landmarks_mp in enumerate(resultado.hand_landmarks):
            # 1. Lateralidad
            tipo_mano = "Desconocida"
            score = 1.0
            if resultado.handedness and i < len(resultado.handedness):
                cat = resultado.handedness[i][0]
                tipo_mano = "Izquierda" if cat.category_name == "Left" else "Derecha"
                score = float(cat.score)

            # 2. Conversión a objetos PuntoLandmark con coordenadas en píxeles y normalizadas
            lista_landmarks: List[PuntoLandmark] = []
            puntos_px: List[Tuple[int, int]] = []

            for idx_punto, lm in enumerate(landmarks_mp):
                px = int(lm.x * ancho_orig)
                py = int(lm.y * alto_orig)
                nombre_p = self.NOMBRES_LANDMARKS[idx_punto] if idx_punto < len(self.NOMBRES_LANDMARKS) else f"LM_{idx_punto}"

                pt_obj = PuntoLandmark(
                    id=idx_punto,
                    nombre=nombre_p,
                    x=px,
                    y=py,
                    z=float(lm.z),
                    x_norm=float(lm.x),
                    y_norm=float(lm.y)
                )
                lista_landmarks.append(pt_obj)
                puntos_px.append((px, py))

            # 3. Punto clave de puntero (Landmark 8)
            punta_indice = puntos_px[self.INDEX_TIP]

            # 4. Región y centroide de la palma
            poligono = [puntos_px[idx] for idx in self.INDICES_PALMA]
            cx = int(np.mean([p[0] for p in poligono]))
            cy = int(np.mean([p[1] for p in poligono]))
            centro_palma = (cx, cy)

            dists = [np.hypot(p[0] - cx, p[1] - cy) for p in poligono]
            radio_palma = int(np.mean(dists)) if dists else 30

            # 5. Bounding box
            xs = [p[0] for p in puntos_px]
            ys = [p[1] for p in puntos_px]
            x_min, x_max = max(0, min(xs)), min(ancho_orig - 1, max(xs))
            y_min, y_max = max(0, min(ys)), min(alto_orig - 1, max(ys))
            caja = (x_min, y_min, x_max - x_min, y_max - y_min)

            # 6. Conteo elemental de dedos abiertos
            booleans_dedos, num_abiertos, nombres_abiertos, estado = self._evaluar_dedos(puntos_px)

            detalle = {
                "pulgar": booleans_dedos[0],
                "indice": booleans_dedos[1],
                "medio": booleans_dedos[2],
                "anular": booleans_dedos[3],
                "menique": booleans_dedos[4]
            }

            datos_mano = DatosMano(
                tipo_mano=tipo_mano,
                confianza=score,
                landmarks=lista_landmarks,
                puntos_px=puntos_px,
                punta_indice=punta_indice,
                centro_palma=centro_palma,
                radio_palma=radio_palma,
                caja=caja,
                dedos_abiertos=num_abiertos,
                nombres_dedos_abiertos=nombres_abiertos,
                detalle_dedos=detalle,
                estado=estado,
                es_puno_cerrado=(num_abiertos == 0),
                es_mano_abierta=(num_abiertos >= 4)
            )
            manos_salida.append(datos_mano)

        return manos_salida

    def _evaluar_dedos(self, puntos_px: List[Tuple[int, int]]) -> Tuple[List[bool], int, List[str], str]:
        """
        Evalúa individualmente qué dedos están extendidos.
        """
        wrist = puntos_px[self.WRIST]
        pinky_mcp = puntos_px[self.PINKY_MCP]
        index_mcp = puntos_px[self.INDEX_MCP]

        ancho_palma = max(15.0, np.hypot(index_mcp[0] - pinky_mcp[0], index_mcp[1] - pinky_mcp[1]))

        # Pulgar robusto (invariante a vista espejo y rotación)
        d_tip_pinky = np.hypot(puntos_px[self.THUMB_TIP][0] - pinky_mcp[0],
                               puntos_px[self.THUMB_TIP][1] - pinky_mcp[1])
        d_ip_pinky = np.hypot(puntos_px[self.THUMB_IP][0] - pinky_mcp[0],
                              puntos_px[self.THUMB_IP][1] - pinky_mcp[1])
        d_tip_index = np.hypot(puntos_px[self.THUMB_TIP][0] - index_mcp[0],
                               puntos_px[self.THUMB_TIP][1] - index_mcp[1])

        pulgar_abierto = bool((d_tip_pinky > d_ip_pinky * 1.10) and (d_tip_index > ancho_palma * 0.40))

        # Otros 4 dedos: comparación de distancia punta vs articulación PIP a la muñeca
        tips = [self.INDEX_TIP, self.MIDDLE_TIP, self.RING_TIP, self.PINKY_TIP]
        pips = [self.INDEX_PIP, self.MIDDLE_PIP, self.RING_PIP, self.PINKY_PIP]

        booleans = [pulgar_abierto]
        for tip_idx, pip_idx in zip(tips, pips):
            d_tip = np.hypot(puntos_px[tip_idx][0] - wrist[0], puntos_px[tip_idx][1] - wrist[1])
            d_pip = np.hypot(puntos_px[pip_idx][0] - wrist[0], puntos_px[pip_idx][1] - wrist[1])
            booleans.append(bool(d_tip > (d_pip * 1.05)))

        nombres_todos = ["Pulgar", "Índice", "Medio", "Anular", "Meñique"]
        nombres_abiertos = [nombres_todos[idx] for idx, abierto in enumerate(booleans) if abierto]
        total_abiertos = sum(booleans)

        if total_abiertos == 0:
            estado = "Puño Cerrado"
        elif total_abiertos == 5:
            estado = "Palma Abierta (5 dedos)"
        elif total_abiertos == 4:
            estado = "4 dedos abiertos"
        elif total_abiertos == 1:
            estado = "1 dedo abierto"
        else:
            estado = f"{total_abiertos} dedos abiertos"

        return booleans, total_abiertos, nombres_abiertos, estado

    def dibujar(self, frame_bgr: np.ndarray, manos: List[DatosMano]) -> np.ndarray:
        """
        Dibuja sobre el fotograma BGR el esqueleto anatómico, las articulaciones,
        los nombres iluminados de cada dedo abierto y la tarjeta informativa.
        """
        for mano in manos:
            pts = mano.puntos_px
            color_base = (0, 230, 118) if mano.tipo_mano == "Derecha" else (255, 140, 0)

            # 1. Esqueleto
            for p1_idx, p2_idx in self.CONEXIONES:
                cv2.line(frame_bgr, pts[p1_idx], pts[p2_idx], (190, 190, 190), 1, cv2.LINE_AA)

            # 2. Articulaciones de la palma
            for i in self.INDICES_PALMA:
                cv2.circle(frame_bgr, pts[i], 4, color_base, -1, cv2.LINE_AA)

            # 3. Puntas de los dedos (resaltar con halo y nombre si está abierto)
            tips_map = [
                (self.THUMB_TIP, "pulgar", "Pulgar"),
                (self.INDEX_TIP, "indice", "Índice"),
                (self.MIDDLE_TIP, "medio", "Medio"),
                (self.RING_TIP, "anular", "Anular"),
                (self.PINKY_TIP, "menique", "Meñique")
            ]

            for tip_idx, clave_dedo, nombre_visible in tips_map:
                pt = pts[tip_idx]
                esta_abierto = mano.detalle_dedos.get(clave_dedo, False)

                if esta_abierto:
                    cv2.circle(frame_bgr, pt, 8, (0, 255, 100), 2, cv2.LINE_AA)
                    cv2.circle(frame_bgr, pt, 3, (255, 255, 255), -1, cv2.LINE_AA)
                    cv2.putText(frame_bgr, nombre_visible, (pt[0] - 18, pt[1] - 12),
                                cv2.FONT_HERSHEY_SIMPLEX, 0.42, (0, 0, 0), 2, cv2.LINE_AA)
                    cv2.putText(frame_bgr, nombre_visible, (pt[0] - 18, pt[1] - 12),
                                cv2.FONT_HERSHEY_SIMPLEX, 0.42, (0, 255, 220), 1, cv2.LINE_AA)
                else:
                    cv2.circle(frame_bgr, pt, 3, (110, 110, 110), -1, cv2.LINE_AA)

            # 4. Centroide
            cv2.circle(frame_bgr, mano.centro_palma, 4, (0, 0, 255), -1, cv2.LINE_AA)

            # 5. Tarjeta informativa de dos líneas
            bx, by, bw, bh = mano.caja
            tag_x = max(10, bx)
            tag_y = max(42, by - 12)

            txt_linea1 = f"{mano.tipo_mano} ({mano.confianza*100:.0f}%) | {mano.estado}"
            txt_abiertos = ", ".join(mano.nombres_dedos_abiertos) if mano.nombres_dedos_abiertos else "Ninguno"
            txt_linea2 = f"Abiertos: {txt_abiertos}"

            ancho_tarjeta = max(260, len(txt_linea2) * 8 + 15)
            cv2.rectangle(frame_bgr, (tag_x - 4, tag_y - 28), (tag_x + ancho_tarjeta, tag_y + 16), (20, 20, 20), -1)
            cv2.rectangle(frame_bgr, (tag_x - 4, tag_y - 28), (tag_x + ancho_tarjeta, tag_y + 16), color_base, 1)

            cv2.putText(frame_bgr, txt_linea1, (tag_x, tag_y - 12),
                        cv2.FONT_HERSHEY_SIMPLEX, 0.45, (255, 255, 255), 1, cv2.LINE_AA)
            cv2.putText(frame_bgr, txt_linea2, (tag_x, tag_y + 8),
                        cv2.FONT_HERSHEY_SIMPLEX, 0.42, color_base, 1, cv2.LINE_AA)

        return frame_bgr

    def dibujar_mano(self, frame_bgr: np.ndarray, mano: DatosMano) -> np.ndarray:
        """Alias para dibujar una sola mano individual."""
        return self.dibujar(frame_bgr, [mano])

    def dibujar_palma(self, frame_bgr: np.ndarray, info_palma, resaltar_palma=True, dibujar_esqueleto=True) -> np.ndarray:
        """Alias para mantener retrocompatibilidad total con código existente."""
        if isinstance(info_palma, list):
            return self.dibujar(frame_bgr, info_palma)
        return self.dibujar(frame_bgr, [info_palma])

    def cerrar(self):
        """Libera los recursos del modelo."""
        if hasattr(self, 'landmarker') and self.landmarker is not None:
            self.landmarker.close()


# =============================================================================
# PRUEBA RÁPIDA DE IMPORTACIÓN
# =============================================================================
if __name__ == "__main__":
    print("[LANDMARKS] Verificando ExtractorLandmarks...")
    extractor = ExtractorLandmarks()
    print("[LANDMARKS] [EXITO] Modelo MediaPipe inicializado correctamente.")
    extractor.cerrar()
