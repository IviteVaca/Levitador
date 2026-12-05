"""
Compila y ejecuta corridas_aprendizajes.cpp y dibuja dos gráficas (SIMULACIÓN, 260 s) por aprendizaje.

    python simulador/graficar_aprendizajes.py
"""

import glob
import io
import os
import subprocess
import tempfile

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from matplotlib.collections import LineCollection
from matplotlib.lines import Line2D

RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SALIDA = os.path.join(RAIZ, "resultados", "simulacion", "aprendizajes_260s")
CONDICIONES = {
    1: "25 °C, pelota Ø 4.00 cm y 2.70 g, tubo Ø 5.00 cm, referencia fija 10 cm",
    2: "31 °C, pelota Ø 3.90 cm y 2.55 g, tubo Ø 4.92 cm, referencia 10 → 15 → 8 → 12 cm",
}
EJE_T = "Tiempo (segundos) — duración total: 260 s"
COLOR = {"refuerzo": "#b91c1c", "tanh": "#1f77b4", "sigmoide": "#d97706", "relu": "#15803d"}


def simular():
    exe = os.path.join(tempfile.mkdtemp(), "corridas.exe")
    modos = glob.glob(os.path.join(RAIZ, "firmware", "levitador", "src", "modos", "**", "*.cpp"), recursive=True)
    subprocess.run(["g++", "-std=c++17", "-O2", "-static", os.path.join(RAIZ, "simulador", "corridas_aprendizajes.cpp"),
                    *modos, "-o", exe], check=True)
    salida = subprocess.run([exe], capture_output=True, text=True, check=True).stdout
    return pd.read_csv(io.StringIO(salida))


def metricas(d):
    """Sin los 10 s que siguen al inicio y a cada cambio de referencia."""
    cambio = d.t.where(d.setpoint.diff().fillna(1) != 0).ffill()
    e = (d.setpoint - d.altura_real)[d.t - cambio >= 10].abs()
    return 100 * np.mean(e <= 1.5), e.mean()


def titulo(nombre, r):
    return f"SIMULACIÓN (no es el equipo real) — {nombre} — corrida {r}\n{CONDICIONES[r]}"


def eje_tiempo(eje):
    eje.set_xlim(0, 260)
    eje.set_xticks(range(0, 261, 20))
    eje.set_xlabel(EJE_T)


def altura(eje, d, color, etiqueta):
    eje.plot(d.t, d.altura, color=color, lw=0.8, label=etiqueta)
    eje.plot(d.t, d.setpoint, "k--", lw=1, label="referencia")
    eje.fill_between(d.t, d.setpoint - 1.5, d.setpoint + 1.5, color="#1abc9c", alpha=0.15, label="banda ±1.5 cm")
    eje.set_ylabel("Altura (cm)")
    eje.set_ylim(0, 22)


def guardar(fig, nombre):
    for eje in fig.axes:
        eje.grid(alpha=0.3)
    fig.tight_layout()
    fig.savefig(os.path.join(SALIDA, nombre), dpi=140, facecolor="white")
    plt.close(fig)
    print("Guardado:", nombre)


def refuerzo(d, r):
    a, m = metricas(d)
    fig, ejes = plt.subplots(3, 1, figsize=(15, 9), facecolor="white", gridspec_kw={"height_ratios": (2, 1, 1)})
    altura(ejes[0], d, COLOR["refuerzo"], "altura (sensor simulado)")
    ejes[0].legend(loc="upper right", fontsize=8)
    ejes[0].set_title(titulo("Aprendizaje por refuerzo (PPO)", r) +
                      f"\n{a:.1f} % del tiempo en ±1.5 cm, error medio {m:.2f} cm (sin transitorios de 10 s)")
    ejes[1].plot(d.t, d.setpoint - d.altura, color=COLOR["refuerzo"], lw=0.7)
    ejes[1].set_ylabel("Error (cm)")
    ejes[2].plot(d.t, d.pwm, color=COLOR["refuerzo"], lw=0.7)
    ejes[2].set_ylabel("PWM")
    for eje in ejes:
        eje_tiempo(eje)
    guardar(fig, f"refuerzo_corrida{r}_SIMULACION.png")


def supervisado(datos, r):
    fig, ejes = plt.subplots(3, 1, figsize=(15, 10), facecolor="white")
    for eje, (clave, nombre) in zip(ejes, (("tanh", "Tangente hiperbólica"), ("sigmoide", "Sigmoide"), ("relu", "ReLU"))):
        d = datos[datos.metodo == clave]
        a, m = metricas(d)
        altura(eje, d, COLOR[clave], nombre)
        eje.set_title(f"Red neuronal {nombre}: {a:.1f} % en ±1.5 cm, error medio {m:.2f} cm", fontsize=10)
        eje.legend(loc="upper right", fontsize=8)
        eje_tiempo(eje)
    fig.suptitle(titulo("Aprendizaje supervisado (redes neuronales)", r))
    guardar(fig, f"supervisado_corrida{r}_SIMULACION.png")


def linea_por_grupo(eje, t, y, grupo, colores):
    """Línea continua en el plano (t, y); cada tramo toma el color del grupo de su primera muestra."""
    puntos = np.column_stack((t, y))
    tramos = np.stack((puntos[:-1], puntos[1:]), axis=1)
    eje.add_collection(LineCollection(tramos, colors=[colores[g] for g in grupo[:-1]], linewidths=1.0))
    eje.autoscale_view()


def no_supervisado(d, r):
    colores = ["#1f77b4", "#d97706", "#15803d", "#b91c1c"]
    t, grupo = d.t.to_numpy(), d.grupo.to_numpy()
    fig, ejes = plt.subplots(3, 1, figsize=(15, 10), facecolor="white", gridspec_kw={"height_ratios": (2, 1.2, 0.8)})
    h, e, g_eje = ejes
    linea_por_grupo(h, t, d.altura.to_numpy(), grupo, colores)
    h.plot(t, d.setpoint, "k--", lw=1)
    h.set(ylabel="Altura (cm)", ylim=(0, 22))
    leyenda = [Line2D([], [], color=c, lw=2.5, label=f"grupo {g}: error {d[d.grupo == g].error.mean():+.1f} cm, "
                      f"derivada {d[d.grupo == g].derivada.mean():+.1f} cm/s") for g, c in enumerate(colores)]
    h.legend(handles=leyenda + [Line2D([], [], color="black", ls="--", label="referencia")], loc="upper right", fontsize=8)
    linea_por_grupo(e, t, d.error.to_numpy(), grupo, colores)
    e.axhline(0, color="black", lw=0.8)
    e.set_ylabel("Error (cm)")
    g_eje.step(t, grupo, where="post", color="#374151", lw=0.7)
    g_eje.set(ylabel="Grupo", yticks=range(4), ylim=(-0.4, 3.4))
    for eje in ejes:
        eje_tiempo(eje)
    fig.suptitle(titulo("Aprendizaje no supervisado (k-means, 4 grupos)", r) +
                 "\nLa corrida la controla el aprendizaje por refuerzo (PPO); k-means solo agrupa")
    guardar(fig, f"no_supervisado_refuerzo_lineas_corrida{r}_SIMULACION.png")


def main():
    os.makedirs(SALIDA, exist_ok=True)
    datos = simular()
    datos.to_csv(os.path.join(SALIDA, "datos_SIMULACION.csv"), index=False)
    for r in (1, 2):
        d = datos[datos.corrida == r]
        refuerzo(d[d.metodo == "refuerzo"], r)
        supervisado(d, r)
        no_supervisado(d[d.metodo == "nosupervisado"], r)


if __name__ == "__main__":
    main()
