"""
Pruebas unitarias automatizadas para T2.2.3 (IntegradorPunteroEnVivo)
y T3.2.1 (SeguimientoExpositorRF4 y generación de Tabla de Resultados).
No requieren cámara física ni servidor gráfico.
"""

from dataclasses import dataclass
from pathlib import Path
import sys
import math

DIR_RAIZ = Path(__file__).resolve().parents[1]
for sub in ("src/captura", "src/gestos", "src/acciones", "src/calibracion"):
    p = str(DIR_RAIZ / sub)
    if p not in sys.path:
        sys.path.insert(0, p)

from integracion_filtro_vivo import IntegradorPunteroEnVivo
from seguimiento_expositor_rf4 import SeguimientoExpositorRF4
from evaluar_rf4_fondo import actualizar_archivos_tabla


@dataclass
class ManoMock:
    tipo_mano: str
    punta_indice: tuple
    centro_palma: tuple
    radio_palma: int
    caja: tuple
    detalle_dedos: dict
    es_mano_abierta: bool
    es_puno_cerrado: bool


def crear_mano_mock(
    cx: int,
    cy: int,
    postura: str = "PUNTERO",
    radio: int = 45,
    tipo_mano: str = "Derecha",
) -> ManoMock:
    if postura == "PUNTERO":
        dedos = {"pulgar": False, "indice": True, "medio": False, "anular": False, "menique": False}
        abierta, puno = False, False
    elif postura == "MANO_ABIERTA":
        dedos = {"pulgar": True, "indice": True, "medio": True, "anular": True, "menique": True}
        abierta, puno = True, False
    else:
        dedos = {"pulgar": False, "indice": False, "medio": False, "anular": False, "menique": False}
        abierta, puno = False, True

    return ManoMock(
        tipo_mano=tipo_mano,
        punta_indice=(cx, cy - radio),
        centro_palma=(cx, cy),
        radio_palma=radio,
        caja=(cx - radio, cy - radio, radio * 2, radio * 2),
        detalle_dedos=dedos,
        es_mano_abierta=abierta,
        es_puno_cerrado=puno,
    )


def test_t223_integrador_puntero_suaviza_y_oculta_en_reposo():
    """Valida confirmación de postura PUNTERO, reducción de jitter y ocultamiento en REPOSO."""
    integrador = IntegradorPunteroEnVivo(
        resolucion_pantalla=(1920, 1080),
        min_cutoff=1.2,
        beta=0.015,
        espejo=True,
        confirmaciones_entrada=2,
    )

    t = 1.0
    # Frame 1: aún confirmando entrada (requiere 2 cuadros consecutivos)
    m1 = crear_mano_mock(640, 360, postura="PUNTERO")
    r1 = integrador.procesar_cuadro(m1, (1280, 720), timestamp=t)
    assert r1["activo"] is False

    # Frames siguientes con ruido alrededor de (640, 360)
    salidas_x = []
    crudos_x = []
    for i in range(40):
        t += 1.0 / 30.0
        osc = 8 if i % 2 == 0 else -8
        m = crear_mano_mock(640 + osc, 360, postura="PUNTERO")
        res = integrador.procesar_cuadro(m, (1280, 720), timestamp=t)
        assert res["activo"] is True
        assert res["salida_puntero"] is not None
        if i > 10:
            crudos_x.append(res["crudo_pantalla"][0])
            salidas_x.append(res["filtrado_pantalla"][0])

    # El rango de oscilación filtrada debe ser mucho menor que el crudo
    rango_crudo = max(crudos_x) - min(crudos_x)
    rango_filtrado = max(salidas_x) - min(salidas_x)
    assert rango_filtrado < rango_crudo * 0.55

    # Al cerrar el puño (REPOSO), el puntero transparente debe ocultarse de inmediato
    t += 1.0 / 30.0
    m_reposo = crear_mano_mock(640, 360, postura="REPOSO")
    r_rep = integrador.procesar_cuadro(m_reposo, (1280, 720), timestamp=t)
    assert r_rep["activo"] is False
    assert r_rep["salida_puntero"] is None


