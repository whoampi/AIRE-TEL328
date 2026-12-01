"""T3.3.1: integración sintética sin cámara, GUI ni teclas reales."""
import sys
from pathlib import Path
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'src'))
from aire import ControlAire, SalidaAire, aplicar_salida
from homography import HomographyCalibrator
from keyboard_emulator import KeyboardEmulator


def mano(postura='PUNTERO', x=300, lado='Derecha'):
    dedos = dict(pulgar=False, indice=False, medio=False, anular=False, menique=False)
    if postura == 'PUNTERO':
        dedos['indice'] = True
    if postura == 'MANO_ABIERTA':
        dedos = dict.fromkeys(dedos, True)
    return SimpleNamespace(tipo_mano=lado, punta_indice=(x, 250), centro_palma=(x, 300),
        detalle_dedos=dedos, es_mano_abierta=postura == 'MANO_ABIERTA',
        es_puno_cerrado=postura == 'REPOSO')


def resultado(m=None, estado='SIGUIENDO', identidad=1):
    return SimpleNamespace(estado=estado, id_expositor=identidad,
                           manos_expositor=[] if m is None else [m])


class TestAire(unittest.TestCase):
    def setUp(self):
        self.calib = HomographyCalibrator(1000, 800)
        self.calib.camera_width, self.calib.camera_height = 640, 480
        self.calib.set_points([(100, 100), (500, 100), (500, 400), (100, 400)])
        self.control = ControlAire(self.calib)

    def paso(self, m=None, t=1, **kw):
        return self.control.procesar(resultado(m, **kw), (640, 480), t)

    def confirmar(self, m, t=1):
        return [self.paso(m, t + i * .04) for i in range(3)][-1]

    def test_puntero_confirmado_y_homografia(self):
        self.assertIsNone(self.paso(mano(), 1).punto)
        self.assertIsNone(self.paso(mano(), 1.04).punto)
        salida = self.paso(mano(), 1.08)
        self.assertEqual(salida.punto, (500, 400))
        self.assertIsNone(salida.accion)

    def test_estabiliza_punto(self):
        self.confirmar(mano())
        salida = self.paso(mano(x=340), 1.12)
        self.assertTrue(500 < salida.punto[0] < 600)

    def test_no_usa_manos_sin_autorizacion(self):
        for estado in ('BUSCANDO', 'OCLUIDO', 'REIDENTIFICANDO'):
            self.confirmar(mano())
            salida = self.paso(mano(), 2, estado=estado)
            self.assertIsNone(salida.punto)
            self.assertIsNone(salida.accion)
            self.assertEqual(salida.modo, 'REPOSO')

    def test_perdida_y_reinicio_exigen_confirmacion_nueva(self):
        self.confirmar(mano())
        self.assertIsNone(self.paso(None, 2).punto)
        self.assertIsNone(self.paso(mano(), 2.04).punto)
        self.control.reiniciar()
        self.assertIsNone(self.paso(mano(), 3).punto)

    def test_cambio_identidad_o_mano_no_arrastra_filtro(self):
        for kw, m in [({'identidad': 2}, mano(x=400)), ({}, mano(x=400, lado='Izquierda'))]:
            self.control.reiniciar()
            self.confirmar(mano())
            self.assertIsNone(self.paso(m, 2, **kw).punto)
            self.paso(m, 2.04, **kw)
            self.assertEqual(self.paso(m, 2.08, **kw).punto, (750, 400))

    def test_fuera_poligono_queda_en_borde_y_reposo_oculta(self):
        self.confirmar(mano())
        salida = self.paso(mano(x=600), 1.12)
        self.assertIsNotNone(salida.punto)
        self.assertTrue(500 < salida.punto[0] <= 999)
        for i in range(20):
            salida = self.paso(mano(x=600), 1.16 + i * .04)
        self.assertAlmostEqual(salida.punto[0], 999, delta=2)
        self.assertIsNone(self.paso(mano('REPOSO'), 2.2).punto)

    def test_ocultar_fuera_conserva_comportamiento_anterior(self):
        self.control = ControlAire(self.calib, pegar_bordes=False)
        self.confirmar(mano())
        self.assertIsNone(self.paso(mano(x=600), 1.12).punto)
        self.assertIsNone(self.paso(mano('REPOSO'), 1.16).punto)

    def test_rechaza_resolucion_incompatible(self):
        with self.assertRaises(ValueError):
            self.control.procesar(resultado(mano()), (1920, 1080), 1)

    def test_tiempo_invalido_reinicia(self):
        self.confirmar(mano())
        self.assertIsNone(self.paso(mano(), float('nan')).punto)
        self.confirmar(mano(), 2)
        self.assertIsNone(self.paso(mano(), 1).punto)

    def test_barrido_real_llega_al_teclado_simulado(self):
        for direccion, nombre in [(1, 'BARRIDO_DERECHA'), (-1, 'BARRIDO_IZQUIERDA')]:
            self.control.reiniciar()
            self.confirmar(mano('MANO_ABIERTA'))
            salidas = [self.paso(mano('MANO_ABIERTA', x=300 + direccion * 30 * i),
                                1.12 + i * .04) for i in range(5)]
            acciones = [s for s in salidas if s.accion]
            self.assertEqual([s.accion for s in acciones], [nombre])
            dispositivo = Mock()
            emulador = KeyboardEmulator(keyboard=dispositivo)
            aplicar_salida(acciones[0], teclado=emulador)
            getattr(dispositivo, 'tecla_derecha' if direccion == 1 else 'tecla_izquierda').assert_called_once()

    def test_salida_visual_y_ocultamiento(self):
        overlay, teclado = Mock(), Mock()
        aplicar_salida(SalidaAire(punto=(100.2, 200.8)), overlay, teclado)
        overlay.mover.assert_called_once_with(100, 201)
        overlay.mostrar.assert_called_once()
        teclado.ejecutar.assert_not_called()
        aplicar_salida(SalidaAire(), overlay, teclado)
        overlay.ocultar.assert_called_once()

    def test_calibracion_invoca_modulo_equipo(self):
        import aire
        with patch.object(aire, 'cargar_calibracion', return_value=self.calib), \
             patch.object(aire.subprocess, 'run') as ejecutar, \
             patch('puntero_virtual.detectar_resolucion_pantalla', return_value=(1000, 800)):
            args = SimpleNamespace(calibrar=True, video=None, cam=1, calibracion=Path('calibracion.json'))
            self.assertIs(aire.preparar_calibracion(args), self.calib)
            comando = ejecutar.call_args.args[0]
            self.assertIn('--camara', comando)
            self.assertEqual(comando[-1], '1')
            self.assertTrue(any('calibrar_esquinas.py' in a for a in comando))

    def test_prioriza_mano_puntero_si_otra_esta_en_reposo(self):
        """Si ambas manos son visibles, elegir la que apunta y no quedarse pegado en REPOSO."""
        izq_reposo = mano('REPOSO', x=200, lado='Izquierda')
        der_puntero = mano('PUNTERO', x=300, lado='Derecha')
        seg_izq = SimpleNamespace(estado='SIGUIENDO', id_expositor=1, manos_expositor=[izq_reposo])
        self.control.procesar(seg_izq, (640, 480), 1.0)

        seg_ambas = SimpleNamespace(estado='SIGUIENDO', id_expositor=1, manos_expositor=[izq_reposo, der_puntero])
        salida = [self.control.procesar(seg_ambas, (640, 480), 1.04 + i * .04) for i in range(3)][-1]
        self.assertEqual(salida.postura, 'PUNTERO')
        self.assertEqual(salida.modo, 'PUNTERO')
        self.assertEqual(salida.punto, (500, 400))

    def test_tolera_transicion_breve_sin_apagar_puntero(self):
        """1-2 frames de TRANSICION mantienen el puntero activo; el 3ro lo apaga."""
        self.confirmar(mano('PUNTERO', x=300))
        m_trans = SimpleNamespace(
            tipo_mano='Derecha', punta_indice=(305, 250), centro_palma=(305, 300),
            detalle_dedos=dict(pulgar=False, indice=True, medio=True, anular=False, menique=False),
            es_mano_abierta=False, es_puno_cerrado=False,
        )
        s1 = self.paso(m_trans, 1.12)
        s2 = self.paso(m_trans, 1.16)
        self.assertIsNotNone(s1.punto)
        self.assertIsNotNone(s2.punto)
        s3 = self.paso(m_trans, 1.20)
        self.assertIsNone(s3.punto)
        self.assertEqual(s3.modo, 'REPOSO')


if __name__ == '__main__':
    unittest.main()
