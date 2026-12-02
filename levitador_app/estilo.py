"""Constantes, colores y utilidades de la interfaz."""

from __future__ import annotations

import math
import numpy as np
import os
from matplotlib.colors import to_rgba


# =============================================================================
# 6. Interfaz
# =============================================================================

CARPETA_APP = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CARPETA_SESIONES = os.path.join(CARPETA_APP, "datos", "sesiones")
PERIODO_COLA_MS = 50
PERIODO_REDIBUJO_MS = 500     # como máximo 2 redibujos por segundo (más lento si dibujar es caro)
PERIODO_PANEL_S = 0.2
ESPERA_ESTADO_MS = 2500
MAX_LINEAS_POR_TICK = 2000
MAX_LINEAS_MONITOR = 500
MAX_ETIQUETAS = 40
TAM_FIGURA = (11.0, 6.8)

P_RESP = "Respuesta"
P_COMP = "Comparar métodos"
P_PWM = "PWM vs Altura"
P_DIF = "Lógica Difusa"
P_MON = "Monitor"
PESTANAS = (P_RESP, P_COMP, P_PWM, P_DIF, P_MON)

TEXTO_AYUDA_INICIAR = ("INICIAR calibra solo: apaga, mide el fondo, sube la PWM hasta que la pelota "
                       "despega y luego controla.")
DESCRIPCION_ESTADO = {"IDLE": "Detenido", "MANUAL": "PWM manual", "BARRIDO": "Barrido PWM–altura",
                      "CAL_REPOSO": "Calibrando: fondo", "CAL_RAMPA": "Calibrando: rampa",
                      "CONTROL": "Controlando"}
TIPOS_DE_DATOS = ("D,", "C,", "B,", "M,")  # el monitor puede ocultarlas para ver solo eventos

FONDO_FIGURA = "#ffffff"
TINTA = "#1f2328"           # líneas y textos sobre fondo blanco
ESTILO_MPL = {
    "figure.facecolor": FONDO_FIGURA, "savefig.facecolor": FONDO_FIGURA,
    "axes.facecolor": "#ffffff", "axes.edgecolor": "#6b7280", "axes.labelcolor": TINTA,
    "axes.titlecolor": TINTA, "axes.titlesize": 11, "axes.grid": True,
    "grid.color": "#d9dce1", "grid.linewidth": 0.6, "text.color": TINTA,
    "xtick.color": "#374151", "ytick.color": "#374151", "font.size": 9,
    "legend.facecolor": "#ffffff", "legend.edgecolor": "#9ca3af", "legend.framealpha": 0.92,
}
COLORES_CUADRANTE = ("#e74c3c", "#f1c40f", "#2ecc71", "#9b59b6")
ETIQUETAS_CUADRANTE = ("e+ de−  abajo, subiendo hacia ref", "e− de−  arriba, sigue subiendo",
                       "e− de+  arriba, bajando hacia ref", "e+ de+  abajo, sigue bajando")
RGBA_CUADRANTE = np.array([to_rgba(c) for c in COLORES_CUADRANTE])
COLOR_METODO = {"CENTROIDE": "#1f77b4", "CENTRO_SUMAS": "#d97706", "MEDIA_MAXIMOS": "#a21caf",
                "NEURONAL": "#15803d", "REFUERZO": "#b91c1c", "HIBRIDO": "#111827"}
COLORES_CONJUNTOS = ("#e74c3c", "#f39c12", "#555b63", "#3498db", "#9b59b6")
PALETA_CURVAS = ("#4aa3df", "#f39c12", "#2ecc71", "#e056fd", "#e74c3c", "#1abc9c",
                 "#b8860b", "#555b63", "#ff7f50", "#7f8cff", "#a3e048", "#ff6b9d")
COLOR_FLAG = {"OK": "#2ecc71", "TOPE": "#f1c40f", "FALLO": "#e74c3c"}
COLOR_BANDA = "#1abc9c"
COLOR_TS = "#0077b6"
COLOR_PICOS = "#ff9f43"
VERDE, VERDE_OSCURO = "#1e8e3e", "#176f30"
ROJO, ROJO_OSCURO = "#c0392b", "#962d22"
GRIS, GRIS_CLARO, ROJO_TEXTO = "#9aa0a6", "#c8ccd2", "#ff7b72"


def _cuadrantes(e, de):
    """0: (e+, de−) · 1: (e−, de−) · 2: (e−, de+) · 3: (e+, de+)."""
    return np.where(e > 0, np.where(de > 0, 3, 0), np.where(de > 0, 2, 1))


def tramos_por_cuadrante(t, e, de):
    """
    Polilíneas de segmentos consecutivos del mismo cuadrante y el cuadrante de cada una.
    El segmento k (muestra k → k+1) toma el cuadrante de la muestra k. Agrupar evita crear un
    trazo por muestra (con 20000 puntos dibujar segmento a segmento se vuelve lento).
    """
    cuadrante = _cuadrantes(e[:-1], de[:-1])
    cortes = np.flatnonzero(np.diff(cuadrante)) + 1
    inicios = np.r_[0, cortes]
    fines = np.r_[cortes, len(cuadrante)]
    puntos = np.column_stack((t, e))
    return [puntos[a:b + 1] for a, b in zip(inicios, fines)], cuadrante[inicios]


def _indices_espaciados(tiempos, separacion):
    """Índices a etiquetar sin que los textos se encimen (las marcas se dibujan todas)."""
    elegidos, ultimo = [], -math.inf
    for k, t in enumerate(tiempos):
        if t - ultimo >= separacion:
            elegidos.append(k)
            ultimo = t
            if len(elegidos) == MAX_ETIQUETAS:
                break
    return elegidos


def _limite_simetrico(valores, minimo=5.0):
    """Límite ± del eje de error con margen para las etiquetas de los picos."""
    return max(minimo, 1.25 * float(np.max(np.abs(valores)))) if len(valores) else minimo


def _fmt(valor, formato, unidad=""):
    return "—" if valor is None else f"{valor:{formato}}{unidad}"
