"""
Pruebas del seguimiento del expositor (RF4) con personas sintéticas.

Cada "persona" es un esqueleto de MediaPipe Pose simulado y su torso se pinta
de un color en un frame artificial, para ejercitar también la apariencia.
Se simula un video a 30 fps.
"""

import sys
import unittest
from pathlib import Path

import cv2
import numpy as np

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ / "src" / "captura"))

from seguimiento_expositor import DatosPersona, EstadoSeguimiento, SeguidorExpositor

FPS = 30.0
ANCHO, ALTO = 1280, 720
ROJO, AZUL, VERDE = (30, 30, 200), (200, 60, 30), (40, 180, 40)


def persona(cx, cy=300.0, s=70.0, brazo_arriba=False):
    """Esqueleto simple: (cx, cy) = punto medio entre hombros; s = ancho de hombros."""
    lm = np.tile([cx, cy], (33, 1)).astype(float)
    vis = np.ones(33)
    lm[0] = (cx, cy - 0.8 * s)
    lm[11], lm[12] = (cx + s / 2, cy), (cx - s / 2, cy)
    lm[13], lm[15] = (cx + s / 2, cy + 0.8 * s), (cx + s / 2, cy + 1.5 * s)
    lm[14], lm[16] = (cx - s / 2, cy + 0.8 * s), (cx - s / 2, cy + 1.5 * s)
    lm[23], lm[24] = (cx + 0.4 * s, cy + 1.5 * s), (cx - 0.4 * s, cy + 1.5 * s)
    lm[25], lm[26] = (cx + 0.4 * s, cy + 2.3 * s), (cx - 0.4 * s, cy + 2.3 * s)
    lm[27], lm[28] = (cx + 0.4 * s, cy + 3.1 * s), (cx - 0.4 * s, cy + 3.1 * s)
    if brazo_arriba:
        lm[13], lm[15] = (cx + 0.6 * s, cy - 0.6 * s), (cx + 0.65 * s, cy - 1.3 * s)
    return DatosPersona(lm, vis)


class ManoFalsa:
    def __init__(self, muneca, abierta=True, s=70.0):
        x, y = muneca
        self.es_mano_abierta = abierta
        self.puntos_px = [(int(x), int(y))] * 21
        self.puntos_px[12] = (int(x), int(y - (0.8 if abierta else 0.2) * s))


def mano_en(p, abierta=True):
    return ManoFalsa(p.landmarks[15], abierta, p.escala)


def frame_con(personas_colores):
    img = np.full((ALTO, ANCHO, 3), 128, np.uint8)
    for p, color in personas_colores:
        torso = p.landmarks[[11, 12, 24, 23]].astype(np.int32)
        cv2.fillConvexPoly(img, torso, color)
    return img


class Simulador:
    def __init__(self, **kw):
        kw.setdefault("duracion_inicio_s", 10.0)
        self.seg = SeguidorExpositor(**kw)
        self.t = 0.0

    def paso(self, personas_colores, manos=()):
        personas = [p for p, _ in personas_colores]
        res = self.seg.actualizar(personas, list(manos), timestamp=self.t, frame_bgr=frame_con(personas_colores))
        self.t += 1.0 / FPS
        return res

    def durante(self, segundos, generador):
        res = None
        for _ in range(int(round(segundos * FPS))):
            res = self.paso(*generador(self.t))
        return res

    def fijar_expositor(self, x=300.0, color=ROJO, otros=()):
        """A levanta la palma 10.5 s mientras los demás están quietos."""
        def gen(t):
            a = persona(x, brazo_arriba=True)
            return [(a, color)] + list(otros), [mano_en(a)]
        res = self.durante(10.5, gen)
        assert res.estado == EstadoSeguimiento.SIGUIENDO, res.estado
        return res


class TestIdentificacionRF4(unittest.TestCase):
    def test_solo_quien_hace_rf4_es_expositor(self):
        sim = Simulador()

        def gen(t):
            a = persona(300, brazo_arriba=True)   # palma abierta arriba
            b = persona(700, brazo_arriba=True)   # brazo arriba pero puño cerrado
            c = persona(1000)                     # quieto
            return [(a, ROJO), (b, AZUL), (c, VERDE)], [mano_en(a), mano_en(b, abierta=False)]

        res = sim.durante(9.0, gen)
        self.assertEqual(res.estado, EstadoSeguimiento.BUSCANDO)
        self.assertAlmostEqual(res.progreso_inicio, 0.9, delta=0.05)

        res = sim.durante(1.5, gen)
        self.assertEqual(res.estado, EstadoSeguimiento.SIGUIENDO)
        self.assertAlmostEqual(res.posicion[0], 300, delta=10)

    def test_tolera_cortes_breves_a_distancia(self):
        """La mano solo se distingue 40% del tiempo y la persona desaparece 0.5 s."""
        sim = Simulador()

        def gen(t):
            a = persona(300, brazo_arriba=True)
            if 4.0 <= t < 4.5:
                return [], []
            mano = [mano_en(a)] if int(t * 10) % 5 < 2 else []
            return [(a, ROJO)], mano

        res = sim.durante(10.6, gen)
        self.assertEqual(res.estado, EstadoSeguimiento.SIGUIENDO)

    def test_no_completa_si_nunca_se_ve_la_palma(self):
        sim = Simulador()
        res = sim.durante(12.0, lambda t: ([(persona(300, brazo_arriba=True), ROJO)], []))
        self.assertEqual(res.estado, EstadoSeguimiento.BUSCANDO)
        self.assertAlmostEqual(res.progreso_inicio, 0.99, delta=1e-6)

    def test_modo_sin_palma_acepta_brazo_levantado(self):
        sim = Simulador(requiere_palma=False)
        res = sim.durante(10.5, lambda t: ([(persona(300, brazo_arriba=True), ROJO)], []))
        self.assertEqual(res.estado, EstadoSeguimiento.SIGUIENDO)

    def test_reinicia_si_cierra_la_mano(self):
        sim = Simulador()

        def gen(t):
            a = persona(300, brazo_arriba=True)
            return [(a, ROJO)], [mano_en(a, abierta=t < 5.0)]

        res = sim.durante(7.0, gen)
        self.assertEqual(res.progreso_inicio, 0.0)


