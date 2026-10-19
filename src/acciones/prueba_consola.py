#!/usr/bin/env python3
"""
Tarea: T1.3.2 (Puntero dibujado en ventana transparente sobre la presentación)
Responsable: Alonso
Referencia PDF: Sección 8 (8.1 Módulo 4: Emulación e Integración - EMU, RF2)

Propósito:
  Herramienta interactiva por terminal para probar de forma directa e inmediata
  el puntero láser virtual. Permite ingresar cualquier coordenada [x, y]
  (ej: 100, 400) y ver el láser posicionarse al instante en la pantalla,
  comprobando la transparencia, click-through y compensación de escalado.

Compatibilidad:
  - Linux (Fedora/Ubuntu, Wayland y X11)
  - Windows (10 y 11)
=============================================================================
"""

import os
import sys
import re
import time
import math

# Asegurar importación del módulo puntero_virtual
DIR_ACCIONES = os.path.dirname(os.path.abspath(__file__))
if DIR_ACCIONES not in sys.path:
    sys.path.insert(0, DIR_ACCIONES)

from puntero_virtual import PunteroVirtual


def imprimir_encabezado(puntero: PunteroVirtual):
    """Muestra el panel informativo del estado del puntero."""
    rw, rh = puntero.resolucion
    cw, ch = puntero.resolucion_canvas
    sx, sy = puntero.escala
    pos_x, pos_y = puntero.obtener_posicion()
    vis = "Visible" if puntero.esta_visible() else "Oculto"

    print("\n" + "=" * 70)
    print("  AIRE - PRUEBA INTERACTIVA DE PUNTERO LÁSER POR CONSOLA (T1.3.2)")
    print("=" * 70)
    print(f"  • Desarrollador         : Alonso Toro")
    print(f"  • Resolución de pantalla: {rw}x{rh} px")
    if cw != rw or ch != rh:
        print(f"  • Canvas interno Qt     : {cw}x{ch} px (Escalado compensado: {sx:.2f}x)")
    else:
        print(f"  • Canvas interno Qt     : {cw}x{ch} px (Escalado 1:1)")
    print(f"  • Estado actual láser   : {vis} en ({pos_x}, {pos_y})")
    print(f"  • Ventana click-through : Activa (no bloquea clics del mouse)")
    print("-" * 70)
    print("  COMANDOS DISPONIBLES:")
    print("    <x>, <y>          ➔ Mover puntero (ej: 100, 400  ó  500 300  ó  [100,400])")
    print("    norm <nx> <ny>    ➔ Coordenadas normalizadas 0.0 a 1.0 (ej: norm 0.5 0.5)")
    print("    centro / c        ➔ Mover al centro exacto de la pantalla")
    print("    esquinas          ➔ Recorrer las 4 esquinas de la pantalla")
    print("    mostrar / on      ➔ Hacer visible el láser en pantalla")
    print("    ocultar / off     ➔ Ocultar el láser de la pantalla")
    print("    radio <px>        ➔ Cambiar el radio del láser (ej: radio 32)")
    print("    captura           ➔ Generar captura de entrega (captura_puntero_t1_3_2.png)")
    print("    info              ➔ Ver resolución y coordenadas actuales")
    print("    ayuda / ?         ➔ Mostrar esta lista de comandos")
    print("    salir / q         ➔ Cerrar el puntero y salir del programa")
    print("=" * 70 + "\n")


def animar_trayectoria(puntero: PunteroVirtual, x1: int, y1: int, x2: int, y2: int, pasos: int = 50, pausa: float = 0.016):
    """Mueve el puntero suavemente entre dos puntos para apreciación visual."""
    for i in range(pasos + 1):
        t = i / float(pasos)
        px = int(x1 + (x2 - x1) * t)
        py = int(y1 + (y2 - y1) * t)
        puntero.mover(px, py)
        time.sleep(pausa)


