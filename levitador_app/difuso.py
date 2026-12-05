"""Controlador difuso: mismas fórmulas que firmware/levitador/src/modos/ (fuzzy_* y comun/difuso_base)."""

from __future__ import annotations

import math
from dataclasses import dataclass


# =============================================================================
# 1. Controlador difuso — idéntico al firmware (especificación 5.2–5.6)
# =============================================================================

ETIQUETAS_ENTRADA = ("NG", "NP", "Z", "PP", "PG")
ETIQUETAS_SALIDA = ("NG", "NM", "NP", "Z", "PP", "PM", "PG")
CENTROS_ENTRADA = (-1.0, -0.5, 0.0, 0.5, 1.0)
SEMIANCHO_ENTRADA = 0.5
CENTROS_SALIDA = tuple(-1.0 + k / 3.0 for k in range(7))
N_GRID = 401
MALLA_Z = tuple(-1.0 + 2.0 * n / (N_GRID - 1) for n in range(N_GRID))
PESOS_Z = tuple(0.5 if n in (0, N_GRID - 1) else 1.0 for n in range(N_GRID))
TOL_MOM = 1e-6


def recortar(x, minimo, maximo):
    return minimo if x < minimo else maximo if x > maximo else x


def redondear_c(x):
    """round() de C (mitades lejos de cero), como el firmware; el de Python redondea a par."""
    return math.floor(x + 0.5) if x >= 0 else -math.floor(-x + 0.5)


def pertenencias_entrada(x):
    """μ de NG..PG para una entrada normalizada. Al recortar x a [−1, 1] los extremos son hombros."""
    x = recortar(x, -1.0, 1.0)
    return tuple(max(0.0, 1.0 - abs(x - c) / SEMIANCHO_ENTRADA) for c in CENTROS_ENTRADA)


def pertenencia_salida(k, z):
    return max(0.0, 1.0 - 3.0 * abs(z - CENTROS_SALIDA[k]))


# μ_k(z_n) de los 7 conjuntos de salida sobre la malla (NG y PG quedan como medios triángulos).
MU_SALIDA_MALLA = tuple(tuple(pertenencia_salida(k, z) for z in MALLA_Z) for k in range(7))


def consecuente(i, j):
    """Conjunto de salida de la regla (e_i, de_j): tabla diagonal clásica de un PD difuso."""
    return int(recortar((i - 2) + (j - 2), -3, 3)) + 3


@dataclass(frozen=True)
class ResultadoDifuso:
    fuerzas: tuple        # w_ij (5×5): filas = e, columnas = de
    agregado_max: tuple   # A(z_n)
    agregado_suma: tuple  # S(z_n)
    u_cog: float
    u_cos: float
    u_mom: float


def _centro_ponderado(valores):
    """Σ ω z v / Σ ω v con pesos trapezoidales; 0 si el área es nula."""
    num = den = 0.0
    for z, peso, v in zip(MALLA_Z, PESOS_Z, valores):
        num += peso * z * v
        den += peso * v
    return num / den if den > 0.0 else 0.0


def _media_maximos(agregado):
    m = max(agregado)
    if m <= 0.0:
        return 0.0
    elegidos = [z for z, a in zip(MALLA_Z, agregado) if a >= m - TOL_MOM]
    return sum(elegidos) / len(elegidos)


def inferir(mu_e, mu_de):
    """Mamdani: AND = mínimo, implicación por recorte; agregados por máximo y por suma."""
    fuerzas = tuple(tuple(min(mu_e[i], mu_de[j]) for j in range(5)) for i in range(5))
    a_max = [0.0] * N_GRID
    a_suma = [0.0] * N_GRID
    for i in range(5):
        for j in range(5):
            w = fuerzas[i][j]
            if w <= 0.0:
                continue  # una regla con fuerza 0 no aporta ni al máximo ni a la suma
            fila = MU_SALIDA_MALLA[consecuente(i, j)]
            for n in range(N_GRID):
                r = w if w < fila[n] else fila[n]
                if r > a_max[n]:
                    a_max[n] = r
                a_suma[n] += r  # regla por regla, aunque dos reglas compartan consecuente
    return ResultadoDifuso(fuerzas, tuple(a_max), tuple(a_suma),
                           _centro_ponderado(a_max), _centro_ponderado(a_suma), _media_maximos(a_max))


def pertenencias_fisicas(e, de, e_n, de_n):
    """μ de las dos entradas a partir de e (cm) y de (cm/s), normalizando con E_N y DE_N."""
    return pertenencias_entrada(e / e_n), pertenencias_entrada(de / de_n)