class TestSeguimiento(unittest.TestCase):
    def test_sigue_al_bajar_la_mano_y_caminar(self):
        b = (persona(900), AZUL)
        sim = Simulador()
        sim.fijar_expositor(300, otros=[b])
        t0 = sim.t

        def gen(t):  # camina 300 px en 3 s con la mano abajo
            a = persona(300 + 100 * (t - t0))
            return [(a, ROJO), b], []

        res = sim.durante(3.0, gen)
        self.assertEqual(res.estado, EstadoSeguimiento.SIGUIENDO)
        self.assertAlmostEqual(res.posicion[0], 600, delta=15)

    def test_cruce_con_otra_persona(self):
        sim = Simulador()
        sim.fijar_expositor(300, otros=[(persona(900), AZUL)])
        t0 = sim.t

        def gen(t):  # A va a la derecha, B a la izquierda; al cruzarse B tapa a A
            xa = 300 + 150 * (t - t0)
            xb = 900 - 150 * (t - t0)
            a, b = persona(xa), persona(xb)
            if abs(xa - xb) < 60:
                return [(b, AZUL)], []
            return [(a, ROJO), (b, AZUL)], []

        res = sim.durante(4.0, gen)
        self.assertEqual(res.estado, EstadoSeguimiento.SIGUIENDO)
        self.assertAlmostEqual(res.posicion[0], 900, delta=20)  # sigue a A, no a B (que está en 300)

    def test_oclusion_breve_y_reaparicion_cercana(self):
        sim = Simulador()
        id_a = sim.fijar_expositor(300).id_expositor
        res = sim.durante(1.5, lambda t: ([], []))
        self.assertEqual(res.estado, EstadoSeguimiento.OCLUIDO)
        res = sim.durante(0.5, lambda t: ([(persona(380), ROJO)], []))
        self.assertEqual(res.estado, EstadoSeguimiento.SIGUIENDO)
        self.assertEqual(res.id_expositor, id_a)

    def test_no_toma_a_otra_persona_en_su_lugar(self):
        sim = Simulador()
        sim.fijar_expositor(300)
        sim.durante(0.5, lambda t: ([], []))
        res = sim.durante(3.0, lambda t: ([(persona(310), AZUL)], []))  # otra ropa, mismo lugar
        self.assertNotEqual(res.estado, EstadoSeguimiento.SIGUIENDO)

    def test_otra_persona_ya_seguida_no_lo_reemplaza(self):
        """Alguien con ropa parecida que ya estaba en escena no hereda el control."""
        otro = (persona(900), (40, 40, 190))  # casi el mismo rojo
        sim = Simulador()
        sim.fijar_expositor(300, otros=[otro])
        res = sim.durante(5.0, lambda t: ([otro], []))
        self.assertNotEqual(res.estado, EstadoSeguimiento.SIGUIENDO)

    def test_reidentifica_lejos_con_la_misma_ropa(self):
        sim = Simulador()
        id_a = sim.fijar_expositor(300).id_expositor
        res = sim.durante(4.0, lambda t: ([], []))
        self.assertEqual(res.estado, EstadoSeguimiento.REIDENTIFICANDO)
        res = sim.durante(0.5, lambda t: ([(persona(1000), ROJO)], []))
        self.assertEqual(res.estado, EstadoSeguimiento.SIGUIENDO)
        self.assertNotEqual(res.id_expositor, None)
        self.assertAlmostEqual(res.posicion[0], 1000, delta=10)
        self.assertIsNotNone(id_a)

    def test_se_libera_tras_tiempo_maximo(self):
        sim = Simulador(tiempo_max_perdida_s=6.0)
        sim.fijar_expositor(300)
        res = sim.durante(6.5, lambda t: ([], []))
        self.assertEqual(res.estado, EstadoSeguimiento.BUSCANDO)
        self.assertIsNone(res.id_expositor)

    def test_entrega_solo_las_manos_del_expositor(self):
        b = persona(900, brazo_arriba=True)
        sim = Simulador()
        sim.fijar_expositor(300, otros=[(b, AZUL)])
        a = persona(300, brazo_arriba=True)
        mano_a, mano_b = mano_en(a), mano_en(b)
        res = sim.paso([(a, ROJO), (b, AZUL)], [mano_a, mano_b])
        self.assertEqual(len(res.manos_expositor), 1)
        self.assertIs(res.manos_expositor[0], mano_a)
        self.assertTrue(sim.seg.es_mano_del_expositor(mano_a))
        self.assertFalse(sim.seg.es_mano_del_expositor(mano_b))


if __name__ == "__main__":
    unittest.main()
