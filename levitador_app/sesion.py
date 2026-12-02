"""Modelo de la sesión (no depende de la interfaz)."""

from __future__ import annotations

import numpy as np
from .protocolo import (DIRECCIONES_BARRIDO, ERRORES_QUE_DETIENEN, Evento, LineaB, LineaC, LineaD, LineaM, LineaST, LineaT, METODOS, _opcion, _pwm, _real, describir_error, parsear_linea)
from .metricas import (DURACION_MIN_COMPARAR)
from .difuso import (redondear_c)


# =============================================================================
# 4. Modelo de la sesión (no depende de la interfaz)
# =============================================================================

DIST_MIN = 3.5
U_N_MIN = 60
TOL_SP = 0.005  # el sp viaja con 2 decimales
GANANCIAS_DEFECTO = {"E_N": 10.0, "DE_N": 30.0, "U_FRAC": 0.20, "KI": 2.0}
RANGOS_GANANCIAS = {"E_N": (1.0, 40.0), "DE_N": (2.0, 200.0), "U_FRAC": (0.02, 1.0), "KI": (0.0, 50.0)}
MAX_PUNTOS_CORRIDA = 20000
MAX_CORRIDAS = 30
MAX_CURVAS = 12
MAX_PUNTOS_CURVA = 20000
RECORTE_POR_EXCESO = 1000  # al llenarse un búfer se descartan de una vez los 1000 puntos más viejos

COLUMNAS_CORRIDA = ("t", "h", "sp", "e", "de", "u_cog", "u_cos", "u_mom", "u_apl", "pwm_eq", "pwm")
ENCABEZADO_CSV_CORRIDA = ("tiempo_s", "altura_cm", "setpoint_cm", "error_cm", "de_cm_s", "u_centroide",
                          "u_centro_sumas", "u_media_maximos", "u_aplicada", "pwm_eq", "pwm", "flag", "metodo")


class Corrida:
    """Datos de control desde EV,CONTROL_INICIO hasta STOP/error; un solo método y un solo sp."""

    def __init__(self, metodo, sp):
        self.metodo = metodo
        self.sp = sp
        self.numero = None          # se asigna con la primera línea D (no se numeran corridas vacías)
        self.t0_ms = None
        self.ultimo_t_ms = None
        self.descartados = 0
        self._datos = {nombre: [] for nombre in COLUMNAS_CORRIDA}
        self._flags = []

    def __len__(self):
        return len(self._flags)

    @property
    def duracion(self):
        return self._datos["t"][-1] if self._flags else 0.0

    def admite(self, d):
        """Una línea D con otro método, otro sp o un reloj que retrocede (reinicio) abre otra corrida."""
        return (d.metodo == self.metodo and abs(d.sp - self.sp) <= TOL_SP
                and (self.ultimo_t_ms is None or d.t_ms >= self.ultimo_t_ms))

    def agregar(self, d):
        if self.t0_ms is None:
            self.t0_ms = d.t_ms
        self.ultimo_t_ms = d.t_ms
        valores = ((d.t_ms - self.t0_ms) / 1000.0, d.h, d.sp, d.e, d.de, d.u_cog, d.u_cos, d.u_mom,
                   d.u_apl, d.pwm_eq, d.pwm)
        for nombre, valor in zip(COLUMNAS_CORRIDA, valores):
            self._datos[nombre].append(valor)
        self._flags.append(d.flag)
        if len(self._flags) > MAX_PUNTOS_CORRIDA:
            for lista in self._datos.values():
                del lista[:RECORTE_POR_EXCESO]
            del self._flags[:RECORTE_POR_EXCESO]
            self.descartados += RECORTE_POR_EXCESO

    def columna(self, nombre):
        return np.asarray(self._datos[nombre], dtype=float)

    def filas_csv(self):
        d = self._datos
        for k, flag in enumerate(self._flags):
            yield (f"{d['t'][k]:.3f}", f"{d['h'][k]:.2f}", f"{d['sp'][k]:.2f}", f"{d['e'][k]:.2f}",
                   f"{d['de'][k]:.2f}", f"{d['u_cog'][k]:.4f}", f"{d['u_cos'][k]:.4f}",
                   f"{d['u_mom'][k]:.4f}", f"{d['u_apl'][k]:.4f}", d["pwm_eq"][k], d["pwm"][k],
                   flag, self.metodo)


