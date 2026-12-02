"""Interpretación de las líneas serie del ESP32."""

from __future__ import annotations

import math
from dataclasses import dataclass


# =============================================================================
# 2. Protocolo serie (especificación 7.2)
# =============================================================================

METODOS_DIFUSOS = ("CENTROIDE", "CENTRO_SUMAS", "MEDIA_MAXIMOS")
METODOS = METODOS_DIFUSOS + ("NEURONAL", "REFUERZO", "HIBRIDO")  # índice = n de MET:n
NOMBRE_METODO = {"CENTROIDE": "Centroide", "CENTRO_SUMAS": "Centro de sumas",
                 "MEDIA_MAXIMOS": "Media de máximos", "NEURONAL": "Red neuronal",
                 "REFUERZO": "Refuerzo (PPO)", "HIBRIDO": "Híbrido (atención)"}
SIGLA_METODO = {"CENTROIDE": "COG", "CENTRO_SUMAS": "COS", "MEDIA_MAXIMOS": "MOM"}
FLAGS = ("OK", "TOPE", "FALLO")
ESTADOS = ("IDLE", "MANUAL", "BARRIDO", "CAL_REPOSO", "CAL_RAMPA", "CONTROL")
FASES_CALIBRACION = ("REPOSO", "RAMPA")
DIRECCIONES_BARRIDO = ("SUBE", "BAJA")
ERRORES_QUE_DETIENEN = ("SENSOR_SIN_ECO", "CAL_SENSOR", "NO_DESPEGA")


@dataclass(frozen=True)
class LineaD:
    t_ms: int
    h: float
    sp: float
    e: float
    de: float
    mu_e: tuple
    mu_de: tuple
    u_cog: float
    u_cos: float
    u_mom: float
    u_apl: float
    pwm_eq: int
    pwm: int
    flag: str
    metodo: str


@dataclass(frozen=True)
class LineaC:
    t_ms: int
    fase: str
    d_med: float
    h: float
    pwm: int


@dataclass(frozen=True)
class LineaB:
    t_ms: int
    pwm: int
    d_med: float
    h: float


@dataclass(frozen=True)
class LineaM:
    t_ms: int
    d_med: float
    h: float
    pwm: int
    flag: str


@dataclass(frozen=True)
class LineaT:
    e: float
    de: float
    u_cog: float
    u_cos: float
    u_mom: float


@dataclass(frozen=True)
class LineaST:
    estado: str
    metodo: str
    sp: float
    d0: float
    pwm_desp: int
    pwm_eq: float
    u_n: int
    pwm: int
    e_n: float
    de_n: float
    u_frac: float
    ki: float
    trig: int
    echo: int
    fan: int


@dataclass(frozen=True)
class Evento:
    codigo: str
    datos: tuple


def _real(texto):
    valor = float(texto)
    if not math.isfinite(valor):
        raise ValueError(texto)
    return valor


def _tiempo(texto):
    valor = int(texto)
    if valor < 0:
        raise ValueError(texto)
    return valor


def _pwm(texto):
    valor = int(texto)
    if not 0 <= valor <= 1023:
        raise ValueError(texto)
    return valor


def _mu(texto):
    valor = _real(texto)
    if not -0.001 <= valor <= 1.001:  # %.3f: admite solo el error de redondeo
        raise ValueError(texto)
    return valor


def _opcion(texto, opciones):
    if texto not in opciones:
        raise ValueError(texto)
    return texto


def _parsear_d(c):
    return LineaD(_tiempo(c[1]), _real(c[2]), _real(c[3]), _real(c[4]), _real(c[5]),
                  tuple(_mu(x) for x in c[6:11]), tuple(_mu(x) for x in c[11:16]),
                  _real(c[16]), _real(c[17]), _real(c[18]), _real(c[19]),
                  _pwm(c[20]), _pwm(c[21]), _opcion(c[22], FLAGS), _opcion(c[23], METODOS))


def _parsear_c(c):
    return LineaC(_tiempo(c[1]), _opcion(c[2], FASES_CALIBRACION), _real(c[3]), _real(c[4]), _pwm(c[5]))


def _parsear_b(c):
    return LineaB(_tiempo(c[1]), _pwm(c[2]), _real(c[3]), _real(c[4]))


def _parsear_m(c):
    return LineaM(_tiempo(c[1]), _real(c[2]), _real(c[3]), _pwm(c[4]), _opcion(c[5], FLAGS))


def _parsear_t(c):
    return LineaT(*(_real(x) for x in c[1:6]))


def _parsear_st(c):
    return LineaST(_opcion(c[1], ESTADOS), _opcion(c[2], METODOS), _real(c[3]), _real(c[4]),
                   int(c[5]), _real(c[6]), int(c[7]), _pwm(c[8]), _real(c[9]), _real(c[10]),
                   _real(c[11]), _real(c[12]), int(c[13]), int(c[14]), int(c[15]))


def _parsear_ev(c):
    codigo = c[1]
    if not codigo or not codigo.replace("_", "").isalnum() or codigo != codigo.upper():
        raise ValueError(codigo)
    return Evento(codigo, tuple(c[2:]))


# tipo de línea -> (número exacto de campos o None si es variable, intérprete)
_INTERPRETES = {
    "D": (24, _parsear_d),
    "C": (6, _parsear_c),
    "B": (5, _parsear_b),
    "M": (6, _parsear_m),
    "T": (6, _parsear_t),
    "ST": (16, _parsear_st),
    "EV": (None, _parsear_ev),
}


def parsear_linea(texto):
    """Convierte una línea del ESP32 en su objeto, o None si está incompleta o corrupta."""
    campos = texto.strip().split(",")
    tipo = _INTERPRETES.get(campos[0])
    if tipo is None:
        return None
    n_campos, interprete = tipo
    if (n_campos is not None and len(campos) != n_campos) or (n_campos is None and len(campos) < 2):
        return None
    try:
        return interprete(campos)
    except ValueError:
        return None


def describir_error(codigo, datos):
    """Texto para el banner rojo a partir de EV,ERROR,<CODIGO>[,detalle]."""
    detalle = ", ".join(datos)
    if codigo == "SENSOR_SIN_ECO":
        return "El sensor dejó de responder (~1 s sin eco): el ventilador se apagó."
    if codigo == "CAL_SENSOR":
        return f"Calibración fallida: el sensor no mide bien el fondo del tubo ({detalle})."
    if codigo == "NO_DESPEGA":
        return f"La pelota no despegó ni tras 30 s con PWM 1023 (d0 = {detalle} cm). Revise ventilador y alimentación."
    if codigo == "SP_FUERA_RANGO" and len(datos) >= 2:
        return f"Setpoint fuera de rango: se acepta de {datos[0]} a {datos[1]} cm."
    if codigo == "COMANDO_DESCONOCIDO":
        return f"El ESP32 no reconoció el comando «{detalle}»."
    if codigo == "OCUPADO":
        return f"«{detalle}» no se permite en el estado actual (pulse DETENER primero)."
    if codigo == "PARAMETRO":
        return f"Parámetro inválido o fuera de rango ({detalle})."
    return f"Error {codigo} {detalle}".strip()
