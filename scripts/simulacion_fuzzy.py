"""
SIMULACION DE LOGICA DIFUSA - VENTILADOR + PELOTA FLOTANTE
ESP32 + HC-SR04 + Ventilador PWM
Tubo: 37 cm | PWM despegue: 100 | PWM estable: 112 | PWM tope: 180

Genera graficas de evidencia:
  1. Conjuntos difusos de ENTRADA (error)
  2. Conjuntos difusos de SALIDA (PWM)
  3. Superficie de control (error -> PWM)
  4. Simulacion temporal con distancias aleatorias
  5. Tabla de inferencia difusa
  6. Respuesta del controlador a escalon
"""

import numpy as np
import matplotlib.pyplot as plt
import matplotlib.gridspec as gridspec
from matplotlib.patches import FancyBboxPatch
import random
import os

SALIDA = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "resultados", "simulacion", "difuso_antiguo")

# ============================================================
# FUNCIONES DE PERTENENCIA TRAPEZOIDAL
# ============================================================

def trapezoidal(x, a, b, c, d):
    y = np.zeros_like(x, dtype=float)
    for i, val in enumerate(x):
        if val <= a or val >= d:
            y[i] = 0.0
        elif a < val < b:
            y[i] = (val - a) / (b - a)
        elif b <= val <= c:
            y[i] = 1.0
        elif c < val < d:
            y[i] = (d - val) / (d - c)
    return y


# ============================================================
# DEFINICION DE CONJUNTOS DIFUSOS
# ============================================================

# ENTRADA: Error = setpoint - altura_actual (rango -37 a 37)
# error < 0 => pelota ARRIBA del setpoint
# error > 0 => pelota ABAJO del setpoint

error_range = np.linspace(-37, 37, 500)

input_sets = {
    "Neg Grande (NG)": (-37, -37, -20, -10),
    "Neg Pequeno (NP)": (-15, -8, -3, 0),
    "Cero (CE)":        (-5, 0, 0, 5),
    "Pos Pequeno (PP)": (0, 3, 8, 15),
    "Pos Grande (PG)":  (10, 20, 37, 37),
}

input_colors = ["#e74c3c", "#f39c12", "#2ecc71", "#3498db", "#9b59b6"]

# SALIDA: PWM (rango 0 - 255)

pwm_range = np.linspace(0, 1023, 500)

output_sets = {
    "Muy Bajo":  (720, 760, 780, 820),
    "Bajo":      (780, 820, 840, 860),
    "Medio":     (820, 848, 872, 888),
    "Alto":      (860, 880, 900, 920),
    "Muy Alto":  (888, 920, 980, 1023),
}

output_colors = ["#3498db", "#2ecc71", "#f1c40f", "#e67e22", "#e74c3c"]

# REGLAS
rules = [
    ("Neg Grande (NG)", "Muy Bajo",  "Pelota MUY arriba -> bajar mucho"),
    ("Neg Pequeno (NP)", "Bajo",     "Pelota un poco arriba -> bajar poco"),
    ("Cero (CE)",        "Medio",    "Pelota en setpoint -> mantener"),
    ("Pos Pequeno (PP)", "Alto",     "Pelota un poco abajo -> subir poco"),
    ("Pos Grande (PG)",  "Muy Alto", "Pelota MUY abajo -> subir mucho"),
]


# ============================================================
# MOTOR DE INFERENCIA DIFUSA (Mamdani)
# ============================================================

def fuzzy_inference(error_val):
    # Fuzzificar entrada
    memberships = {}
    for name, params in input_sets.items():
        mu = trapezoidal(np.array([error_val]), *params)[0]
        memberships[name] = mu

    # Aplicar reglas (corte + agregacion)
    aggregated = np.zeros_like(pwm_range)

    for input_name, output_name, _ in rules:
        mu_input = memberships[input_name]
        if mu_input > 0:
            output_params = output_sets[output_name]
            output_mu = trapezoidal(pwm_range, *output_params)
            clipped = np.minimum(output_mu, mu_input)
            aggregated = np.maximum(aggregated, clipped)

    # Defuzzificar (centroide)
    if np.sum(aggregated) == 0:
        return 0, memberships, aggregated

    centroid = np.sum(pwm_range * aggregated) / np.sum(aggregated)
    return centroid, memberships, aggregated


