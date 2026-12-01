"""T2.1.3: pruebas sintéticas sin cámara, MediaPipe ni escritorio."""

import json
from pathlib import Path
import tempfile
import unittest

from src.calibracion.homography import HomographyCalibrator
from src.calibracion.puntero_calibrado import PunteroCalibrado, cargar_calibracion


class TestPunteroCalibrado(unittest.TestCase):
    def setUp(self):
        self.calib = HomographyCalibrator(1000, 800)
        self.calib.camera_width, self.calib.camera_height = 640, 480
        self.calib.set_points([(100, 100), (500, 100), (500, 400), (100, 400)])
        self.flujo = PunteroCalibrado(self.calib)

    def test_centro_y_esquinas(self):
        for punto, esperado in [((100, 100), (0, 0)), ((500, 400), (999, 799)),
                                ((300, 250), (500, 400))]:
            self.flujo.estabilizador.reiniciar()
            salida = self.flujo.actualizar(punto, (640, 480), 1)
            for real, valor in zip(salida, esperado):
                self.assertAlmostEqual(real, valor, places=3)

    def test_filtra_despues_de_homografia(self):
        self.flujo.actualizar((200, 200), (640, 480), 1)
        salida = self.flujo.actualizar((300, 250), (640, 480), 1.03)
        self.assertTrue(250 < salida[0] < 500)
        self.assertTrue(800 / 3 < salida[1] < 400)

    def test_oculta_y_reinicia(self):
        for punto, activo in [(None, True), ((50, 50), True),
                               ((float('nan'), 250), True), ((300, 250), False)]:
            self.flujo.actualizar((200, 200), (640, 480), 1)
            self.assertIsNone(self.flujo.actualizar(punto, (640, 480), 1.03, activo))
            self.assertEqual(self.flujo.actualizar((300, 250), (640, 480), 1.06), (500, 400))

    def test_pegar_bordes_recorta_a_la_pantalla(self):
        flujo = PunteroCalibrado(self.calib, pegar_bordes=True)
        for punto, esperado in [((50, 250), (0, 400)), ((600, 250), (999, 400)),
                                ((300, 20), (500, 0)), ((620, 470), (999, 799))]:
            flujo.estabilizador.reiniciar()
            salida = flujo.actualizar(punto, (640, 480), 1)
            for real, valor in zip(salida, esperado):
                self.assertAlmostEqual(real, valor, places=3)

    def test_pegar_bordes_descarta_mas_alla_de_la_linea_de_fuga(self):
        calib = HomographyCalibrator(1000, 800)
        calib.camera_width, calib.camera_height = 1600, 480
        # Trapecio: los bordes superior e inferior se juntan en x = 1300.
        calib.set_points([(100, 100), (500, 150), (500, 350), (100, 400)])
        flujo = PunteroCalibrado(calib, pegar_bordes=True)
        self.assertIsNotNone(flujo.actualizar((800, 250), (1600, 480), 1))
        flujo.estabilizador.reiniciar()
        self.assertIsNone(flujo.actualizar((1400, 250), (1600, 480), 1))

    def test_rechaza_resolucion_distinta(self):
        with self.assertRaises(ValueError):
            self.flujo.actualizar((300, 250), (1280, 720), 1)

    def test_json_de_t212(self):
        with tempfile.TemporaryDirectory() as carpeta:
            ruta = Path(carpeta) / 'calibracion.json'
            self.assertTrue(self.calib.save_to_file(str(ruta)))
            cargada = cargar_calibracion(ruta)
            self.assertEqual(cargada.transform_point(300, 250), (500, 400))
            datos = json.loads(ruta.read_text())
            for clave, valor in [('homography_matrix', [[0]*3]*3), ('camera_width', None)]:
                roto = dict(datos, **{clave: valor})
                ruta.write_text(json.dumps(roto))
                with self.assertRaises(ValueError):
                    cargar_calibracion(ruta)

    def test_json_ausente_o_invalido(self):
        with tempfile.TemporaryDirectory() as carpeta:
            ruta = Path(carpeta) / 'calibracion.json'
            with self.assertRaises(ValueError):
                cargar_calibracion(ruta)
            ruta.write_text('{')
            with self.assertRaises(ValueError):
                cargar_calibracion(ruta)


if __name__ == '__main__':
    unittest.main()
