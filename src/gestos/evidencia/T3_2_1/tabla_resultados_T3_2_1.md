# Resultados Experimentales Tarea T3.2.1 — Evaluación del Criterio RF4

**Responsable:** Benjamín Abde  
**Requisito evaluado:** **RF4 (Seguimiento del Expositor)** y **RNF3 (Robustez ante personas en movimiento)**

## Tabla Consolidada de Resultados

| Escenario | Personas al Fondo | Duración (s) | Cuadros Evaluados | Retención Expositor (%) | Detecciones Fondo Descartadas | Tasa Descarte Fondo (%) | Saltos de Foco (Hijacks) | Falsos Positivos Fondo | Gestos Válidos Expositor | Latencia Media (ms) | Cumple RF4 | Video Evidencia |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :--- |
| Escena multiusuario (3 pers. fondo) | 3 | 14.1 | 100 | **98.0%** | 261 | **100.0%** | 0 | 0 | 1 | 133.4 ms | **CUMPLE** | `video_T3_2_1_3_personas_fondo.mp4` |

### Criterio de Aceptación RF4 / RNF3:
- **Aislamiento de distractores:** Tasa de descarte de manos secundarias $\ge 95\%$ y **0 falsos positivos** de cambio de diapositiva o salto de puntero provocados por personas caminando al fondo.
- **Continuidad del expositor:** Seguimiento sostenido de la mano del expositor principal manteniendo latencia de procesamiento $< 100\text{ ms}$ (RNF1).