# ============================================================
# GRAFICA 1: CONJUNTOS DIFUSOS DE ENTRADA
# ============================================================

def plot_input_sets(ax):
    for (name, params), color in zip(input_sets.items(), input_colors):
        y = trapezoidal(error_range, *params)
        ax.fill_between(error_range, y, alpha=0.15, color=color)
        ax.plot(error_range, y, color=color, linewidth=2, label=name)

    ax.set_title("Fuzzy Input: Error (setpoint - altura)", fontsize=13, fontweight="bold")
    ax.set_xlabel("Error (cm)", fontsize=11)
    ax.set_ylabel("Membership", fontsize=11)
    ax.set_xlim(-37, 37)
    ax.set_ylim(-0.05, 1.15)
    ax.axvline(x=0, color="gray", linestyle=":", alpha=0.5)
    ax.legend(fontsize=8, loc="upper right")
    ax.grid(True, alpha=0.3)

    ax.annotate("Pelota arriba\ndel setpoint", xy=(-25, 0.05), fontsize=8,
                color="#e74c3c", ha="center")
    ax.annotate("Pelota abajo\ndel setpoint", xy=(25, 0.05), fontsize=8,
                color="#9b59b6", ha="center")


# ============================================================
# GRAFICA 2: CONJUNTOS DIFUSOS DE SALIDA
# ============================================================

def plot_output_sets(ax):
    for (name, params), color in zip(output_sets.items(), output_colors):
        y = trapezoidal(pwm_range, *params)
        ax.fill_between(pwm_range, y, alpha=0.15, color=color)
        ax.plot(pwm_range, y, color=color, linewidth=2, label=name)

    ax.set_title("Fuzzy Output: PWM Ventilador", fontsize=13, fontweight="bold")
    ax.set_xlabel("PWM (0-1023)", fontsize=11)
    ax.set_ylabel("Membership", fontsize=11)
    ax.set_xlim(0, 1023)
    ax.set_ylim(-0.05, 1.15)
    ax.legend(fontsize=8, loc="upper right")
    ax.grid(True, alpha=0.3)

    ax.axvline(x=620, color="orange", linestyle="--", alpha=0.5)
    ax.annotate("Flotacion\nPWM=620", xy=(620, 1.08), fontsize=7, color="orange", ha="center")
    ax.axvline(x=1023, color="red", linestyle="--", alpha=0.5)
    ax.annotate("Max\nPWM=1023", xy=(1000, 1.08), fontsize=7, color="red", ha="center")


# ============================================================
# GRAFICA 3: SUPERFICIE DE CONTROL
# ============================================================

def plot_control_surface(ax):
    errors = np.linspace(-37, 37, 300)
    pwms = []
    for e in errors:
        p, _, _ = fuzzy_inference(e)
        pwms.append(p)

    ax.plot(errors, pwms, color="#e74c3c", linewidth=2.5)
    ax.fill_between(errors, pwms, alpha=0.1, color="#e74c3c")

    ax.set_title("Control Surface: Error -> PWM", fontsize=13, fontweight="bold")
    ax.set_xlabel("Error (cm)", fontsize=11)
    ax.set_ylabel("PWM Output", fontsize=11)
    ax.set_xlim(-37, 37)
    ax.set_ylim(0, 1050)
    ax.axhline(y=620, color="orange", linestyle="--", alpha=0.5, label="Flotacion (620)")
    ax.axhline(y=1023, color="red", linestyle="--", alpha=0.5, label="Max (1023)")
    ax.axvline(x=0, color="gray", linestyle=":", alpha=0.5)
    ax.legend(fontsize=9)
    ax.grid(True, alpha=0.3)


