"""
Gráficas (fondo blanco) de corridas reales de la red neuronal, una por activación y una conjunta.

    python scripts/graficar_activaciones.py TANH=sesion_a.csv SIGMOIDE=sesion_b.csv RELU=sesion_c.csv
Los nombres de archivo se buscan en datos/sesiones/.
"""

import csv
import os
import sys

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np

RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SALIDA = os.path.join(RAIZ, "resultados", "equipo_real", "redes_neuronales")
NOMBRE = {"TANH": "Tangente hiperbólica", "SIGMOIDE": "Sigmoide", "RELU": "ReLU"}
ARCHIVO = {"TANH": "1_Tangente_hiperbolica_30s.png", "SIGMOIDE": "2_Sigmoide_30s.png", "RELU": "3_ReLU_30s.png"}
COLOR = {"TANH": "#1f77b4", "SIGMOIDE": "#d97706", "RELU": "#15803d"}
DESDE = 6.0   # s: las métricas se calculan a partir de aquí


def leer(archivo):
    filas = [r[1].split(",") for r in csv.reader(open(os.path.join(RAIZ, "datos", "sesiones", archivo),
                                                      encoding="utf-8")) if len(r) > 1]
    d = np.array([(int(p[1]), float(p[2]), float(p[3]), float(p[4]), int(p[21]))
                  for p in filas if p[0] == "D" and len(p) == 24])
    despegue = next((p[3] for p in filas if p[:2] == ["EV", "CAL_OK"]), "?")
    return {"t": (d[:, 0] - d[0, 0]) / 1000, "h": d[:, 1], "sp": d[:, 2], "e": d[:, 3], "pwm": d[:, 4],
            "despegue": despegue}


def metricas(c):
    k = c["t"] >= DESDE
    e = np.abs(c["e"][k])
    return (100 * np.mean(e <= 1.5), 100 * np.mean(e <= 3), e.mean(), 100 * np.mean(c["pwm"][k] >= 1023))


def dibujar(ejes, c, color, etiqueta):
    ejes[0].plot(c["t"], c["h"], color=color, label=etiqueta)
    ejes[1].plot(c["t"], c["e"], color=color)
    ejes[2].plot(c["t"], c["pwm"], color=color)


def figura(titulo):
    fig, ejes = plt.subplots(3, 1, figsize=(11, 8.5), sharex=True, facecolor="white",
                             gridspec_kw={"height_ratios": (2, 1, 1)})
    ejes[0].axhline(10, color="black", ls="--", lw=1, label="referencia 10 cm")
    ejes[0].axhspan(8.5, 11.5, color="#1abc9c", alpha=0.15, label="banda ±1.5 cm")
    ejes[0].set(title=titulo, ylabel="altura (cm)")
    ejes[1].axhline(0, color="black", lw=0.8)
    ejes[1].set_ylabel("error (cm)")
    ejes[2].set_ylabel("PWM")
    for eje in ejes:
        eje.set_xlabel("Tiempo (segundos) — duración total: 30 s")
        eje.tick_params(labelbottom=True)
        eje.set_xticks(range(0, 31, 2))
        eje.set_xlim(0, 30)
    return fig, ejes


def guardar(fig, ejes, nombre):
    ejes[0].legend(loc="lower right", fontsize=8)
    for eje in ejes:
        eje.grid(alpha=0.3)
    fig.tight_layout()
    fig.savefig(os.path.join(SALIDA, nombre), dpi=150, facecolor="white")
    plt.close(fig)


def main():
    corridas = {k: leer(v) for k, v in (a.split("=") for a in sys.argv[1:])}
    os.makedirs(SALIDA, exist_ok=True)
    filas = [("activacion", "pwm_despegue", "pct_1_5cm", "pct_3cm", "error_medio_cm", "pct_pwm_1023")]
    for k, c in corridas.items():
        a, b, m, tope = metricas(c)
        filas.append((k, c["despegue"], f"{a:.1f}", f"{b:.1f}", f"{m:.2f}", f"{tope:.1f}"))
        fig, ejes = figura(f"Red neuronal {NOMBRE[k]} — equipo real — {c['t'][-1]:.1f} s de control\nDesde {DESDE:g} s: {a:.0f} % en ±1.5 cm, "
                           f"{b:.0f} % en ±3 cm, error medio {m:.2f} cm")
        dibujar(ejes, c, COLOR[k], NOMBRE[k])
        guardar(fig, ejes, ARCHIVO[k])
    fig, ejes = figura("Comparación de activaciones — equipo real (una corrida de 30 s de cada una)")
    for k, c in corridas.items():
        dibujar(ejes, c, COLOR[k], f"{NOMBRE[k]}: error medio {metricas(c)[2]:.2f} cm")
    guardar(fig, ejes, "4_Comparacion_solapada_30s.png")
    with open(os.path.join(SALIDA, "resumen.csv"), "w", newline="", encoding="utf-8") as f:
        csv.writer(f).writerows(filas)
    for fila in filas:
        print(",".join(fila))


if __name__ == "__main__":
    main()
