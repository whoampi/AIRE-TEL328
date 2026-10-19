"""
Herramienta de Diagnóstico Rápido de Cámara y MediaPipe Hands (T1.1.1)
Permite verificar la cámara web física, la tasa de fotogramas (FPS) en tiempo real
y la detección precisa del esqueleto de la mano.
"""

import os
import sys
import time

# Asegurar que la raíz del proyecto esté en sys.path
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

import cv2
from src.captura.camera import CameraCapture
from src.gestos.hand_detector import HandDetector
from src.gestos.gesture_recognizer import GestureRecognizer


def run_diagnostic(camera_index: int = 0):
    print(f"[Diagnóstico] Iniciando cámara {camera_index}...")
    cam = CameraCapture(source=camera_index, width=1280, height=720, target_fps=30)
    if not cam.start():
        print(f"[Error] No se pudo abrir la cámara {camera_index}.")
        return

    detector = HandDetector()
    recognizer = GestureRecognizer()

    print("[Diagnóstico] Cámara abierta correctamente.")
    print("Controles: Presione 'q' para salir.")

    prev_time = time.time()
    fps = 0.0

    while True:
        ret, frame_bgr, frame_rgb = cam.read()
        if not ret or frame_bgr is None:
            time.sleep(0.01)
            continue

        # Inferencia MediaPipe
        hands = detector.find_hands(frame_rgb, draw=True, frame_to_draw=frame_bgr)
        presenter = detector.get_presenter_hand(hands)
        gesture_res = recognizer.analyze(presenter)

        # Calcular FPS
        curr_time = time.time()
        fps = 0.9 * fps + 0.1 * (1.0 / max(1e-5, (curr_time - prev_time)))
        prev_time = curr_time

        # Overlay informativo en pantalla
        cv2.putText(
            frame_bgr,
            f"FPS: {fps:.1f}",
            (20, 40),
            cv2.FONT_HERSHEY_SIMPLEX,
            0.9,
            (0, 255, 0),
            2,
            cv2.LINE_AA,
        )

        status_text = f"Postura: {gesture_res.posture}"
        if gesture_res.dynamic_gesture:
            status_text += f" | {gesture_res.dynamic_gesture}"
            print(f"[Gesto] >> {gesture_res.dynamic_gesture} detectado con éxito!")

        cv2.putText(
            frame_bgr,
            status_text,
            (20, 80),
            cv2.FONT_HERSHEY_SIMPLEX,
            0.8,
            (255, 200, 0),
            2,
            cv2.LINE_AA,
        )

        if gesture_res.pointer_tip_px:
            px, py = gesture_res.pointer_tip_px
            cv2.circle(frame_bgr, (px, py), 10, (0, 0, 255), -1)

        cv2.imshow("Diagnóstico AIRE - Camara y MediaPipe", frame_bgr)

        key = cv2.waitKey(1) & 0xFF
        if key == ord("q"):
            break

    cam.stop()
    detector.close()
    cv2.destroyAllWindows()
    print("[Diagnóstico] Finalizado.")


if __name__ == "__main__":
    cam_id = int(sys.argv[1]) if len(sys.argv) > 1 and sys.argv[1].isdigit() else 0
    run_diagnostic(cam_id)