# ============================================================
# GRAFICA 4: SIMULACION TEMPORAL
# ============================================================

def simulate_system(setpoint, duration_s=60, dt=0.5):
    TUBO = 37.0
    altura = 0.0
    t_list, alt_list, pwm_list, sp_list, err_list = [], [], [], [], []

    for step in range(int(duration_s / dt)):
        t = step * dt
        error = setpoint - altura

        pwm, _, _ = fuzzy_inference(error)
        pwm = max(0, min(1023, pwm))

        # Modelo fisico simplificado (no lineal)
        # PWM < 100: no levanta
        if pwm < 620:
            fuerza = -2.0
        else:
            fuerza = (pwm - 620) * 0.125 - altura * 0.25

        noise = random.gauss(0, 0.3)
        altura += (fuerza * dt + noise)
        altura = max(0, min(TUBO, altura))

        t_list.append(t)
        alt_list.append(altura)
        pwm_list.append(pwm)
        sp_list.append(setpoint)
        err_list.append(error)

    return t_list, alt_list, pwm_list, sp_list, err_list


def plot_simulation(axes):
    ax1, ax2, ax3 = axes
    random.seed(42)

    # Setpoint que cambia: 10cm -> 25cm -> 15cm -> 30cm
    segments = [(10, 20), (25, 15), (15, 15), (30, 10)]
    t_all, alt_all, pwm_all, sp_all, err_all = [], [], [], [], []
    t_offset = 0

    for sp, dur in segments:
        t, alt, pwm, sps, err = simulate_system(sp, dur, 0.3)
        t_adj = [x + t_offset for x in t]
        t_all.extend(t_adj)
        alt_all.extend(alt)
        pwm_all.extend(pwm)
        sp_all.extend(sps)
        err_all.extend(err)
        t_offset = t_adj[-1] + 0.3

    # Altura vs Setpoint
    ax1.plot(t_all, alt_all, color="#2ecc71", linewidth=1.5, label="Altura real")
    ax1.plot(t_all, sp_all, color="#e74c3c", linewidth=1.5, linestyle="--", label="Setpoint")
    ax1.set_title("Simulation: Height Tracking", fontsize=12, fontweight="bold")
    ax1.set_ylabel("Altura (cm)", fontsize=10)
    ax1.set_ylim(-1, 40)
    ax1.axhline(y=37, color="#f39c12", linestyle=":", alpha=0.4, label="Tope tubo")
    ax1.legend(fontsize=8, loc="upper right")
    ax1.grid(True, alpha=0.3)

    # PWM
    ax2.plot(t_all, pwm_all, color="#3498db", linewidth=1.2)
    ax2.fill_between(t_all, pwm_all, alpha=0.15, color="#3498db")
    ax2.set_title("PWM Output", fontsize=12, fontweight="bold")
    ax2.set_ylabel("PWM", fontsize=10)
    ax2.set_ylim(0, 1050)
    ax2.axhline(y=620, color="orange", linestyle="--", alpha=0.4)
    ax2.axhline(y=1023, color="red", linestyle="--", alpha=0.4)
    ax2.grid(True, alpha=0.3)

    # Error
    ax3.plot(t_all, err_all, color="#9b59b6", linewidth=1.2)
    ax3.fill_between(t_all, err_all, alpha=0.1, color="#9b59b6")
    ax3.axhline(y=0, color="gray", linestyle=":", alpha=0.5)
    ax3.set_title("Error (setpoint - altura)", fontsize=12, fontweight="bold")
    ax3.set_xlabel("Tiempo (s)", fontsize=10)
    ax3.set_ylabel("Error (cm)", fontsize=10)
    ax3.grid(True, alpha=0.3)