class Curva:
    """Una curva PWM–altura (rampa + control, un barrido, PWM manual...)."""

    def __init__(self, numero, nombre, tipo):
        self.numero = numero
        self.nombre = f"{nombre} #{numero}"
        self.tipo = tipo
        self.t_ms, self.pwm, self.h, self.origen = [], [], [], []

    def __len__(self):
        return len(self.pwm)

    def agregar(self, origen, t_ms, pwm, h):
        self.origen.append(origen)
        self.t_ms.append(t_ms)
        self.pwm.append(pwm)
        self.h.append(h)
        if len(self.pwm) > MAX_PUNTOS_CURVA:
            for lista in (self.origen, self.t_ms, self.pwm, self.h):
                del lista[:RECORTE_POR_EXCESO]


class Sesion:
    """
    Lo que la app sabe del ESP32 y todo lo recibido. `cambios` acumula qué partes cambiaron
    ('panel', 'respuesta', 'comparar', 'pwm', 'difusa', 'error', 'ganancias', 'pines', 'espera')
    para que la interfaz actualice solo eso.
    """

    def __init__(self):
        self.estado = None
        self.metodo = None
        self.sp = None
        self.h = None
        self.pwm = None
        self.flag = None
        self.d0 = None
        self.pwm_desp = None
        self.pwm_eq = None
        self.u_n = None
        self.ganancias = dict(GANANCIAS_DEFECTO)  # el firmware arranca con estos (no guarda nada)
        self.espera_ms = None
        self.pines = None
        self.ultimo_error = None      # (codigo, texto)
        self.ultima_difusa = None     # (LineaD | LineaT, contexto)
        self.corridas = []
        self.activa = None
        self.num_corridas = 0
        self.curvas = []
        self.curva_actual = None
        self.num_curvas = 0
        self.lineas_validas = 0
        self.lineas_invalidas = 0
        self.cambios = set()
        self._manejadores = {LineaD: self._linea_d, LineaC: self._linea_c, LineaB: self._linea_b,
                             LineaM: self._linea_m, LineaT: self._linea_t, LineaST: self._linea_st,
                             Evento: self._evento}
        self._eventos = {
            "LISTO": self._ev_listo, "CAL_INICIO": self._ev_cal_inicio, "CAL_D0": self._ev_cal_d0,
            "CAL_OK": self._ev_cal_ok, "CONTROL_INICIO": self._ev_control_inicio, "STOP": self._ev_stop,
            "SP": self._ev_sp, "METODO": self._ev_metodo, "MANUAL": self._ev_manual, "GAN": self._ev_gan,
            "ESPERA": self._ev_espera, "BARRIDO_INICIO": self._ev_barrido_inicio,
            "BARRIDO_FIN": self._ev_barrido_fin, "PINES": self._ev_pines, "ERROR": self._ev_error,
        }

    # ---- entrada -------------------------------------------------------------
    def procesar(self, texto):
        """Aplica una línea recibida. Devuelve su objeto, o None si se ignoró por mal formada."""
        objeto = parsear_linea(texto)
        if objeto is not None:
            try:
                self._manejadores[type(objeto)](objeto)
            except (ValueError, IndexError):
                objeto = None  # evento con datos corruptos: los manejadores validan antes de modificar
        if objeto is None:
            self.lineas_invalidas += 1
        else:
            self.lineas_validas += 1
        return objeto

    def tomar_cambios(self):
        cambios, self.cambios = self.cambios, set()
        return cambios

    @property
    def h_max(self):
        return self.d0 - DIST_MIN if self.d0 is not None else None

    # ---- corridas ------------------------------------------------------------
    def _abrir_corrida(self, metodo, sp):
        self.activa = Corrida(metodo, sp)

    def _cerrar_corrida(self):
        if self.activa is not None:
            self.activa = None
            self.cambios.update(("respuesta", "comparar"))

    def nueva_corrida_manual(self):
        """Botón «Nueva corrida»: corta la corrida en curso y sigue en una nueva. False si no hay control."""
        c = self.activa
        if c is None or c.numero is None:
            return False
        self._cerrar_corrida()
        self._abrir_corrida(c.metodo, c.sp)
        return True

    def conexion_terminada(self):
        self._cerrar_corrida()  # sin datos no se sabe qué pasó: la corrida no puede continuar

    def corridas_comparables(self):
        """Última corrida de al menos 20 s de cada método."""
        elegidas = {}
        for c in reversed(self.corridas):
            if c.metodo not in elegidas and c.duracion >= DURACION_MIN_COMPARAR:
                elegidas[c.metodo] = c
        return elegidas

    def _recortar_corridas(self):
        protegidas = {id(c) for c in self.corridas_comparables().values()} | {id(self.activa)}
        while len(self.corridas) > MAX_CORRIDAS:
            vieja = next((c for c in self.corridas if id(c) not in protegidas), None)
            if vieja is None:
                break
            self.corridas.remove(vieja)

    # ---- curvas PWM–altura ---------------------------------------------------
    def nueva_curva(self, nombre="Curva", tipo="libre"):
        self.num_curvas += 1
        self.curva_actual = Curva(self.num_curvas, nombre, tipo)
        self.curvas.append(self.curva_actual)
        del self.curvas[:-MAX_CURVAS]
        self.cambios.add("pwm")

    def _punto_curva(self, origen, t_ms, pwm, h):
        if h < 0:
            return  # h = −1: el fondo (d0) aún no se midió
        if origen == "M" and (self.curva_actual is None or self.curva_actual.tipo != "manual"):
            self.nueva_curva("Manual", "manual")
        elif self.curva_actual is None:
            self.nueva_curva("Control" if origen == "D" else "Curva", "libre")
        self.curva_actual.agregar(origen, t_ms, pwm, h)
        self.cambios.add("pwm")

    # ---- líneas de datos -----------------------------------------------------
    def _linea_d(self, d):
        self.estado, self.metodo, self.sp = "CONTROL", d.metodo, d.sp
        self.h, self.pwm, self.flag, self.pwm_eq = d.h, d.pwm, d.flag, d.pwm_eq
        c = self.activa
        if c is not None and not c.admite(d):
            self._cerrar_corrida()
            c = None
        if c is None:
            self._abrir_corrida(d.metodo, d.sp)
            c = self.activa
        if c.numero is None:
            self.num_corridas += 1
            c.numero = self.num_corridas
            self.corridas.append(c)
            self._recortar_corridas()
        c.agregar(d)
        self.ultima_difusa = (d, f"control en vivo — corrida #{c.numero}, t = {c.duracion:.1f} s")
        self._punto_curva("D", d.t_ms, d.pwm, d.h)
        self.cambios.update(("panel", "respuesta", "comparar", "difusa"))

    def _linea_c(self, c):
        if self.estado not in ("CAL_REPOSO", "CAL_RAMPA", "BARRIDO"):
            self.estado = "CAL_" + c.fase
        self.h = c.h if c.h >= 0 else None
        self.pwm = c.pwm
        if c.fase == "RAMPA":
            self._punto_curva("C", c.t_ms, c.pwm, c.h)
        self.cambios.add("panel")

    def _linea_b(self, b):
        self.estado = "BARRIDO"
        self.h = b.h if b.h >= 0 else None
        self.pwm = b.pwm
        self._punto_curva("B", b.t_ms, b.pwm, b.h)
        self.cambios.add("panel")

    def _linea_m(self, m):
        self.h = m.h if m.h >= 0 else None
        self.pwm, self.flag = m.pwm, m.flag
        if self.estado == "MANUAL":  # en IDLE llega una M cada 200 ms con PWM 0: no es una curva
            self._punto_curva("M", m.t_ms, m.pwm, m.h)
        self.cambios.add("panel")

    def _linea_t(self, t):
        self.ultima_difusa = (t, f"prueba TEST:{t.e:g},{t.de:g} (no se aplica al ventilador)")
        self.cambios.add("difusa")

    def _linea_st(self, st):
        if st.estado != "CONTROL":
            self._cerrar_corrida()
        self.estado, self.metodo, self.sp, self.pwm = st.estado, st.metodo, st.sp, st.pwm
        self.d0 = st.d0 if st.d0 >= 0 else None
        self.pwm_desp = st.pwm_desp if st.pwm_desp >= 0 else None
        self.pwm_eq = st.pwm_eq if st.pwm_eq > 0 else None
        self.u_n = st.u_n if st.u_n > 0 else None
        self.ganancias = {"E_N": st.e_n, "DE_N": st.de_n, "U_FRAC": st.u_frac, "KI": st.ki}
        self.pines = (st.trig, st.echo, st.fan)
        self.cambios.update(("panel", "ganancias", "pines", "difusa", "pwm"))

    # ---- eventos -------------------------------------------------------------
    def _evento(self, ev):
        manejador = self._eventos.get(ev.codigo)
        if manejador is not None:  # un código nuevo no rompe nada: se ve en el monitor
            manejador(ev.datos)
            self.cambios.add("panel")

    def _ev_listo(self, datos):
        self._cerrar_corrida()  # el ESP32 se reinició
        self.estado, self.pwm = "IDLE", 0

    def _ev_cal_inicio(self, datos):
        self._cerrar_corrida()
        self.estado = "CAL_REPOSO"
        # Todo se mide de nuevo en cada INICIO (principio 1): se olvida la calibración anterior.
        self.d0 = self.pwm_desp = self.pwm_eq = self.u_n = None
        self.nueva_curva("Calibración + control", "calibracion")

    def _ev_cal_d0(self, datos):
        self.d0 = _real(datos[0])
        if self.estado != "BARRIDO":
            self.estado = "CAL_RAMPA"
        self.cambios.add("pwm")

    def _ev_cal_ok(self, datos):
        d0, desp, eq, u_n = _real(datos[0]), _pwm(datos[1]), _pwm(datos[2]), int(datos[3])
        self.d0, self.pwm_desp, self.pwm_eq, self.u_n = d0, desp, eq, u_n
        self.cambios.update(("pwm", "difusa"))

    def _ev_control_inicio(self, datos):
        sp, metodo = _real(datos[0]), _opcion(datos[1], METODOS)
        self._cerrar_corrida()
        self._abrir_corrida(metodo, sp)
        self.estado, self.sp, self.metodo = "CONTROL", sp, metodo

    def _ev_stop(self, datos):
        self._cerrar_corrida()
        self.estado, self.pwm = "IDLE", 0

    def _ev_sp(self, datos):
        sp = _real(datos[0])
        self.sp = sp
        c = self.activa
        if c is not None and abs(c.sp - sp) > TOL_SP:
            self._cerrar_corrida()
            self._abrir_corrida(c.metodo, sp)

    def _ev_metodo(self, datos):
        metodo = _opcion(datos[0], METODOS)
        self.metodo = metodo
        c = self.activa
        if c is not None and c.metodo != metodo:
            self._cerrar_corrida()
            self._abrir_corrida(metodo, c.sp)

    def _ev_manual(self, datos):
        pwm = _pwm(datos[0])
        self.pwm = pwm
        self.estado = "MANUAL" if pwm > 0 else "IDLE"

    def _ev_gan(self, datos):
        valores = [_real(x) for x in datos[:4]]
        if len(valores) != 4:
            raise ValueError(datos)
        self.ganancias = dict(zip(("E_N", "DE_N", "U_FRAC", "KI"), valores))
        # El firmware recalcula U_N con el nuevo U_FRAC; EV,GAN no lo informa, así que se estima
        # igual que él (un ESTADO posterior trae el valor exacto).
        if self.pwm_eq is not None:
            self.u_n = max(U_N_MIN, redondear_c(self.ganancias["U_FRAC"] * self.pwm_eq))
        self.cambios.update(("ganancias", "difusa"))

    def _ev_espera(self, datos):
        self.espera_ms = int(datos[0])
        self.cambios.add("espera")

    def _ev_barrido_inicio(self, datos):
        direccion = _opcion(datos[0], DIRECCIONES_BARRIDO)
        if len(datos) >= 3:
            self.espera_ms = int(datos[2])
            self.cambios.add("espera")
        self._cerrar_corrida()
        self.estado = "BARRIDO"
        self.nueva_curva(f"Barrido {direccion}", "barrido")

    def _ev_barrido_fin(self, datos):
        self.estado, self.pwm = "IDLE", 0

    def _ev_pines(self, datos):
        pines = tuple(int(x) for x in datos[:3])
        if len(pines) != 3:
            raise ValueError(datos)
        self.pines = pines
        self.cambios.add("pines")

    def _ev_error(self, datos):
        codigo = datos[0] if datos else "DESCONOCIDO"
        self.ultimo_error = (codigo, describir_error(codigo, datos[1:]))
        if codigo in ERRORES_QUE_DETIENEN:  # el firmware apagó el ventilador y volvió a IDLE
            self._cerrar_corrida()
            self.estado, self.pwm = "IDLE", 0
        self.cambios.add("error")
