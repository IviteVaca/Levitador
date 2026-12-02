"""
Segunda presentación de las mismas corridas reales de graficar_activaciones.py (no cambia datos):
altura con promedio móvil, error absoluto y distribución de alturas.

    python scripts/graficar_activaciones_v2.py
"""

import os

import matplotlib.pyplot as plt
import numpy as np

from graficar_activaciones import COLOR, DESDE, NOMBRE, RAIZ, leer, metricas

SALIDA = os.path.join(RAIZ, "resultados", "graficas", "entrega_redes_neuronales", "version_2")
CORRIDAS = {"TANH": "sesion_20261127_205539.csv", "SIGMOIDE": "sesion_20261127_210521.csv",
            "RELU": "sesion_20261127_210730.csv"}
ARCHIVO = {"TANH": "1_Tangente_hiperbolica_v2.png", "SIGMOIDE": "2_Sigmoide_v2.png", "RELU": "3_ReLU_v2.png"}
EJE_T = "Tiempo (segundos) — duración total: 30 s"


def suavizar(y, n=10):
    """Promedio móvil de n muestras (0.5 s), usando solo las disponibles en los bordes."""
    return np.convolve(y, np.ones(n), "same") / np.convolve(np.ones(len(y)), np.ones(n), "same")


def eje_tiempo(eje):
    eje.set_xlim(0, 30)
    eje.set_xticks(range(0, 31, 3))
    eje.set_xlabel(EJE_T)


def guardar(fig, nombre):
    for eje in fig.axes:
        eje.grid(alpha=0.3, ls=":")
    fig.tight_layout()
    fig.savefig(os.path.join(SALIDA, nombre), dpi=150, facecolor="white")
    plt.close(fig)
    print("Guardado:", nombre)


def individual(clave, c):
    color = COLOR[clave]
    a, b, m, _ = metricas(c)
    fig = plt.figure(figsize=(12, 7.5), facecolor="white")
    rejilla = fig.add_gridspec(2, 2, width_ratios=(3.2, 1))
    h = fig.add_subplot(rejilla[0, 0])
    h.plot(c["t"], c["h"], color=color, alpha=0.3, lw=1, label="altura medida")
    h.plot(c["t"], suavizar(c["h"]), color=color, lw=2.2, label="promedio móvil (0.5 s)")
    h.axhline(10, color="black", ls="--", lw=1, label="referencia 10 cm")
    h.set_ylabel("Altura (cm)")
    h.legend(loc="lower right", fontsize=8)
    eje_tiempo(h)
    dist = fig.add_subplot(rejilla[0, 1])
    dist.hist(c["h"][c["t"] >= DESDE], bins=np.arange(0, 18.5, 0.5), orientation="horizontal", color=color)
    dist.axhline(10, color="black", ls="--", lw=1)
    dist.set(title=f"Alturas desde {DESDE:g} s", xlabel="muestras", ylabel="Altura (cm)")
    err = fig.add_subplot(rejilla[1, :])
    err.fill_between(c["t"], np.abs(c["e"]), color=color, alpha=0.45)
    err.axhline(1.5, color="#b91c1c", ls="--", lw=1, label="límite 1.5 cm")
    err.set_ylabel("Error absoluto (cm)")
    err.legend(loc="upper right", fontsize=8)
    eje_tiempo(err)
    fig.suptitle(f"Red neuronal — {NOMBRE[clave]} — equipo real\nDesde {DESDE:g} s: {a:.0f} % dentro de ±1.5 cm, "
                 f"{b:.0f} % dentro de ±3 cm, error medio {m:.2f} cm")
    guardar(fig, ARCHIVO[clave])


def solapada(corridas):
    fig = plt.figure(figsize=(12, 8), facecolor="white")
    rejilla = fig.add_gridspec(2, 2, height_ratios=(1.7, 1))
    h = fig.add_subplot(rejilla[0, :])
    for clave, c in corridas.items():
        h.plot(c["t"], suavizar(c["h"]), color=COLOR[clave], lw=2, label=NOMBRE[clave])
    h.axhline(10, color="black", ls="--", lw=1, label="referencia 10 cm")
    h.set(ylabel="Altura (cm)", title="Altura — promedio móvil de 0.5 s")
    h.legend(loc="lower right")
    eje_tiempo(h)
    nombres = ["Tanh", "Sigmoide", "ReLU"]
    colores = [COLOR[k] for k in corridas]
    for columna, (indice, titulo, formato) in enumerate(((2, "Error medio (cm)", "%.2f"),
                                                         (0, "Tiempo dentro de ±1.5 cm (%)", "%.0f"))):
        eje = fig.add_subplot(rejilla[1, columna])
        barras = eje.bar(nombres, [metricas(c)[indice] for c in corridas.values()], color=colores)
        eje.bar_label(barras, fmt=formato)
        eje.set_title(f"{titulo}, desde {DESDE:g} s")
        eje.margins(y=0.15)
    fig.suptitle("Comparación de activaciones — equipo real (una corrida de 30 s de cada una)")
    guardar(fig, "4_Comparacion_solapada_v2.png")


if __name__ == "__main__":
    os.makedirs(SALIDA, exist_ok=True)
    corridas = {k: leer(v) for k, v in CORRIDAS.items()}
    for clave, c in corridas.items():
        individual(clave, c)
    solapada(corridas)
