"""Gráficas (fondo blanco) a partir de los CSV que escriben los programas en C++."""

import os

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import pandas as pd

CARPETA = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "resultados", "entrenamiento")
plt.style.use("default")


def leer(nombre):
    return pd.read_csv(os.path.join(CARPETA, nombre))


def guardar(fig, nombre):
    for eje in fig.axes:
        eje.grid(alpha=0.3)
    fig.tight_layout()
    fig.savefig(os.path.join(CARPETA, nombre), dpi=150, facecolor="white")
    plt.close(fig)
    print("Guardado:", nombre)


fig, ax = plt.subplots(figsize=(9, 4.5))
for nombre in ("tanh", "sigmoide", "relu"):
    d = leer(f"supervisado_{nombre}_mse.csv")
    ax.semilogy(d.epoca, d.mse, label=nombre)
ax.set(title="Aprendizaje supervisado: error de entrenamiento", xlabel="época", ylabel="MSE")
ax.legend()
guardar(fig, "1_supervisado.png")

d = leer("no_supervisado_grupos.csv")
fig, ejes = plt.subplots(1, 2, figsize=(12, 5))
for grupo, x in d.groupby("grupo"):
    ejes[0].scatter(x.error_cm, x.derivada_cm_s, s=6, alpha=0.5, label=f"grupo {grupo}")
    ejes[1].scatter(x.error_cm, x.correccion_pwm, s=6, alpha=0.5)
ejes[0].set(title="No supervisado (k-means) sobre datos reales", xlabel="error (cm)", ylabel="derivada (cm/s)")
ejes[1].set(title="Corrección de PWM por grupo", xlabel="error (cm)", ylabel="PWM - PWM de despegue")
ejes[0].legend()
guardar(fig, "6_no_supervisado.png")

d = leer("refuerzo_recompensa.csv")
fig, ax = plt.subplots(figsize=(9, 4.5))
ax.plot(d.iteracion, d.recompensa_media, alpha=0.35, label="por iteración")
ax.plot(d.iteracion, d.recompensa_media.rolling(20, min_periods=1).mean(), label="promedio móvil (20)")
ax.set(title="Aprendizaje por refuerzo (PPO)", xlabel="iteración", ylabel="recompensa media por paso")
ax.legend()
guardar(fig, "2_aprendizaje_refuerzo.png")

d = leer("hibrido_recompensa.csv")
fig, ax = plt.subplots(figsize=(9, 4.5))
ax.plot(d.generacion, d.mejor, label="mejor")
ax.plot(d.generacion, d.media_elite, label="promedio de la élite")
ax.set(title="Híbrido: entrenamiento de la atención", xlabel="generación", ylabel="recompensa media")
ax.legend()
guardar(fig, "3_hibrido.png")

m, s = leer("comparacion.csv"), leer("series.csv")
fig, ejes = plt.subplots(len(m), 2, figsize=(12, 13), sharex=True)
for fila, modo in zip(ejes, m.modo):
    x = s[s.modo == modo]
    fila[0].plot(x.t, x.error_mediano)
    fila[0].set(title=f"{modo}: error mediano (500 plantas)", ylabel="|e| cm", ylim=(0, 10.5))
    fila[1].plot(x.t, x.altura_ejemplo)
    fila[1].axhline(10, color="black", ls="--", lw=0.8)
    fila[1].set(title=f"{modo}: una planta de ejemplo", ylabel="altura cm", ylim=(0, 31))
for eje in ejes[-1]:
    eje.set_xlabel("s (simulación)")
guardar(fig, "4_comparacion_modos.png")

x = s[s.modo == "HIBRIDO"]
fig, ax = plt.subplots(figsize=(9, 4.5))
ax.stackplot(x.t, x.w_difuso, x.w_neuronal, x.w_refuerzo, labels=("difuso", "red neuronal", "refuerzo"))
ax.set(title="Híbrido: a qué experto presta atención (promedio)", xlabel="s (simulación)", ylabel="peso",
       ylim=(0, 1))
ax.legend(loc="upper right")
guardar(fig, "5_atencion_hibrido.png")
