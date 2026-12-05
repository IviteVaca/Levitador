# Levitador neumático (ESP32)

Seis modos de control: tres difusos, red neuronal, aprendizaje por refuerzo e híbrido.

## Carpetas

    app.py                 punto de entrada de la app  ->  python app.py
    levitador_app/         app dividida en módulos (lógica + una vista por pestaña)
    firmware/levitador/    sketch del ESP32 (C++)
      src/modos/           una carpeta por modo (tabla «Modos»)
    entrenamiento/         supervisado/, no_supervisado/ y refuerzo/
    apoyo/                 código que usan los entrenamientos, comparación y gráficas
    resultados/
      entrenamiento/       curvas y comparación que producen los entrenamientos
      equipo_real/         mediciones del equipo: redes_neuronales/ y difuso_anterior/
      simulacion/          NO son del equipo: aprendizajes_260s/, firmware/, difuso_antiguo/
      pdf/                 las gráficas reunidas (python scripts/generar_pdf.py)
      graficas/            donde guarda la app (se crea sola)
    datos/                 sesiones/ (registro serie) y calibracion.csv
    pruebas/               python pruebas/prueba_app_sin_hardware.py
    scripts/               simulación difusa antigua y auditoría
    respaldos/             versiones anteriores (solo en local, no se suben a git)

## Modos (firmware/levitador/src/modos/)

    difusos/
      Fuzzy_Derivada/                      MET:0  (centroide)
      Centro_Suma/                         MET:1
      Resp_Media_Maximo/                   MET:2
    redes_neuronales/                      MET:3
      Red_Neuronal_Tangente_Hiperbolica/   ACT:TANH
      Red_Neuronal_Sigmoide/               ACT:SIGMOIDE
      Red_Neuronal_ReLU/                   ACT:RELU
    aprendizaje_refuerzo/                  MET:4
    hibrido/                               MET:5  (atención Q, K, V)
    comun/                                 lo que comparten

## Aprendizajes (entrenamiento/)

    supervisado/        las tres redes imitan a un PID, una carpeta por activación
    no_supervisado/     k-means sobre corridas reales (no controla la pelota)
    refuerzo/           PPO y el híbrido de atención (mapa_atencion.cpp lo muestra paso a paso)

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

## Resultados en el EQUIPO REAL (redes neuronales, 27/11/2026)

Una corrida de 30 s por activación, referencia 10 cm, métricas desde los 6 s.
Gráficas en `resultados/equipo_real/redes_neuronales/`.

| Activación           | % en ±1.5 cm | % en ±3 cm | error medio (cm) |
|----------------------|--------------|------------|------------------|
| Tangente hiperbólica | 75           | 93         | 1.14             |
| Sigmoide             | 71           | 94         | 1.18             |
| ReLU                 | 96           | 100        | 0.49             |

La de tangente hiperbólica es la primera corrida; en dos repeticiones posteriores la pelota no se
sostuvo con el ventilador al máximo (causa sin determinar). Una corrida por activación no basta
para afirmar cuál es mejor.

## Limitaciones

- En el equipo real **solo se han probado las redes neuronales**. Los difusos no tienen una corrida
  de control válida, y refuerzo e híbrido solo se han probado en simulación.
- La pelota despegó solo con PWM 1023: queda muy poco margen para subir la potencia.
- El simulador no está identificado con la planta real.
- El control difuso en C++ da los mismos valores que la app, pero la forma de convertirlos en PWM
  (PWM de despegue + integral KI + u·U_N) se reconstruyó: el firmware difuso original no estaba aquí.
- El híbrido aprendió una mezcla casi fija (red neuronal y refuerzo a partes parecidas) y casi no
  usa el difuso.

## Primera prueba en el equipo

Empezar con la mano cerca de DETENER y probar los métodos uno por uno.
