# Levitador neumático (ESP32)

Seis modos de control: tres difusos, red neuronal, aprendizaje por refuerzo e híbrido.

## Carpetas

    app.py                 punto de entrada de la app  ->  python app.py
    levitador_app/         app dividida en módulos (lógica + una vista por pestaña)
    firmware/levitador/    sketch del ESP32 (C++)
      src/control/         un archivo por modo (modo_*.cpp) y sus pesos (pesos_*.h)
    entrenamiento/         simulador y entrenamiento en C++; graficar.py hace las figuras
    resultados/            entrenamiento/ (nuevo), graficas/ (corridas con la app), figuras fuzzy
    datos/                 sesiones/ (registro serie) y calibracion.csv
    pruebas/               python pruebas/prueba_app_sin_hardware.py
    scripts/               simulación difusa antigua y auditoría
    respaldos/             versiones anteriores (incluye el firmware levitador_nn)

## Modos

| MET:n | Modo            | Archivo             | Cómo se obtiene                              |
|-------|-----------------|---------------------|----------------------------------------------|
| 0-2   | Difuso          | modo_difuso.cpp     | reglas Mamdani 5x5 (COG, COS, MOM)           |
| 3     | Red neuronal    | modo_neuronal.cpp   | supervisada: imita un PID ajustado           |
| 4     | Refuerzo        | modo_refuerzo.cpp   | PPO (actor 4-16-16-1)                        |
| 5     | Híbrido         | modo_hibrido.cpp    | atención Q, K, V sobre los tres anteriores   |

La red neuronal tiene tres activaciones: `ACT:TANH`, `ACT:SIGMOIDE`, `ACT:RELU`
(se escriben en la pestaña Monitor).

## Levitador virtual (sin hardware)

`python app.py` → puerto **SIMULADOR — levitador virtual** → Conectar → INICIAR → pestaña **Simulador**.

Ejecuta el mismo `levitador.ino` sobre una física en C++ (`simulador/fisica.h`): temperatura,
diámetro y masa de la pelota, diámetro del tubo, imperfección esférica, roce con el tubo, capas de aire y posición (clic en el tubo para colocarla). Necesita g++.
La calibración tarda ~50 s simulados; suba la velocidad del tiempo para acelerarla.
Si cambia mucho la pelota o el tubo con los controles, pulse INICIAR otra vez (el PWM base cambia);
el botón de condiciones aleatorias ya recalibra solo.
Sus registros van a `datos/simulaciones/`, aparte de las sesiones reales.

Resultados con 200 condiciones aleatorias (`simulador/evaluar_fisico.cpp`), tiempo dentro de ±1.5 cm:

| Modo | pelota perfecta, sin roce ni capas | con imperfección, roce y capas |
|------|------------------------------------|--------------------------------|
| Centroide        | 84 % | 58 % |
| Centro de sumas  | 72 % | 53 % |
| Media de máximos | 68 % | 54 % |
| Red neuronal     | 92 % | 63 % |
| Refuerzo         | 92 % | 68 % |
| Híbrido          | 92 % | 67 % |

Lo que más afecta son las capas de aire; la imperfección afecta poco y el roce casi nada en este modelo.
Las redes NO se entrenaron con estos tres efectos.

La física usa supuestos (no está medida en el equipo). El movimiento lateral es en un solo eje y las
capas de aire son una aproximación, no una simulación de fluidos.

## Pruebas

    python pruebas/prueba_app_sin_hardware.py
    python pruebas/simulador_firmware/probar.py     firmware real + pelota simulada
    python pruebas/prueba_simulador_visual.py       app + levitador virtual

Si la pelota real resulta 3 veces o más sensible al PWM que la supuesta, todos los modos empeoran
mucho (lo muestra `probar.py`).

## Entrenar (unos 8 minutos)

    powershell -ExecutionPolicy Bypass -File entrenamiento\entrenar_todo.ps1

## Cargar al ESP32

Abrir `firmware/levitador/levitador.ino` en Arduino IDE (core ESP32 3.x). Pines: TRIG 27, ECHO 26, ventilador 25. No usar el GPIO12 para el ventilador: es pin de arranque y
con el circuito conectado la placa no arrancaba ni se dejaba grabar.

## Resultados en SIMULACIÓN (500 plantas aleatorias, referencia 10 cm, desde los 10 s)

| Modo             | % en ±1.5 cm | % en ±3 cm | error medio (cm) |
|------------------|--------------|------------|------------------|
| Centroide        | 94.9         | 97.3       | 0.45             |
| Centro de sumas  | 93.6         | 97.1       | 0.53             |
| Media de máximos | 88.8         | 96.2       | 0.72             |
| Red neuronal     | 95.9         | 97.1       | 0.33             |
| Refuerzo         | 96.5         | 98.6       | 0.35             |
| Híbrido          | 96.9         | 98.8       | 0.27             |

## Limitaciones

- **Nada se ha probado todavía en el equipo real.** El simulador no está identificado con tu
  planta: solo el rango de PWM de flotación (780-980) sale de corridas grabadas.
- El control difuso en C++ da los mismos valores que la app, pero la forma de convertirlos en PWM
  (PWM de despegue + integral KI + u·U_N) se reconstruyó: el firmware difuso original no estaba aquí.
- El híbrido aprendió una mezcla casi fija (red neuronal y refuerzo a partes parecidas) y casi no
  usa el difuso.

## Primera prueba en el equipo

Empezar en modo Centroide, con la mano cerca de DETENER; después probar los demás uno por uno.