def ejecutar_rutina_esquinas(puntero: PunteroVirtual):
    """Mueve el puntero secuencialmente por las cuatro esquinas de la pantalla."""
    rw, rh = puntero.resolucion
    margen = 80
    esquinas = [
        ("Superior Izquierda", margen, margen),
        ("Superior Derecha", rw - margen, margen),
        ("Inferior Derecha", rw - margen, rh - margen),
        ("Inferior Izquierda", margen, rh - margen),
    ]

    puntero.mostrar()
    actual_x, actual_y = puntero.obtener_posicion()

    print("  ▶ Iniciando recorrido por las 4 esquinas...")
    for nombre, ex, ey in esquinas:
        print(f"    ➔ Moviendo a {nombre} ({ex}, {ey})...")
        animar_trayectoria(puntero, actual_x, actual_y, ex, ey, pasos=40)
        actual_x, actual_y = ex, ey
        time.sleep(0.35)

    # Volver al centro
    cx, cy = rw // 2, rh // 2
    print(f"    ➔ Regresando al centro ({cx}, {cy})...")
    animar_trayectoria(puntero, actual_x, actual_y, cx, cy, pasos=40)
    print("  ✓ Recorrido de esquinas completado con éxito.")




def procesar_comando(linea: str, puntero: PunteroVirtual) -> bool:
    """
    Procesa una línea ingresada por el usuario.
    Retorna False si el usuario solicitó salir.
    """
    cmd = linea.strip()
    if not cmd:
        return True

    cmd_lower = cmd.lower()

    # Salir
    if cmd_lower in ("salir", "exit", "q", "quit"):
        return False

    # Ayuda
    if cmd_lower in ("ayuda", "help", "?"):
        imprimir_encabezado(puntero)
        return True

    # Limpiar pantalla
    if cmd_lower in ("cls", "limpiar", "clear"):
        os.system("cls" if sys.platform == "win32" else "clear")
        imprimir_encabezado(puntero)
        return True

    # Info
    if cmd_lower in ("info", "estado", "status"):
        rw, rh = puntero.resolucion
        cw, ch = puntero.resolucion_canvas
        sx, sy = puntero.escala
        px, py = puntero.obtener_posicion()
        vis = "Visible" if puntero.esta_visible() else "Oculto"
        print(f"  [INFO] Resolución activa : {rw}x{rh} px")
        print(f"  [INFO] Canvas interno Qt : {cw}x{ch} px (Factor escala: {sx:.2f}x)")
        print(f"  [INFO] Coordenada actual : ({px}, {py})")
        print(f"  [INFO] Visibilidad láser : {vis}")
        print(f"  [INFO] Proceso overlay   : {'En ejecución' if puntero.esta_activo() else 'Detenido'}")
        return True

    # Mostrar / Ocultar
    if cmd_lower in ("mostrar", "on", "show"):
        puntero.mostrar()
        px, py = puntero.obtener_posicion()
        print(f"  ✓ Puntero láser visible en ({px}, {py}).")
        return True

    if cmd_lower in ("ocultar", "off", "hide"):
        puntero.ocultar()
        print("  ✓ Puntero láser ocultado.")
        return True

    # Centro
    if cmd_lower in ("centro", "c", "center"):
        rw, rh = puntero.resolucion
        cx, cy = rw // 2, rh // 2
        puntero.mover(cx, cy)
        puntero.mostrar()
        print(f"  ✓ Puntero movido al centro de pantalla: ({cx}, {cy}).")
        return True

    # Esquinas
    if cmd_lower in ("esquinas", "corners"):
        ejecutar_rutina_esquinas(puntero)
        return True

    # Radio
    if cmd_lower.startswith("radio") or cmd_lower.startswith("r "):
        nums = re.findall(r"\d+", cmd)
        if nums:
            r = int(nums[0])
            puntero.cambiar_radio(r)
            print(f"  ✓ Radio del láser ajustado a {r} px.")
        else:
            print("  [ERROR] Uso: radio <píxeles> (ej: radio 28)")
        return True

    # Captura de entrega
    if cmd_lower in ("captura", "cap", "screenshot"):
        ruta = "captura_puntero_t1_3_2.png"
        print(f"  ▶ Generando captura de demostración sobre diapositiva...")
        if puntero.generar_captura_demostracion(ruta):
            print(f"  ✓ Captura oficial T1.3.2 guardada exitosamente: {os.path.abspath(ruta)}")
        else:
            print("  [ERROR] No se pudo generar la captura.")
        return True

    # Coordenadas normalizadas: norm <nx> <ny>
    if cmd_lower.startswith("norm"):
        flotantes = re.findall(r"[-+]?(?:\d*\.\d+|\d+)", cmd)
        if len(flotantes) >= 2:
            nx = float(flotantes[0])
            ny = float(flotantes[1])
            puntero.mover_normalizado(nx, ny)
            puntero.mostrar()
            px, py = puntero.obtener_posicion()
            print(f"  ✓ Puntero movido por normalización ({nx:.3f}, {ny:.3f}) ➔ píxeles ({px}, {py}).")
        else:
            print("  [ERROR] Uso: norm <nx> <ny> con valores en [0.0 - 1.0] (ej: norm 0.5 0.5)")
        return True

    # Intentar interpretar como coordenadas de píxeles: [x, y], "x, y", "x y", "puntero a [x, y]"
    numeros = re.findall(r"[-+]?\d+", cmd)
    if len(numeros) >= 2:
        x = int(numeros[0])
        y = int(numeros[1])
        rw, rh = puntero.resolucion

        # Advertencia amigable si excede los límites típicos de pantalla
        if x < 0 or x > rw or y < 0 or y > rh:
            print(f"  [AVISO] La coordenada ({x}, {y}) queda fuera del rango visible [0..{rw}, 0..{rh}].")

        puntero.mover(x, y)
        puntero.mostrar()
        print(f"  ✓ Puntero movido a coordenada ({x}, {y}) de pantalla ({rw}x{rh} px).")
        return True

    print(f"  [?] Comando no reconocido: '{cmd}'. Escribe 'ayuda' o ingresa dos números (ej: 100, 400).")
    return True