def test_t321_seguimiento_rf4_aisla_expositor_ante_tres_personas_fondo():
    """Valida que RF4 mantenga al expositor y descarte hasta 3 personas moviéndose detrás."""
    rf4 = SeguimientoExpositorRF4(
        radio_min_enganche_px=22,
        frames_confirmacion_enganche=3,
        distancia_max_seguimiento_px=260.0,
    )

    t = 0.0
    # 1. Enganche del expositor en primer plano (radio=48) mientras hay 3 personas al fondo (radio=16..20)
    for paso in range(15):
        t += 1.0 / 30.0
        exp = crear_mano_mock(500 + paso * 4, 380, postura="MANO_ABIERTA", radio=48)
        bg1 = crear_mano_mock(200 + paso * 15, 300, postura="MANO_ABIERTA", radio=18)
        bg2 = crear_mano_mock(850 - paso * 12, 320, postura="PUNTERO", radio=16)
        bg3 = crear_mano_mock(510, 375, postura="MANO_ABIERTA", radio=17)  # Cruza detrás en (x,y)!

        res = rf4.actualizar([bg1, exp, bg2, bg3], timestamp=t)
        if paso >= 2:
            assert res.estado_rf4 == "ACTIVO"
            assert res.mano_expositor is exp
            assert len(res.manos_descartadas) == 3

    # 2. El expositor baja la mano brevemente (0.5s): las 3 personas del fondo NO deben robar el foco
    for _ in range(10):
        t += 1.0 / 30.0
        bg1 = crear_mano_mock(400, 300, postura="MANO_ABIERTA", radio=19)
        bg2 = crear_mano_mock(550, 380, postura="PUNTERO", radio=18)
        bg3 = crear_mano_mock(700, 340, postura="MANO_ABIERTA", radio=20)
        res = rf4.actualizar([bg1, bg2, bg3], timestamp=t)
        assert res.estado_rf4 == "MEMORIA_EXPOSITOR"
        assert res.mano_expositor is None
        assert len(res.manos_descartadas) == 3

    metricas = rf4.obtener_metricas_rf4()
    assert metricas["saltos_identidad_fondo"] == 0
    assert metricas["detecciones_distractores_descartadas"] >= 60


def test_t321_generacion_tabla_resultados(tmp_path: Path):
    """Valida la creación y consolidación de tabla_resultados_T3_2_1 (.csv, .md y .png)."""
    for n_pers in (1, 2, 3):
        fila = {
            "escenario": f"Escenario {n_pers} persona(s) al fondo",
            "personas_fondo": n_pers,
            "duracion_s": 14.0,
            "cuadros_totales": 420,
            "cuadros_expositor": 395,
            "retencion_expositor_pct": 94.0,
            "max_manos_escena": n_pers + 1,
            "detecciones_fondo_descartadas": n_pers * 310,
            "tasa_descarte_fondo_pct": 100.0,
            "saltos_foco_hijacks": 0,
            "falsos_positivos_fondo": 0,
            "gestos_expositor_validos": 4,
            "latencia_media_ms": 18.5,
            "cumple_rf4": "CUMPLE",
            "archivo_video": f"video_T3_2_1_{n_pers}_personas_fondo.mp4",
        }
        csv_p, md_p, png_p = actualizar_archivos_tabla(tmp_path, fila)

    assert csv_p.is_file()
    assert md_p.is_file()
    assert png_p.is_file()
    texto_md = md_p.read_text(encoding="utf-8")
    assert "Escenario 1" in texto_md and "Escenario 3" in texto_md

def test_t321_bloqueo_manual_rf4_y_recuperacion():
    """El expositor no puede ser reemplazado sin reinicio manual."""

    rf4 = SeguimientoExpositorRF4(
        radio_min_enganche_px=22,
        frames_confirmacion_enganche=3,
    )

    t = 0.0

    # 1. Identificar al expositor original.
    expositor = crear_mano_mock(
        500, 380,
        postura="MANO_ABIERTA",
        radio=48
    )

    for _ in range(3):
        t += 1 / 30
        resultado = rf4.actualizar(
            [expositor], timestamp=t
        )

    assert resultado.estado_rf4 == "ACTIVO"
    assert resultado.mano_expositor is expositor

    # 2. El expositor desaparece durante más de 10 segundos.
    t += 10.01

    resultado = rf4.actualizar([], timestamp=t)

    assert rf4.requiere_reinicio_manual is True
    assert resultado.mano_expositor is None

    # 3. Otra persona intenta tomar el control.
    # Tiene incluso el mismo tamaño y posición del expositor.
    intruso = crear_mano_mock(
        500, 380,
        postura="MANO_ABIERTA",
        radio=48
    )

    for _ in range(10):
        t += 1 / 30

        resultado = rf4.actualizar(
            [intruso], timestamp=t
        )

        assert resultado.estado_rf4 == "BLOQUEO_MANUAL"
        assert resultado.mano_expositor is None
        assert intruso in resultado.manos_descartadas

    # 4. Recuperación exclusivamente manual.
    rf4.reiniciar()

    assert rf4.requiere_reinicio_manual is False

    for _ in range(3):
        t += 1 / 30
        resultado = rf4.actualizar(
            [intruso], timestamp=t
        )

    assert resultado.estado_rf4 == "ACTIVO"
    assert resultado.mano_expositor is intruso