# ============================================================
# GRAFICA 5: EJEMPLO DE INFERENCIA PASO A PASO
# ============================================================

def plot_inference_example(fig, gs_row, error_val=8.0):

    ax1 = fig.add_subplot(gs_row[0])
    ax2 = fig.add_subplot(gs_row[1])
    ax3 = fig.add_subplot(gs_row[2])

    pwm_out, memberships, aggregated = fuzzy_inference(error_val)

    # Input con linea de corte
    for (name, params), color in zip(input_sets.items(), input_colors):
        y = trapezoidal(error_range, *params)
        ax1.plot(error_range, y, color=color, linewidth=1.5, alpha=0.5)
        mu = memberships[name]
        if mu > 0:
            ax1.fill_between(error_range, np.minimum(y, mu), alpha=0.3, color=color)
            ax1.axhline(y=mu, color=color, linestyle=":", alpha=0.3)

    ax1.axvline(x=error_val, color="red", linewidth=2, linestyle="--")
    ax1.set_title(f"Step 1: Fuzzify (error={error_val})", fontsize=11, fontweight="bold")
    ax1.set_xlabel("Error (cm)")
    ax1.set_ylabel("μ")
    ax1.set_xlim(-37, 37)
    ax1.grid(True, alpha=0.2)

    # Memberships text
    txt = ""
    for name, mu in memberships.items():
        short = name.split("(")[1].replace(")", "")
        if mu > 0:
            txt += f"{short}={mu:.2f} "
    ax1.text(0.02, 0.95, txt, transform=ax1.transAxes, fontsize=8,
             verticalalignment="top", bbox=dict(boxstyle="round", facecolor="wheat", alpha=0.5))

    # Reglas activadas
    rule_texts = []
    for i, (in_name, out_name, desc) in enumerate(rules):
        mu = memberships[in_name]
        status = f"μ={mu:.2f}" if mu > 0 else "inactive"
        color = "#2ecc71" if mu > 0 else "#7f8c8d"
        rule_texts.append((f"R{i+1}: {in_name} -> {out_name}", status, color))

    ax2.set_xlim(0, 1)
    ax2.set_ylim(0, len(rules) + 1)
    ax2.set_title("Step 2: Rule Activation", fontsize=11, fontweight="bold")
    ax2.axis("off")

    for i, (rtxt, status, color) in enumerate(rule_texts):
        y_pos = len(rules) - i
        ax2.text(0.05, y_pos, rtxt, fontsize=9, color=color, verticalalignment="center")
        ax2.text(0.85, y_pos, status, fontsize=9, color=color, verticalalignment="center",
                 fontweight="bold")

    # Resultado agregado
    ax3.fill_between(pwm_range, aggregated, alpha=0.3, color="#e74c3c")
    ax3.plot(pwm_range, aggregated, color="#e74c3c", linewidth=1.5)
    ax3.axvline(x=pwm_out, color="#2ecc71", linewidth=2.5, linestyle="--")
    ax3.set_title(f"Step 3: Defuzzify -> PWM={pwm_out:.0f}", fontsize=11, fontweight="bold")
    ax3.set_xlabel("PWM")
    ax3.set_ylabel("μ")
    ax3.set_xlim(0, 1023)
    ax3.grid(True, alpha=0.2)

    ax3.annotate(f"Centroid\nPWM={pwm_out:.0f}", xy=(pwm_out, max(aggregated) * 0.7),
                 fontsize=9, color="#2ecc71", fontweight="bold",
                 ha="left" if pwm_out < 200 else "right")


# ============================================================
# GRAFICA 6: RESPUESTA A DISTANCIAS ALEATORIAS
# ============================================================