def main():
    print("\n Iniciando Puntero Láser Virtual en segundo plano...")
    puntero = PunteroVirtual(radio=24)
    if not puntero.iniciar():
        print("[ERROR] Falló la inicialización de la ventana gráfica.")
        sys.exit(1)

    # Si se pasaron argumentos por línea de comandos (ej: python3 prueba_consola.py 100 400)
    args = sys.argv[1:]
    if args:
        linea_args = " ".join(args)
        procesar_comando(linea_args, puntero)
        print(" [INFO] Puntero posicionado. Manteniendo visible durante 4 segundos...")
        try:
            time.sleep(4.0)
        except KeyboardInterrupt:
            pass
        finally:
            puntero.cerrar()
        return

    # Modo interactivo por consola
    try:
        puntero.mostrar()
        imprimir_encabezado(puntero)

        rw, rh = puntero.resolucion
        print(f" [LISTO] El láser está activo en el centro de tu pantalla ({rw // 2}, {rh // 2}).")
        print(" Escribe una coordenada como '100, 400' o un comando y presiona Enter.\n")

        while True:
            try:
                linea = input("puntero> ")
            except EOFError:
                break

            if not procesar_comando(linea, puntero):
                break

    except KeyboardInterrupt:
        print("\n [INFO] Interrupción por teclado detectada.")
    finally:
        print("\n [INFO] Cerrando ventana del puntero y liberando memoria...")
        puntero.cerrar()
        print(" [INFO] Proceso finalizado. ¡Hasta luego!\n")


if __name__ == "__main__":
    main()
