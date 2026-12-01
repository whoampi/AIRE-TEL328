
"""
AIRE - T2.1.4: Proyección de 4 marcadores ArUco.

Muestra los marcadores 0, 1, 2 y 3 en las cuatro esquinas
de la TV, para permitir la calibración automática con T2.1.5.
"""

import argparse
import cv2
import numpy as np
import os
import sys


def obtener_pantallas():
    """Detecta las pantallas conectadas al computador."""

    import PyQt5

    # Utilizar los plugins Qt de PyQt5.
    os.environ["QT_QPA_PLATFORM_PLUGIN_PATH"] = os.path.join(
        os.path.dirname(PyQt5.__file__),
        "Qt5",
        "plugins"
    )

    from PyQt5.QtWidgets import QApplication

    app = QApplication.instance()

    if app is None:
        app = QApplication([sys.argv[0]])

    return app, app.screens()


def generar_marcador(diccionario, identificador, tamano):
    if hasattr(cv2.aruco, "generateImageMarker"):
        return cv2.aruco.generateImageMarker(
            diccionario, identificador, tamano
        )

    marcador = np.zeros((tamano, tamano), dtype=np.uint8)
    cv2.aruco.drawMarker(
        diccionario, identificador, tamano, marcador, 1
    )
    return marcador


def crear_pantalla(ancho, alto, tamano, margen):
    diccionario = cv2.aruco.getPredefinedDictionary(
        cv2.aruco.DICT_4X4_50
    )

    pantalla = np.full((alto, ancho, 3), 255, dtype=np.uint8)

    # Orden: superior izquierda, superior derecha,
    # inferior derecha, inferior izquierda.
    posiciones = {
        0: (margen, margen),
        1: (ancho - margen - tamano, margen),
        2: (ancho - margen - tamano, alto - margen - tamano),
        3: (margen, alto - margen - tamano),
    }

    for identificador, (x, y) in posiciones.items():
        marcador = generar_marcador(
            diccionario, identificador, tamano
        )

        marcador_color = cv2.cvtColor(
            marcador, cv2.COLOR_GRAY2BGR
        )

        pantalla[y:y + tamano, x:x + tamano] = marcador_color

    return pantalla


def main():
    parser = argparse.ArgumentParser(
        description="Proyección ArUco para AIRE - T2.1.4"
    )

    parser.add_argument("--pantalla", type=int, default=0,
                    help="Pantalla donde se proyectarán los marcadores (0 = principal)")

    parser.add_argument("--ancho", type=int, default=None)
    parser.add_argument("--alto", type=int, default=None)
    parser.add_argument("--x", type=int, default=None)
    parser.add_argument("--y", type=int, default=None)

    parser.add_argument("--tamano", type=int, default=180)
    parser.add_argument("--margen", type=int, default=25)

    args = parser.parse_args()
    # Detectar las pantallas disponibles.
    app_pantallas, pantallas = obtener_pantallas()

    if not pantallas:
        parser.error("No se detectaron pantallas disponibles.")

    print("\n=== PANTALLAS DISPONIBLES ===")

    for i, pantalla in enumerate(pantallas):
        geo = pantalla.geometry()

        print(
            f"{i}: {pantalla.name()} | "
            f"{geo.width()}x{geo.height()} | "
            f"Posición: ({geo.x()}, {geo.y()})"
        )

    if args.pantalla < 0 or args.pantalla >= len(pantallas):
        parser.error("El índice de pantalla seleccionado no existe.")

    pantalla_seleccionada = pantallas[args.pantalla]
    geometria = pantalla_seleccionada.geometry()

    # Utilizar automáticamente las dimensiones de la pantalla.
    ancho = args.ancho if args.ancho is not None else geometria.width()
    alto = args.alto if args.alto is not None else geometria.height()

    # Obtener la posición real de la pantalla.
    x = args.x if args.x is not None else geometria.x()
    y = args.y if args.y is not None else geometria.y()

    print(f"\nPantalla seleccionada: {pantalla_seleccionada.name()}")
    print(f"Resolución: {ancho}x{alto}")
    print(f"Posición: ({x}, {y})")

    if (2 * args.margen + args.tamano > min(ancho, alto)):
        parser.error("El tamaño de los marcadores es demasiado grande.")

    pantalla = crear_pantalla(
        ancho,
        alto,
        args.tamano,
        args.margen
    )

    ventana = "AIRE - Calibracion ArUco T2.1.4"

    cv2.namedWindow(ventana, cv2.WINDOW_NORMAL)
    cv2.imshow(ventana, pantalla)
    cv2.waitKey(200)

    # Posicionar la ventana en la pantalla seleccionada y ajustarla al tamaño de la pantalla.
    cv2.moveWindow(ventana, x, y)
    cv2.resizeWindow(ventana, ancho, alto)
    cv2.waitKey(200)

    cv2.setWindowProperty(
        ventana,
        cv2.WND_PROP_FULLSCREEN,
        cv2.WINDOW_FULLSCREEN
    )

    print("=== AIRE: PROYECCION ARUCO ===")
    print("Marcadores proyectados: 0, 1, 2 y 3")
    print("Diccionario: DICT_4X4_50")
    print(f"Resolucion: {ancho}x{alto}")
    print("Presiona ESC o Q para cerrar.")

    while True:
        tecla = cv2.waitKey(50) & 0xFF

        if tecla in (ord("q"), 27):
            break

    cv2.destroyAllWindows()


if __name__ == "__main__":
    main()