def plot_random_distances(ax):
    random.seed(123)
    distances = [random.uniform(2, 35) for _ in range(30)]
    alturas = [37 - d for d in distances]
    setpoint = 18.5

    errors = [setpoint - a for a in alturas]
    pwms = [fuzzy_inference(e)[0] for e in errors]

    x = np.arange(len(distances))
    width = 0.35

    bars1 = ax.bar(x - width/2, alturas, width, label="Altura (cm)", color="#2ecc71", alpha=0.7)
    ax.axhline(y=setpoint, color="#e74c3c", linestyle="--", linewidth=2, label=f"Setpoint ({setpoint} cm)")

    ax2 = ax.twinx()
    bars2 = ax2.bar(x + width/2, pwms, width, label="PWM", color="#3498db", alpha=0.7)
    ax2.set_ylabel("PWM", fontsize=10, color="#3498db")
    ax2.tick_params(axis="y", labelcolor="#3498db")
    ax2.set_ylim(0, 1050)

    ax.set_title("Random Distance Samples -> Fuzzy PWM Response", fontsize=12, fontweight="bold")
    ax.set_xlabel("Sample #", fontsize=10)
    ax.set_ylabel("Altura (cm)", fontsize=10, color="#2ecc71")
    ax.tick_params(axis="y", labelcolor="#2ecc71")
    ax.set_ylim(0, 42)
    ax.set_xticks(x[::3])

    lines1, labels1 = ax.get_legend_handles_labels()
    lines2, labels2 = ax2.get_legend_handles_labels()
    ax.legend(lines1 + lines2, labels1 + labels2, fontsize=8, loc="upper left")
    ax.grid(True, alpha=0.2)


# ============================================================
# GENERAR TODAS LAS GRAFICAS
# ============================================================

