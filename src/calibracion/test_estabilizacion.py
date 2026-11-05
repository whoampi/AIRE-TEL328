"""Pruebas sin cámara ni GUI de la integración T2.1.1."""

import math
import statistics
import unittest

from estabilizacion_puntero import EstabilizadorPuntero, mapear_a_pantalla


class PruebasEstabilizacion(unittest.TestCase):
    def test_reduce_ruido_en_apuntado_fijo(self):
        estabilizador = EstabilizadorPuntero()
        entrada = [500 + 6 * (-1) ** i for i in range(180)]
        salida = [estabilizador.actualizar((x, 300), i / 30)[0]
                  for i, x in enumerate(entrada)]
        self.assertLess(statistics.pstdev(salida[30:]),
                        statistics.pstdev(entrada[30:]) * 0.5)

    def test_no_arrastra_trayectoria_al_recuperar(self):
        for perdida in (None, "postura", "pausa", "identidad", "tiempo"):
            with self.subTest(perdida=perdida):
                e = EstabilizadorPuntero()
                e.actualizar((100, 100), 1, identidad="Derecha")
                if perdida is None:
                    self.assertIsNone(e.actualizar(None, 1.02))
                elif perdida == "postura":
                    self.assertIsNone(e.actualizar((150, 150), 1.02, activo=False))
                t = 2 if perdida == "pausa" else (0.9 if perdida == "tiempo" else 1.1)
                identidad = "Izquierda" if perdida == "identidad" else "Derecha"
                self.assertEqual(e.actualizar((900, 700), t, identidad=identidad), (900, 700))

    def test_rechaza_no_finitos_y_recupera(self):
        e = EstabilizadorPuntero()
        e.actualizar((100, 100), 1)
        self.assertIsNone(e.actualizar((math.nan, 100), 1.1))
        self.assertEqual(e.actualizar((800, 600), 1.2), (800, 600))

    def test_mapeo_esquinas_espejo_y_limites(self):
        self.assertEqual(mapear_a_pantalla((0, 0), (640, 480), (1920, 1080)), (1919, 0))
        self.assertEqual(mapear_a_pantalla((639, 479), (640, 480), (1920, 1080)), (0, 1079))
        self.assertEqual(mapear_a_pantalla((-50, 900), (640, 480), (1920, 1080), False), (0, 1079))

    def test_parametros_invalidos(self):
        for kwargs in ({"min_cutoff": 0}, {"beta": -1}, {"beta": math.nan}):
            with self.assertRaises(ValueError):
                EstabilizadorPuntero(**kwargs)


if __name__ == "__main__":
    unittest.main()
