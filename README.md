# AIRE-TEL328
AIRE es un proyecto que busca controlar presentaciones mediante gestos de la mano, usando una cámara web, OpenCV y MediaPipe.

# Bitácora
https://1drv.ms/x/c/a8e7db61aaf97441/IQD1UBp_re1bR4c6AYehQb2hASoYoHRqZ1HH3LsWm26UQuU?e=ogDtgM

# Estado Hito 1 (OE1: control gestual básico con fondo blanco)

| Tarea | Responsable | Estado |
|---|---|---|
| T1.1.1 Captura OpenCV + landmarks MediaPipe | Alonso | Completo, en `main` |
| T1.1.2 Videos de prueba con fondo blanco | Paulo | Pendiente de confirmar (carpeta en OneDrive, no vive en el repo) |
| T1.2.1 Reglas geométricas de postura | Fernanda | Completo, en `main` |
| T1.2.2 Barrido lateral izquierda/derecha | Benjamín | Completo, en `main` |
| T1.3.1 Enviar teclas de avance y retroceso | Juan Pablo | Completo, PR #10 pendiente de mergear a `main` |
| T1.3.2 Puntero en ventana transparente | Alonso | Completo, en `main` |
| T1.4.1 Máquina de estados | Fernanda | Completo, en `main` |
| T1.4.2 Integración de punta a punta (`control_presentacion.py`) | Juan Pablo | Completo, issue #9, PR #11 pendiente de mergear (depende de T1.3.1) |

Probado con cámara real y una presentación en pantalla completa: el barrido lateral mueve las diapositivas.