def main():

    # ---- PAGINA 1: Conjuntos difusos + superficie ----
    fig1, axes1 = plt.subplots(2, 2, figsize=(14, 9))
    fig1.suptitle("Fuzzy Logic Controller — Floating Ball System\n"
                  "ESP32 + HC-SR04 + PWM Fan | Tube: 37 cm",
                  fontsize=14, fontweight="bold", y=0.98)

    plot_input_sets(axes1[0, 0])
    plot_output_sets(axes1[0, 1])
    plot_control_surface(axes1[1, 0])
    plot_random_distances(axes1[1, 1])

    fig1.tight_layout(rect=[0, 0, 1, 0.94])
    fig1.savefig(os.path.join(SALIDA, "fuzzy_1_conjuntos_y_control.png"), dpi=150, bbox_inches="tight")
    print("Saved: fuzzy_1_conjuntos_y_control.png")

    # ---- PAGINA 2: Simulacion temporal ----
    fig2, axes2 = plt.subplots(3, 1, figsize=(14, 9), sharex=True)
    fig2.suptitle("Fuzzy Controller Simulation — Setpoint Tracking\n"
                  "Setpoints: 10cm -> 25cm -> 15cm -> 30cm",
                  fontsize=14, fontweight="bold", y=0.98)

    plot_simulation(axes2)

    fig2.tight_layout(rect=[0, 0, 1, 0.93])
    fig2.savefig(os.path.join(SALIDA, "fuzzy_2_simulacion_temporal.png"), dpi=150, bbox_inches="tight")
    print("Saved: fuzzy_2_simulacion_temporal.png")

    # ---- PAGINA 3: Ejemplo de inferencia paso a paso ----
    fig3 = plt.figure(figsize=(14, 10))
    fig3.suptitle("Fuzzy Inference — Step by Step Examples",
                  fontsize=14, fontweight="bold", y=0.98)

    gs = gridspec.GridSpec(2, 3, figure=fig3, hspace=0.45, wspace=0.35)

    # Ejemplo 1: error = +8 (pelota abajo)
    plot_inference_example(fig3, gs[0, :], error_val=8.0)

    # Ejemplo 2: error = -12 (pelota arriba)
    plot_inference_example(fig3, gs[1, :], error_val=-12.0)

    fig3.savefig(os.path.join(SALIDA, "fuzzy_3_inferencia_pasos.png"), dpi=150, bbox_inches="tight")
    print("Saved: fuzzy_3_inferencia_pasos.png")

    # ---- PAGINA 4: Tabla de reglas ----
    fig4, ax4 = plt.subplots(figsize=(10, 5))
    ax4.axis("off")
    fig4.suptitle("Fuzzy Rules Table — Floating Ball Controller",
                  fontsize=14, fontweight="bold")

    table_data = [
        ["Rule", "IF Error is...", "THEN PWM is...", "Description", "Range (cm)", "Range (PWM)"],
        ["R1", "Neg Grande (NG)", "Muy Bajo", "Ball WAY above setpoint -> slow fan", "[-37, -10]", "[720, 820]"],
        ["R2", "Neg Pequeno (NP)", "Bajo", "Ball slightly above -> reduce fan", "[-15, 0]", "[780, 860]"],
        ["R3", "Cero (CE)", "Medio", "Ball at setpoint -> maintain", "[-5, 5]", "[820, 888]"],
        ["R4", "Pos Pequeno (PP)", "Alto", "Ball slightly below -> increase fan", "[0, 15]", "[860, 920]"],
        ["R5", "Pos Grande (PG)", "Muy Alto", "Ball WAY below setpoint -> max fan", "[10, 37]", "[888, 1023]"],
    ]

    colors_table = [["#e5e7eb"] * 6]
    row_colors = ["#ffffff", "#f3f4f6", "#ffffff", "#f3f4f6", "#ffffff"]
    for rc in row_colors:
        colors_table.append([rc] * 6)

    table = ax4.table(cellText=table_data, cellLoc="center", loc="center",
                      cellColours=colors_table)
    table.auto_set_font_size(False)
    table.set_fontsize(10)
    table.scale(1.2, 2.0)

    for (row, col), cell in table.get_celld().items():
        cell.set_edgecolor("#555")
        cell.set_text_props(color="black")
        if row == 0:
            cell.set_text_props(fontweight="bold", color="#1d4ed8")

    fig4.tight_layout()
    fig4.savefig(os.path.join(SALIDA, "fuzzy_4_tabla_reglas.png"), dpi=150, bbox_inches="tight",
                 facecolor="white")
    print("Saved: fuzzy_4_tabla_reglas.png")

    # ---- PAGINA 5: Respuesta a escalon ----
    fig5, axes5 = plt.subplots(2, 2, figsize=(14, 9))
    fig5.suptitle("Step Response — Fuzzy Controller at Different Setpoints",
                  fontsize=14, fontweight="bold", y=0.98)

    setpoints_test = [10, 18.5, 25, 35]
    for ax, sp in zip(axes5.flat, setpoints_test):
        random.seed(7)
        t, alt, pwm, sps, err = simulate_system(sp, 30, 0.2)

        ax.plot(t, alt, color="#2ecc71", linewidth=1.5, label="Altura")
        ax.axhline(y=sp, color="#e74c3c", linestyle="--", linewidth=1.5, label=f"SP={sp} cm")
        ax.set_title(f"Setpoint = {sp} cm", fontsize=11, fontweight="bold")
        ax.set_xlabel("Tiempo (s)")
        ax.set_ylabel("Altura (cm)")
        ax.set_ylim(-1, 40)
        ax.axhline(y=37, color="#f39c12", linestyle=":", alpha=0.4)
        ax.legend(fontsize=8)
        ax.grid(True, alpha=0.3)

    fig5.tight_layout(rect=[0, 0, 1, 0.93])
    fig5.savefig(os.path.join(SALIDA, "fuzzy_5_respuesta_escalon.png"), dpi=150, bbox_inches="tight")
    print("Saved: fuzzy_5_respuesta_escalon.png")

    print("\n=== 5 graficas generadas ===")
    plt.show()


if __name__ == "__main__":
    main()
