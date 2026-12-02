"""Métricas de la respuesta."""

from __future__ import annotations

import numpy as np
from dataclasses import dataclass


# =============================================================================
# 3. Métricas de la respuesta (especificación 8.2)
# =============================================================================

TOLERANCIA = 1.5            # banda ±1.5 cm
TOLERANCIA_AMPLIA = 3.0     # banda ±3 cm
T_ESTACIONARIO = 30.0       # los % de permanencia se miden desde 30 s
T_MIN_ESTABLE = 3.0         # t_s exige al menos 3 s seguidos dentro de la banda
VENTANA_E_FINAL = 3.0       # e final = promedio de los últimos 3 s (el ruido del sensor engaña con 1 muestra)
DURACION_MIN_COMPARAR = 20.0


@dataclass(frozen=True)
class Metricas:
    e0: float
    e_final: float
    t_s: float | None
    sobreimpulso: float
    sobreimpulso_pct: float | None
    iae: float
    pct_tol: float | None
    pct_tol_amplia: float | None
    cruces: tuple   # tiempos b1, b2...
    picos: tuple    # (t, e) de c1, c2...


def cruces_y_picos(t, e, tol=TOLERANCIA):
    """
    Cruces por la referencia con histéresis de media tolerancia: un cruce cuenta cuando e pasa de
    más allá de +tol/2 a más allá de −tol/2 (o al revés); su tiempo es el último paso por cero
    (interpolado). Pico c_k = máximo |e| entre el cruce b_k y el siguiente (o el final).
    """
    histeresis = tol / 2.0
    tl = [float(x) for x in t]
    el = [float(x) for x in e]
    cruces, inicios = [], []
    lado = 0
    ultimo_cambio = 0
    for k, ek in enumerate(el):
        if k and (el[k - 1] > 0.0) != (ek > 0.0):
            ultimo_cambio = k
        if ek > histeresis:
            nuevo = 1
        elif ek < -histeresis:
            nuevo = -1
        else:
            continue
        if lado and nuevo != lado:
            a, b = el[ultimo_cambio - 1], el[ultimo_cambio]
            t_a, t_b = tl[ultimo_cambio - 1], tl[ultimo_cambio]
            cruces.append(t_a + (t_b - t_a) * a / (a - b))
            inicios.append(ultimo_cambio)
        lado = nuevo
    picos = []
    for i0, i1 in zip(inicios, inicios[1:] + [len(el)]):
        k = max(range(i0, i1), key=lambda n: abs(el[n]))
        picos.append((tl[k], el[k]))
    return tuple(cruces), tuple(picos)


def tiempo_establecimiento(t, abs_e, tol=TOLERANCIA):
    """Instante desde el cual |e| ≤ tol hasta el final, si ese tramo dura al menos 3 s."""
    fuera = np.flatnonzero(abs_e > tol)
    inicio = int(fuera[-1]) + 1 if fuera.size else 0
    if inicio >= len(t) or t[-1] - t[inicio] < T_MIN_ESTABLE:
        return None
    return float(t[inicio])


def calcular_metricas(t, e):
    t = np.asarray(t, dtype=float)
    e = np.asarray(e, dtype=float)
    abs_e = np.abs(e)
    e0 = float(e[0])
    # Sobreimpulso: cuánto pasa la pelota al otro lado de la referencia respecto de donde empezó.
    if e0 > 0:
        sobre = max(0.0, -float(e.min()))
    elif e0 < 0:
        sobre = max(0.0, float(e.max()))
    else:
        sobre = float(abs_e.max())
    estacionario = t >= T_ESTACIONARIO
    hay_estacionario = bool(estacionario.any())
    cruces, picos = cruces_y_picos(t, e)
    return Metricas(
        e0=e0,
        e_final=float(e[t >= t[-1] - VENTANA_E_FINAL].mean()),
        t_s=tiempo_establecimiento(t, abs_e),
        sobreimpulso=sobre,
        sobreimpulso_pct=100.0 * sobre / abs(e0) if abs(e0) > TOLERANCIA else None,
        iae=float(np.trapezoid(abs_e, t)) if len(t) > 1 else 0.0,
        pct_tol=100.0 * float(np.mean(abs_e[estacionario] <= TOLERANCIA)) if hay_estacionario else None,
        pct_tol_amplia=(100.0 * float(np.mean(abs_e[estacionario] <= TOLERANCIA_AMPLIA))
                        if hay_estacionario else None),
        cruces=cruces,
        picos=picos,
    )


def metricas_ventana(t, e, inicio, fin):
    """(% en ±1.5, % en ±3, IAE/s) dentro de [inicio, fin]; None si la ventana no tiene datos."""
    dentro = (t >= inicio) & (t <= fin)
    if np.count_nonzero(dentro) < 2:
        return None
    abs_e, tv = np.abs(e[dentro]), t[dentro]
    duracion = tv[-1] - tv[0]
    return (100.0 * float(np.mean(abs_e <= TOLERANCIA)),
            100.0 * float(np.mean(abs_e <= TOLERANCIA_AMPLIA)),
            float(np.trapezoid(abs_e, tv)) / duracion if duracion > 0 else None)


def tabla_comparacion(corridas_por_metodo):
    """
    Métricas comparables de la última corrida (≥ 20 s) de cada método, en la ventana común
    [30 s, duración mínima]. Si alguna corrida dura 30 s o menos, la ventana es [0, duración mínima].
    El sobreimpulso y t_s se calculan sobre la duración común, para que la comparación sea justa.
    Devuelve (inicio, fin, {metodo: fila}) o None si no hay corridas.
    """
    if not corridas_por_metodo:
        return None
    fin = min(c.duracion for c in corridas_por_metodo.values())
    inicio = T_ESTACIONARIO if fin > T_ESTACIONARIO else 0.0
    filas = {}
    for metodo, corrida in corridas_por_metodo.items():
        t, e = corrida.columna("t"), corrida.columna("e")
        comun = t <= fin
        transitorio = calcular_metricas(t[comun], e[comun])
        ventana = metricas_ventana(t, e, inicio, fin) or (None, None, None)
        filas[metodo] = {
            "corrida": corrida,
            "pct_tol": ventana[0],
            "pct_tol_amplia": ventana[1],
            "iae_s": ventana[2],
            "sobreimpulso": transitorio.sobreimpulso,
            "t_s": transitorio.t_s,
        }
    return inicio, fin, filas
