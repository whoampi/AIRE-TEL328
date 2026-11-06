# T2.1.3: llevar la punta del índice a la pantalla

Responsable: Paulo Vargas. Entregable: código + video corto.

`puntero_calibrado.py` usa el JSON de `calibrar_esquinas.py`, transforma
`mano.punta_indice` (landmark 8 en píxeles) mediante `HomographyCalibrator`,
entrega la salida a `EstabilizadorPuntero` y mueve `PunteroVirtual`.
No modifica esas dependencias. Usa una mano y activa el láser con la postura
PUNTERO del clasificador del equipo. No controla clics ni cambia diapositivas.

## Preparación (PowerShell, desde la raíz del proyecto)

Usa el entorno Python del proyecto con NumPy, OpenCV, MediaPipe y PyQt5.
Si ya funciona `prueba_estabilizacion.py`, se reutiliza el mismo entorno.
El modelo debe estar en `src/captura/hand_landmarker.task`; se admite
`--modelo RUTA` para otra ubicación. No se descarga nada automáticamente.

```powershell
python -m unittest discover -s tests -p test_puntero_calibrado.py -v
python -m unittest discover -s src/calibracion -p test_estabilizacion.py -v
```

Resultado de validación local: 6 pruebas nuevas y 5 de estabilización correctas.
Prueban mapeo de centro/esquinas, filtro posterior a la homografía, ocultamiento
y reinicio, dimensiones incompatibles y lectura/rechazo de JSON sintético.
No sustituyen una demostración con cámara ni una medición de latencia en sala.

## Calibrar y ejecutar

1. Comprueba la resolución de la pantalla principal en Configuración de Windows.
   Usa esa pantalla para la presentación; este script no selecciona otro monitor.
2. Coloca la cámara fija, viendo las cuatro esquinas de la proyección y el área
   donde moverás el índice. No cambies cámara, zoom ni posición después de calibrar.
   La homografía describe un plano: procura apuntar cerca del plano calibrado;
   mover la mano en profundidad puede introducir error.
3. Cambia 1920/1080 por la resolución real y ejecuta:

```powershell
python src/calibracion/calibrar_esquinas.py --ancho 1920 --alto 1080 --camara 0
```

4. En la imagen de cámara haz clic en las cuatro esquinas de la proyección.
   Se ordenan automáticamente. Si aparecen puntos de una sesión anterior,
   pulsa `r` para borrarlos. Revisa la vista rectificada, pulsa `s` para guardar
   y `q` para salir. Se genera `src/calibracion/calibracion.json` localmente.
5. Inicia:

```powershell
python src/calibracion/puntero_calibrado.py --cam 0
```

6. Extiende solo el índice según la postura PUNTERO del proyecto y muévelo
   dentro del contorno amarillo. La vista usa la cámara sin espejo, igual que
   la calibración. El láser sobre el escritorio recibe coordenadas estabilizadas.
   Q/Esc cierra desde la ventana de cámara; Ctrl+C también libera los recursos.

Si la cámara es otra, usa el mismo índice en ambos comandos. Si la resolución
real de cámara o pantalla no coincide con el JSON, el script pide recalibrar.
Al perder mano, cambiar postura o salir del contorno se oculta y reinicia el filtro.
Si no llegan cuadros durante más de 0,25 s, también se oculta.

## Video corto: guion de 45–60 segundos

1. Crea una carpeta de evidencia fuera del repositorio (por ejemplo
   `~/construct/AIRE/datos/T2_1_3`). Abre una diapositiva neutra, sin datos privados.
2. En OBS configura **Captura de pantalla** del monitor principal y una salida
   MP4/MKV en esa carpeta. Una captura de ventana puede omitir el overlay.
   Deja la ventana de cámara pequeña a un lado para que se vea el dedo y el láser
   simultáneamente. Haz primero una grabación de prueba de 5 s y revísala.
3. Inicia la grabación. Durante 5 s muestra la aplicación y di:
   «T2.1.3: punta del índice, homografía de cuatro esquinas y puntero estabilizado».
4. Durante 15 s mueve el índice lentamente por centro, izquierda, derecha,
   arriba y abajo dentro del área calibrada. Deben verse dedo y láser siguiendo
   el recorrido, sin arrastrar el ratón para simularlo.
5. Durante 5 s mantén el dedo quieto para mostrar la estabilización.
6. Durante 10 s retira la mano y vuelve a introducirla; muestra que el láser
   desaparece y vuelve. Cierra la mano y extiende de nuevo el índice.
7. Durante 5 s repite un movimiento y termina con Q en la ventana de cámara.
   Detén la grabación y revisa que el overlay aparezca en el archivo final.
8. Guarda como `T2_1_3_puntero_calibrado.mp4`. Sube video y ZIP al Drive privado
   del equipo; copia el enlace real a la bitácora. No uses un enlace público.

Estado: implementación y pruebas sintéticas listas; grabación real y enlace
de evidencia pendientes del expositor. No se incluye un video simulado como evidencia.

## Contenido del ZIP

Paquete de código del proyecto con pruebas, documentación y modelo existente.
Excluye `.git`, entornos, calibración local y evidencia multimedia anterior.
Extrae el ZIP y ejecuta los comandos desde su carpeta raíz.
No contiene el video de T2.1.3: se agrega por separado a Drive tras grabarlo.
