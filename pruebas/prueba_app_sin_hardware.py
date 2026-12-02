"""
Prueba de app.py sin hardware.

Crea la ventana oculta, le inyecta un flujo sintético de líneas con los formatos exactos de la
especificación v2 (sección 7.2) por el mismo camino que usa el hilo lector (la cola), fuerza el
redibujo de todas las pestañas, guarda cada figura en PNG en una carpeta temporal y verifica:
fórmulas difusas, interpretación de líneas, corte de corridas, métricas, comparación, curvas
PWM–altura, CSV, registro de sesión, monitor acotado, redibujo solo de la pestaña visible,
impresión (simulada) y la conexión serie con un puerto SIMULADO (nunca se abre un puerto real).

Uso:  python pruebas/prueba_app_sin_hardware.py
"""

import csv
import math
import os
import queue
import sys
import tempfile
import threading
import time
import traceback
from datetime import datetime

import numpy as np
import serial

CARPETA = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(CARPETA))  # app.py está en la raíz
import app as A  # noqa: E402  (la ruta se agrega justo antes)

resultados = []


def verificar(nombre, condicion, detalle=""):
    resultados.append((nombre, bool(condicion), detalle))
    return bool(condicion)


# =============================================================================
# Referencia independiente del controlador (NumPy, armada desde la TABLA de la especificación)
# =============================================================================

Z = np.linspace(-1.0, 1.0, 401)
PESOS = np.ones(401)
PESOS[[0, -1]] = 0.5
C_ENT = np.array([-1.0, -0.5, 0.0, 0.5, 1.0])
C_SAL = -1.0 + np.arange(7) / 3.0
MU_SAL = np.maximum(0.0, 1.0 - 3.0 * np.abs(Z[None, :] - C_SAL[:, None]))
SALIDAS = ("NG", "NM", "NP", "Z", "PP", "PM", "PG")
TABLA_ESPEC = (("NG", "NG", "NM", "NP", "Z"),
               ("NG", "NM", "NP", "Z", "PP"),
               ("NM", "NP", "Z", "PP", "PM"),
               ("NP", "Z", "PP", "PM", "PG"),
               ("Z", "PP", "PM", "PG", "PG"))
K_ESPEC = np.array([[SALIDAS.index(TABLA_ESPEC[i][j]) for j in range(5)] for i in range(5)])


def mu_ref(x):
    return np.maximum(0.0, 1.0 - np.abs(np.clip(x, -1.0, 1.0) - C_ENT) / 0.5)


def inferir_ref(mu_e, mu_de):
    w = np.minimum.outer(np.asarray(mu_e, float), np.asarray(mu_de, float))
    r = np.minimum(w[:, :, None], MU_SAL[K_ESPEC])
    agregado, suma = r.max(axis=(0, 1)), r.sum(axis=(0, 1))
    den_a, den_s = (PESOS * agregado).sum(), (PESOS * suma).sum()
    cog = (PESOS * Z * agregado).sum() / den_a if den_a > 0 else 0.0
    cos = (PESOS * Z * suma).sum() / den_s if den_s > 0 else 0.0
    m = agregado.max()
    mom = Z[agregado >= m - 1e-6].mean() if m > 0 else 0.0
    return w, agregado, suma, cog, cos, mom


# =============================================================================
# Generador del flujo sintético (formatos printf exactos de la sección 7.2)
# =============================================================================

E_N, DE_N, U_FRAC, KI = 10.0, 30.0, 0.20, 2.0
DT = 0.060
rng = np.random.default_rng(7)


def redondear_c(x):
    return math.floor(x + 0.5) if x >= 0 else -math.floor(-x + 0.5)


class Flujo:
    def __init__(self):
        self.t_ms = 1000
        self.lineas = []
        self.invalidas = 0
        self.d_por_corrida = []
        self.puntos_rampa = []

    def linea(self, texto):
        self.lineas.append(texto)

    def invalida(self, texto):
        self.lineas.append(texto)
        self.invalidas += 1

    def avanzar(self, ms=60):
        self.t_ms += ms

    def estado(self, estado, metodo, sp, d0, desp, eq, u_n, pwm):
        self.linea(f"ST,{estado},{metodo},{sp:.2f},{d0:.2f},{desp},{eq:.1f},{u_n},{pwm},"
                   f"{E_N:.2f},{DE_N:.2f},{U_FRAC:.3f},{KI:.3f},4,2,15")

    def medicion(self, d_med, h, pwm, flag="OK"):
        self.linea(f"M,{self.t_ms},{d_med:.2f},{h:.2f},{pwm},{flag}")
        self.avanzar(200)

    def calibracion(self, d0, pwm_desp):
        """CAL_REPOSO (2.5 s + 15 lecturas) y CAL_RAMPA hasta 2 ciclos seguidos con h ≥ 2 cm."""
        self.linea("EV,CAL_INICIO")
        for _ in range(42):
            self.linea(f"C,{self.t_ms},REPOSO,{d0 + rng.normal(0, 0.05):.2f},-1.00,0")
            self.avanzar()
        self.linea(f"EV,CAL_D0,{d0:.2f}")
        rampa = 0
        for pwm in range(200, pwm_desp + 1, 6):
            h = max(0.0, (pwm - (pwm_desp - 18)) * 0.19) if pwm > pwm_desp - 18 else 0.0
            self.linea(f"C,{self.t_ms},RAMPA,{d0 - h:.2f},{h:.2f},{pwm}")
            self.avanzar()
            rampa += 1
        self.puntos_rampa.append(rampa)
        pwm_eq = redondear_c(0.90 * pwm_desp)
        u_n = max(60, redondear_c(U_FRAC * pwm_eq))
        self.linea(f"EV,CAL_OK,{d0:.2f},{pwm_desp},{pwm_eq},{u_n}")
        return pwm_eq, u_n

    def control(self, n, sp, metodo, h0, tau, periodo, ciclo, estado_filtro, pwm_eq, u_n, h_max,
                fallos=(), estropear=()):
        """n líneas D de una respuesta amortiguada más un ciclo límite, con el controlador de referencia."""
        h_prev, v_f = estado_filtro
        pwm_eq_min = 0.5 * pwm_eq / 0.9
        for k in range(n):
            t = k * DT
            h = (sp - (sp - h0) * math.exp(-t / tau) * math.cos(2 * math.pi * t / periodo)
                 + ciclo * math.sin(2 * math.pi * t / 2.7) * (1 - math.exp(-t / 2.0)) + rng.normal(0, 0.10))
            flag = "OK"
            if k in fallos:
                h, flag = h_prev, "FALLO"
            h = round(min(max(h, 0.0), h_max), 2)
            v = (h - h_prev) / DT if h_prev is not None else 0.0
            v_f += 0.4 * (v - v_f)
            e, de = sp - h, -v_f
            mu_e, mu_de = mu_ref(e / E_N), mu_ref(de / DE_N)
            _, _, _, cog, cos, mom = inferir_ref(mu_e, mu_de)
            u = {"CENTROIDE": cog, "CENTRO_SUMAS": cos, "MEDIA_MAXIMOS": mom}[metodo]
            pwm = int(min(max(redondear_c(pwm_eq + u * u_n), 0), 1023))
            pwm_eq = min(max(pwm_eq + KI * min(max(e, -E_N), E_N) * DT, pwm_eq_min), 1023)
            linea = (f"D,{self.t_ms},{h:.2f},{sp:.2f},{e:.2f},{de:.2f},"
                     + ",".join(f"{x:.3f}" for x in mu_e) + "," + ",".join(f"{x:.3f}" for x in mu_de)
                     + f",{cog:.4f},{cos:.4f},{mom:.4f},{u:.4f},{redondear_c(pwm_eq)},{pwm},{flag},{metodo}")
            self.linea(linea)
            if k in estropear:
                self.estropear(linea)
            self.avanzar()
            h_prev = h
        self.d_por_corrida.append((metodo, sp, n))
        return h_prev, (h_prev, v_f), pwm_eq

    def estropear(self, linea_d):
        """Líneas corruptas típicas en medio del control: no deben romper la corrida."""
        campos = linea_d.split(",")
        self.invalida(",".join(campos[:-1]))                       # 23 campos
        self.invalida(linea_d + linea_d)                            # dos líneas pegadas (se perdió un \n)
        self.invalida(",".join(campos[:2] + ["nan"] + campos[3:]))  # altura no finita
        self.invalida(",".join(campos[:22] + ["RARO"] + campos[23:]))  # flag desconocido
        self.invalida("D,123,abc")
        self.invalida("ets Jun  8 2016 00:22:57 rst:0x1 (POWERON_RESET)")
        self.invalida("��\x00�")


def construir_flujo():
    f = Flujo()
    d0, h_max = 33.52, 33.52 - 3.5
    f.linea("EV,LISTO,v2")
    f.estado("IDLE", "CENTROIDE", 10.0, -1.0, -1, 0.0, 0, 0)
    for _ in range(4):
        f.medicion(33.51, -1.0, 0)
    f.invalida("ST,IDLE")
    f.invalida("EV")
    f.invalida("C,100,VOLANDO,10.00,5.00,300")
    f.invalida("M,100,10.00,5.00,2000,OK")
    f.invalida("EV,CAL_OK,abc")
    f.linea("EV,ALGO_NUEVO,1")  # válida (código desconocido): se muestra y se ignora

    # ---- Corrida 1 (Centroide), cambio a Media de máximos (corrida 2), cambio de sp (corrida 3), STOP
    pwm_eq, u_n = f.calibracion(d0, 566)
    f.linea("EV,CONTROL_INICIO,10.00,CENTROIDE")
    h, filtro, pwm_eq = f.control(584, 10.0, "CENTROIDE", 3.4, 4.5, 5.0, 0.35, (None, 0.0), pwm_eq, u_n,
                                  h_max, fallos=(150, 151), estropear=(300,))
    f.lineas.insert(len(f.lineas) - 100, "EV,ERROR,SP_FUERA_RANGO,3.00,24.02")  # no corta la corrida
    f.linea("EV,METODO,MEDIA_MAXIMOS")
    h, filtro, pwm_eq = f.control(551, 10.0, "MEDIA_MAXIMOS", h, 3.0, 3.0, 1.7, filtro, pwm_eq, u_n, h_max)
    f.linea("EV,SP,15.00")
    h, filtro, pwm_eq = f.control(134, 15.0, "MEDIA_MAXIMOS", h, 2.5, 4.0, 1.0, filtro, pwm_eq, u_n, h_max)
    f.linea("EV,STOP")
    for _ in range(3):
        f.medicion(d0 - 0.3, 0.3, 0)

    # ---- Barrido SUBE
    f.linea("EV,ESPERA,300")
    f.linea("EV,BARRIDO_INICIO,SUBE,8,300")
    for _ in range(42):
        f.linea(f"C,{f.t_ms},REPOSO,{d0 + rng.normal(0, 0.05):.2f},-1.00,0")
        f.avanzar()
    f.linea(f"EV,CAL_D0,{d0:.2f}")
    for pwm in list(range(0, 1023, 8)) + [1023]:
        h_b = 0.0 if pwm < 520 else min(h_max, (pwm - 520) * 0.105 + rng.normal(0, 0.15))
        h_b = max(0.0, h_b)
        f.linea(f"B,{f.t_ms},{pwm},{d0 - h_b:.2f},{h_b:.2f}")
        f.avanzar(300)
    f.linea("EV,BARRIDO_FIN")

    # ---- PWM manual con mediciones M, prueba TEST y ganancias
    for pwm, h_m in ((620, 11.0), (700, 19.5)):
        f.linea(f"EV,MANUAL,{pwm}")
        for _ in range(15):
            ruido = h_m + rng.normal(0, 0.3)
            f.medicion(d0 - ruido, ruido, pwm)
    f.linea("EV,MANUAL,0")
    e_t, de_t = 6.5, -12.0
    _, _, _, cog, cos, mom = inferir_ref(mu_ref(e_t / E_N), mu_ref(de_t / DE_N))
    f.linea(f"T,{e_t:.3f},{de_t:.3f},{cog:.4f},{cos:.4f},{mom:.4f}")
    indice_t = len(f.lineas)
    f.linea(f"EV,GAN,{E_N:.2f},{DE_N:.2f},{U_FRAC:.3f},{KI:.3f}")
    f.linea("EV,METODO,CENTRO_SUMAS")  # en IDLE: no abre corrida

    # ---- Corrida 4 (Centro de sumas) que termina con pérdida del sensor
    pwm_eq, u_n = f.calibracion(33.50, 560)
    f.linea("EV,CONTROL_INICIO,10.00,CENTRO_SUMAS")
    h, filtro, pwm_eq = f.control(268, 10.0, "CENTRO_SUMAS", 3.0, 4.0, 4.2, 0.5, (None, 0.0), pwm_eq, u_n, 30.0)
    f.linea("EV,SP,10.00")  # mismo sp: no corta la corrida
    f.control(267, 10.0, "CENTRO_SUMAS", h, 3.0, 4.2, 0.5, filtro, pwm_eq, u_n, 30.0)
    del f.d_por_corrida[-2:]
    f.d_por_corrida.append(("CENTRO_SUMAS", 10.0, 535))
    f.linea("EV,ERROR,SENSOR_SIN_ECO")
    return f, indice_t, (e_t, de_t, cog, cos, mom)


# =============================================================================
# Puerto serie simulado (para probar conexión, ESTADO automático y pérdida del puerto)
# =============================================================================

class SerieFalsa:
    ultima = None

    def __init__(self):
        self.port = self.baudrate = self.timeout = self.write_timeout = None
        self.dtr = self.rts = True
        self.is_open = False
        self.escritos = []
        self._entrada = queue.Queue()
        self._desenchufado = threading.Event()
        SerieFalsa.ultima = self

    def open(self):
        if self.port != "SIM1":
            raise serial.SerialException(f"no se pudo abrir {self.port} (simulado)")
        self.is_open = True

    @property
    def in_waiting(self):
        if self._desenchufado.is_set():
            raise serial.SerialException("ClearCommError: el dispositivo no reconoce el comando (simulado)")
        return self._entrada.qsize()

    def read(self, _n=1):
        if self._desenchufado.is_set():
            raise serial.SerialException("ReadFile falló: dispositivo desconectado (simulado)")
        try:
            return self._entrada.get(timeout=self.timeout)
        except queue.Empty:
            return b""

    def write(self, datos):
        if self._desenchufado.is_set():
            raise serial.SerialException("WriteFile falló (simulado)")
        self.escritos.append(datos.decode("ascii"))
        return len(datos)

    def close(self):
        self.is_open = False

    def alimentar(self, texto):
        self._entrada.put(texto.encode("ascii"))

    def desenchufar(self):
        self._desenchufado.set()


def texto_banner(app):
    return app.banner.cget("text") if app.banner.winfo_manager() else ""


def bombear(app, segundos):
    """Procesa eventos de Tk (timers after) durante unos segundos con la ventana oculta."""
    fin = time.monotonic() + segundos
    while time.monotonic() < fin:
        app.update()
        time.sleep(0.01)


# =============================================================================
# Pruebas
# =============================================================================

def prueba_formulas():
    # Conjuntos de entrada
    verificar("μ entrada en x=0.25 (Z=0.5, PP=0.5)", np.allclose(A.pertenencias_entrada(0.25), (0, 0, 0.5, 0.5, 0)))
    verificar("hombros: x=1.3 → PG=1 y x=−2 → NG=1",
              A.pertenencias_entrada(1.3)[4] == 1.0 and A.pertenencias_entrada(-2.0)[0] == 1.0)
    # Tabla de reglas = la de la especificación
    tabla_app = [[A.ETIQUETAS_SALIDA[A.consecuente(i, j)] for j in range(5)] for i in range(5)]
    verificar("tabla de 25 reglas igual a la de la especificación", tabla_app == [list(f) for f in TABLA_ESPEC])
    # Comparación con la referencia en 3000 entradas al azar (incluye saturación)
    peor = peor_agregado = 0.0
    for x1, x2 in rng.uniform(-1.3, 1.3, size=(3000, 2)):
        mu_e, mu_de = A.pertenencias_entrada(x1), A.pertenencias_entrada(x2)
        r = A.inferir(mu_e, mu_de)
        w, ag, su, cog, cos, mom = inferir_ref(mu_e, mu_de)
        peor = max(peor, abs(r.u_cog - cog), abs(r.u_cos - cos), abs(r.u_mom - mom))
        peor_agregado = max(peor_agregado, np.abs(np.array(r.agregado_max) - ag).max(),
                            np.abs(np.array(r.agregado_suma) - su).max(), np.abs(np.array(r.fuerzas) - w).max())
    verificar("COG/COS/MOM idénticos a la referencia (3000 casos)", peor < 1e-9, f"máx |Δu| = {peor:.2e}")
    verificar("agregados A(z), S(z) y fuerzas idénticos", peor_agregado < 1e-12, f"máx |Δ| = {peor_agregado:.2e}")
    # Valores conocidos
    r0 = A.inferir(A.pertenencias_entrada(0), A.pertenencias_entrada(0))
    verificar("e=0, de=0 → u = 0 en los tres métodos", max(abs(r0.u_cog), abs(r0.u_cos), abs(r0.u_mom)) < 1e-12)
    r1 = A.inferir(A.pertenencias_entrada(1), A.pertenencias_entrada(0))
    # 2/3 no es un punto de la malla (paso 0.005): COG/COS lo aproximan y MOM cae en el punto
    # de la malla más cercano al vértice del triángulo PM, 0.665 (el firmware hace lo mismo).
    verificar("e=PG, de=Z → PM: COG≈COS≈2/3 y MOM = 0.665 (malla de 401 puntos)",
              abs(r1.u_cog - 2 / 3) < 1e-4 and abs(r1.u_cos - 2 / 3) < 1e-4 and abs(r1.u_mom - 0.665) < 1e-12,
              f"COG={r1.u_cog:.6f} MOM={r1.u_mom}")
    r2 = A.inferir(A.pertenencias_entrada(1), A.pertenencias_entrada(1))
    verificar("e=PG, de=PG → medio triángulo PG: COG≈COS≈8/9, MOM=1",
              abs(r2.u_cog - 8 / 9) < 2e-4 and abs(r2.u_cos - 8 / 9) < 2e-4 and r2.u_mom == 1.0,
              f"COG={r2.u_cog:.5f} MOM={r2.u_mom}")
    # Caso mixto: los tres métodos difieren y COS pesa más lo que piden varias reglas
    r3 = A.inferir(A.pertenencias_entrada(0.65), A.pertenencias_entrada(-0.4))
    verificar("caso mixto: COG, COS y MOM distintos", len({round(r3.u_cog, 4), round(r3.u_cos, 4), round(r3.u_mom, 4)}) == 3,
              f"COG={r3.u_cog:.4f} COS={r3.u_cos:.4f} MOM={r3.u_mom:.4f}")
    verificar("MOM con regla dominante Z (w=0.7) → 0", abs(r3.u_mom) < 1e-12)


def prueba_parser():
    malas = ["", "D,123,abc", "ST,IDLE", "EV", "EV,", "EV,cal_ok", "C,1,VOLANDO,1.00,1.00,1", "B,1,2000,1.00,1.00",
             "T,1,2,3,4", "M,1,1.00,1.00,10,RARO", "X,1,2", "�\x00", "D," + ",".join(["1"] * 23)]
    verificar("líneas mal formadas → None", all(A.parsear_linea(t) is None for t in malas))
    d = A.parsear_linea("D,5000,9.80,10.00,0.20,-1.50,0.000,0.000,0.960,0.040,0.000,0.000,0.050,0.950,"
                        "0.000,0.000,0.0123,0.0100,0.0000,0.0123,509,510,OK,CENTROIDE")
    verificar("línea D de 24 campos interpretada", isinstance(d, A.LineaD) and d.pwm == 510 and d.mu_e[2] == 0.96)
    st = A.parsear_linea("ST,CONTROL,MEDIA_MAXIMOS,12.00,33.52,566,509.4,102,515,10.00,30.00,0.200,2.000,4,2,15")
    verificar("línea ST interpretada", isinstance(st, A.LineaST) and st.pwm_eq == 509.4 and st.fan == 15)


def prueba_metricas():
    t = np.arange(0, 40, DT)
    e = 8 * np.exp(-t / 4) * np.cos(2 * np.pi * t / 5)
    m = A.calcular_metricas(t, e)
    # Cruces esperados (histéresis 0.75 cm): ceros de cos en 1.25, 3.75, 6.25 s; el de 8.75 no
    # cuenta porque después |e| no supera 0.75 cm (8·e^(−10/4) = 0.66).
    verificar("cruces b: 3 en ≈1.25, 3.75, 6.25 s", len(m.cruces) == 3 and
              np.allclose(m.cruces, (1.25, 3.75, 6.25), atol=0.01), f"{np.round(m.cruces, 3)}")
    fina = np.linspace(0, 40, 400001)
    ef = 8 * np.exp(-fina / 4) * np.cos(2 * np.pi * fina / 5)
    esperados = []
    for a, b in zip((1.25, 3.75, 6.25), (3.75, 6.25, 40)):
        tramo = (fina >= a) & (fina < b)
        esperados.append(ef[tramo][np.argmax(np.abs(ef[tramo]))])
    verificar("picos c: valores del máximo |e| entre cruces", len(m.picos) == 3 and
              np.allclose([p[1] for p in m.picos], esperados, atol=0.05),
              f"app {[round(p[1], 2) for p in m.picos]} vs {np.round(esperados, 2)}")
    ultimo_fuera = max(k for k in range(len(e)) if abs(e[k]) > 1.5)
    verificar("t_s = primera muestra desde la que |e| ≤ 1.5 hasta el final", m.t_s == t[ultimo_fuera + 1],
              f"t_s = {m.t_s}")
    iae = sum((abs(e[k]) + abs(e[k + 1])) / 2 * (t[k + 1] - t[k]) for k in range(len(t) - 1))
    verificar("IAE (trapecios)", abs(m.iae - iae) < 1e-9, f"{m.iae:.3f}")
    verificar("sobreimpulso = máx(−e) cuando e0 > 0", abs(m.sobreimpulso - (-e.min())) < 1e-12)
    verificar("% dentro de ±1.5 y ±3 desde 30 s = 100 %", m.pct_tol == 100.0 and m.pct_tol_amplia == 100.0)
    corta = A.calcular_metricas(t[:300], e[:300])
    verificar("corrida < 30 s → % sin calcular", corta.pct_tol is None)
    nunca = A.calcular_metricas(t[:100], 5 * np.ones(100))
    verificar("sin entrar a la banda → t_s no establecido", nunca.t_s is None)


def prueba_corte_sin_eventos():
    """Corte de corridas usando solo las líneas D (si se pierde un EV) y ventana de comparación corta."""
    s = A.Sesion()
    s.procesar("EV,CONTROL_INICIO,10.00,CENTROIDE")
    base = "D,{t},9.00,{sp},1.00,0.00,0.000,0.000,0.800,0.200,0.000,0.000,0.000,1.000,0.000,0.000," \
           "0.0667,0.0667,0.0000,0.0667,500,507,OK,{m}"
    for k in range(10):
        s.procesar(base.format(t=1000 + 60 * k, sp="10.00", m="CENTROIDE"))
    for k in range(10):
        s.procesar(base.format(t=1600 + 60 * k, sp="10.00", m="CENTRO_SUMAS"))
    for k in range(10):
        s.procesar(base.format(t=100 + 60 * k, sp="10.00", m="CENTRO_SUMAS"))  # el reloj retrocede: reinicio
    for k in range(10):
        s.procesar(base.format(t=700 + 60 * k, sp="12.00", m="CENTRO_SUMAS"))
    verificar("corte por método, reinicio de reloj y sp (solo líneas D)",
              [(c.metodo, c.sp, len(c)) for c in s.corridas] ==
              [("CENTROIDE", 10.0, 10), ("CENTRO_SUMAS", 10.0, 10), ("CENTRO_SUMAS", 10.0, 10), ("CENTRO_SUMAS", 12.0, 10)])
    verificar("cada corrida empieza en t = 0", all(c.columna("t")[0] == 0.0 for c in s.corridas))
    s.procesar("ST,IDLE,CENTRO_SUMAS,12.00,33.52,566,509.4,102,0,10.00,30.00,0.200,2.000,4,2,15")
    verificar("ST con estado ≠ CONTROL cierra la corrida", s.activa is None)

    s2 = A.Sesion()
    for metodo, n in (("CENTROIDE", 420), ("MEDIA_MAXIMOS", 400)):
        s2.procesar(f"EV,CONTROL_INICIO,10.00,{metodo}")
        for k in range(n):
            s2.procesar(base.format(t=10000 + 60 * k, sp="10.00", m=metodo))
        s2.procesar("EV,STOP")
    inicio, fin, filas = A.tabla_comparacion(s2.corridas_comparables())
    verificar("comparación con corridas ≤ 30 s → ventana [0, duración mínima]",
              inicio == 0.0 and abs(fin - 399 * DT) < 1e-9 and set(filas) == {"CENTROIDE", "MEDIA_MAXIMOS"},
              f"[{inicio}, {fin:.2f}]")


def prueba_app(carpeta):
    errores_tk = []
    dialogos = []
    A.messagebox.showerror = lambda *a, **k: dialogos.append(a)
    app = A.App(carpeta_registro=carpeta, oculta=True)
    app.report_callback_exception = lambda tipo, valor, tb: errores_tk.append(
        "".join(traceback.format_exception(tipo, valor, tb)))
    try:
        _prueba_flujo(app, carpeta)
        _prueba_redibujo_visible(app)
        _prueba_imprimir(app, carpeta)
        _prueba_conexion_simulada(app)
    finally:
        verificar("sin excepciones en callbacks de Tk", not errores_tk, "\n".join(errores_tk)[:2000])
        verificar("sin diálogos de error", not dialogos, str(dialogos)[:500])
        app.cerrar()


def _alimentar(app, lineas):
    for k, linea in enumerate(lineas, start=1):
        app.cola.put((app.ident_conexion, "linea", datetime.now(), linea))
        if k % 150 == 0:
            app.vaciar_cola()
        if k % 600 == 0:
            app.redibujar(A.P_RESP)  # como en vivo: redibujos intercalados con la llegada de datos
    app.vaciar_cola()


def _exportar_png(app, pestana, ruta):
    app.figuras[pestana].set_size_inches(*A.TAM_FIGURA)  # oculta, la ventana no da tamaño al lienzo
    app.exportar_figura(pestana, ruta, dpi=110)
    return os.path.getsize(ruta)


def _prueba_flujo(app, carpeta):
    flujo, indice_t, prueba_t = construir_flujo()
    enviados = []
    app.enviar = lambda comando: enviados.append(comando) or False  # la app no debe enviar nada sola

    _alimentar(app, flujo.lineas[:indice_t])
    s = app.sesion
    fuente = s.ultima_difusa[0]
    verificar("la última línea difusa es la prueba T", isinstance(fuente, A.LineaT))
    mu_e, mu_de = A.pertenencias_fisicas(fuente.e, fuente.de, E_N, DE_N)
    r = A.inferir(mu_e, mu_de)
    verificar("TEST: recálculo de la app = valores del ESP32 (4 decimales)",
              max(abs(r.u_cog - prueba_t[2]), abs(r.u_cos - prueba_t[3]), abs(r.u_mom - prueba_t[4])) < 6e-5)
    app.tabs.set(A.P_DIF)
    tam = _exportar_png(app, A.P_DIF, os.path.join(carpeta, "4b_logica_difusa_TEST.png"))
    verificar("PNG lógica difusa (TEST)", tam > 20000, f"{tam} bytes")

    _alimentar(app, flujo.lineas[indice_t:])
    verificar("la app no envió nada por su cuenta durante el flujo", not enviados, str(enviados))
    del app.enviar
    verificar("líneas inválidas contadas", s.lineas_invalidas == flujo.invalidas,
              f"{s.lineas_invalidas} de {flujo.invalidas} esperadas")
    verificar("todas las demás líneas aceptadas", s.lineas_validas == len(flujo.lineas) - flujo.invalidas)

    # ---- corridas
    obtenidas = [(c.metodo, c.sp, len(c)) for c in s.corridas]
    verificar("4 corridas: Centroide/10, MOM/10, MOM/15, COS/10 con todas sus líneas D",
              obtenidas == flujo.d_por_corrida, f"{obtenidas}")
    verificar("corridas numeradas 1..4", [c.numero for c in s.corridas] == [1, 2, 3, 4])
    verificar("cada corrida empieza en t = 0 y dura (n−1)·60 ms",
              all(c.columna("t")[0] == 0.0 and abs(c.duracion - (len(c) - 1) * DT) < 1e-9 for c in s.corridas))
    time.sleep(0.25)  # el panel se refresca como mucho cada 200 ms
    app.vaciar_cola()
    verificar("no queda corrida activa tras EV,ERROR,SENSOR_SIN_ECO", s.activa is None)
    verificar("estado IDLE tras el error", s.estado == "IDLE")
    verificar("banner rojo con el error del sensor", "sensor" in texto_banner(app).lower(), texto_banner(app))
    verificar("calibración de la 2.ª corrida en el panel",
              (s.d0, s.pwm_desp, s.u_n) == (33.5, 560, 101) and app.valores["u_n"].cget("text") == "101")

    # ---- métricas de la corrida 1 contra cálculos independientes
    c1 = s.corridas[0]
    t, e = c1.columna("t"), c1.columna("e")
    m = A.calcular_metricas(t, e)
    est = t >= 30
    verificar("corrida 1: e0, IAE y % desde 30 s",
              m.e0 == e[0] and abs(m.iae - np.sum((np.abs(e[1:]) + np.abs(e[:-1])) / 2 * np.diff(t))) < 1e-9
              and abs(m.pct_tol - 100 * np.mean(np.abs(e[est]) <= 1.5)) < 1e-9,
              f"e0={m.e0:+.2f} IAE={m.iae:.1f} %±1.5={m.pct_tol:.0f} t_s={m.t_s}")
    verificar("corrida 1: hay cruces y un pico por cruce", len(m.cruces) >= 2 and len(m.picos) == len(m.cruces),
              f"{len(m.cruces)} cruces")
    verificar("corrida 1: picos alternan de signo", all(a[1] * b[1] < 0 for a, b in zip(m.picos, m.picos[1:])))

    # ---- comparación
    resultado = A.tabla_comparacion(s.corridas_comparables())
    inicio, fin, filas = resultado
    verificar("comparar: un método por corrida ≥ 20 s (1, 2 y 4)",
              {k: v["corrida"].numero for k, v in filas.items()} == {"CENTROIDE": 1, "MEDIA_MAXIMOS": 2, "CENTRO_SUMAS": 4})
    verificar("comparar: ventana común [30 s, duración mínima]", inicio == 30.0 and abs(fin - 534 * DT) < 1e-9,
              f"[{inicio}, {fin:.2f}]")
    verificar("comparar: MOM (ciclo límite) queda peor que COG en % ±1.5",
              filas["MEDIA_MAXIMOS"]["pct_tol"] < filas["CENTROIDE"]["pct_tol"],
              f"MOM {filas['MEDIA_MAXIMOS']['pct_tol']:.0f} % vs COG {filas['CENTROIDE']['pct_tol']:.0f} %")

    # ---- curvas PWM–altura
    curvas = [(c.nombre, len(c), set(c.origen)) for c in s.curvas]
    n_control_1 = sum(n for _, _, n in flujo.d_por_corrida[:3])
    esperado = [("Calibración + control #1", flujo.puntos_rampa[0] + n_control_1, {"C", "D"}),
                ("Barrido SUBE #2", 129, {"B"}), ("Manual #3", 30, {"M"}),
                ("Calibración + control #4", flujo.puntos_rampa[1] + 535, {"C", "D"})]
    verificar("curvas PWM–altura: rampa+control, barrido, manual, rampa+control", curvas == esperado, f"{curvas}")

    # ---- dibujar y guardar cada pestaña
    for pestana in A.PESTANAS:
        app.tabs.set(pestana)
        app.redibujar(pestana)
    app.update()
    tramos = app.lc_resp.get_segments()
    c4 = s.corridas[-1]
    t4, e4, de4 = c4.columna("t"), c4.columna("e"), c4.columna("de")
    unidos = np.concatenate([x[:-1] for x in tramos] + [tramos[-1][-1:]])
    verificar("Respuesta: los tramos recorren todas las muestras de la corrida mostrada",
              unidos.shape == (len(c4), 2) and np.allclose(unidos, np.column_stack((t4, e4))),
              f"{len(tramos)} tramos para {len(c4) - 1} segmentos")
    colores_tramo = app.lc_resp.get_colors()
    verificar("Respuesta: tramos vecinos de distinto cuadrante (agrupados al máximo)",
              all(not np.allclose(a, b) for a, b in zip(colores_tramo, colores_tramo[1:])))
    colores = np.repeat(colores_tramo, [len(x) - 1 for x in tramos], axis=0)
    esperados = []
    for ek, dk in zip(e4[:-1], de4[:-1]):
        if ek > 0 and dk <= 0:
            esperados.append("#e74c3c")   # abajo, subiendo hacia ref
        elif ek <= 0 and dk <= 0:
            esperados.append("#f1c40f")   # arriba, sigue subiendo
        elif ek <= 0 and dk > 0:
            esperados.append("#2ecc71")   # arriba, bajando hacia ref
        else:
            esperados.append("#9b59b6")   # abajo, sigue bajando
    verificar("Respuesta: color de cada segmento según su cuadrante",
              np.allclose(colores, [A.to_rgba(c) for c in esperados]))
    titulo = app.ax_resp.get_title()
    verificar("Respuesta: título con método y número de corrida",
              titulo == "Fuzzy PD — Centro de sumas — Error vs Tiempo — Corrida #4 (ref = 10 cm)", titulo)
    m4 = A.calcular_metricas(t4, e4)
    verificar("Respuesta: marcas b y c dibujadas", len(app.mk_cruces.get_xdata()) == len(m4.cruces)
              and len(app.mk_picos.get_xdata()) == len(m4.picos))
    verificar("Respuesta: texto de métricas", "IAE" in app.txt_metricas.get_text() and "t_s" in app.txt_metricas.get_text())

    tam = _exportar_png(app, A.P_RESP, os.path.join(carpeta, "1b_respuesta_corrida4.png"))
    verificar("PNG respuesta corrida 4", tam > 30000, f"{tam} bytes")
    filas_csv = app.exportar_csv(A.P_RESP, os.path.join(carpeta, "corrida4.csv"))
    with open(os.path.join(carpeta, "corrida4.csv"), encoding="utf-8") as archivo:
        encabezado = next(csv.reader(archivo))
    verificar("CSV de la corrida: columnas de la especificación y todas las filas",
              encabezado == ["tiempo_s", "altura_cm", "setpoint_cm", "error_cm", "de_cm_s", "u_centroide",
                             "u_centro_sumas", "u_media_maximos", "u_aplicada", "pwm_eq", "pwm", "flag", "metodo"]
              and filas_csv == len(c4), f"{filas_csv} filas")

    app._ver_corrida(-3)
    verificar("navegación ◀: se ve la corrida 1", app._corrida_mostrada() is s.corridas[0])
    tam = _exportar_png(app, A.P_RESP, os.path.join(carpeta, "1a_respuesta_corrida1.png"))
    verificar("PNG respuesta corrida 1", tam > 30000, f"{tam} bytes")
    app._ver_corrida(1)
    tam = _exportar_png(app, A.P_RESP, os.path.join(carpeta, "1c_respuesta_corrida2_mom.png"))
    app._ver_corrida(5)
    verificar("navegación ▶ hasta el final vuelve a 'en vivo'", app.corrida_vista is None)

    tam = _exportar_png(app, A.P_COMP, os.path.join(carpeta, "2_comparar_metodos.png"))
    verificar("PNG comparar métodos", tam > 30000, f"{tam} bytes")
    filas_csv = app.exportar_csv(A.P_COMP, os.path.join(carpeta, "comparar.csv"))
    verificar("CSV comparar: 3 métodos", filas_csv == 3)
    verificar("tabla de comparación llena", all(app.tabla_comp[n, 2].get_text().get_text() != "—" for n in (1, 2, 3)))

    tam = _exportar_png(app, A.P_PWM, os.path.join(carpeta, "3_pwm_vs_altura.png"))
    verificar("PNG PWM vs altura", tam > 30000, f"{tam} bytes")
    filas_csv = app.exportar_csv(A.P_PWM, os.path.join(carpeta, "pwm_altura.csv"))
    verificar("CSV PWM–altura con todos los puntos", filas_csv == sum(len(c) for c in s.curvas))
    verificar("PWM vs altura: una línea por curva", len(app.lineas_pwm) == len(s.curvas))

    ultima_d = s.ultima_difusa[0]
    verificar("lógica difusa: fuente = última línea D", isinstance(ultima_d, A.LineaD))
    r = A.inferir(ultima_d.mu_e, ultima_d.mu_de)
    verificar("lógica difusa: recálculo desde μ (3 decimales) ≈ u del ESP32",
              abs(r.u_cog - ultima_d.u_cog) < 0.01 and abs(r.u_cos - ultima_d.u_cos) < 0.01)
    verificar("lógica difusa: la línea del método aplicado es gruesa",
              app.vl_metodo["CENTRO_SUMAS"].get_linewidth() > app.vl_metodo["CENTROIDE"].get_linewidth())
    verificar("lógica difusa: texto PWM = pwm_eq + u·U_N", "PWM = pwm_eq + u·U_N" in app.txt_pwm_dif.get_text())
    tam = _exportar_png(app, A.P_DIF, os.path.join(carpeta, "4a_logica_difusa_control.png"))
    verificar("PNG lógica difusa (control)", tam > 30000, f"{tam} bytes")

    # ---- monitor y registro de sesión
    app.tabs.set(A.P_MON)
    app.redibujar(A.P_MON)
    texto = app.txt_monitor.get("1.0", "end").strip().splitlines()
    verificar("monitor acotado a 500 líneas", len(app.monitor_todas) == 500 and len(texto) == 500, f"{len(texto)}")
    verificar("monitor marca las líneas inválidas", any("no válida" in x for x in app.monitor_eventos))
    app.registro.vaciar()
    with open(app.registro.ruta, encoding="utf-8", newline="") as archivo:
        filas = list(csv.reader(archivo))
    verificar("registro de sesión: encabezado hora,linea y una fila por línea recibida",
              filas[0] == ["hora", "linea"] and len(filas) - 1 == len(flujo.lineas),
              f"{os.path.basename(app.registro.ruta)}: {len(filas) - 1} filas")
    verificar("registro de sesión con nombre sesion_YYYYMMDD_HHMMSS.csv",
              len(os.path.basename(app.registro.ruta)) == len("sesion_20260101_000000.csv"))
    verificar("ganancias del panel llenas desde EV,GAN/ST",
              [app.ent_gan[k].get() for k in ("E_N", "DE_N", "U_FRAC", "KI")] == ["10", "30", "0.2", "2"])


def _prueba_redibujo_visible(app):
    llamadas = {p: 0 for p in app.canvases}
    originales = {}
    for p, canvas in app.canvases.items():
        originales[p] = canvas.draw
        canvas.draw = (lambda p=p: llamadas.__setitem__(p, llamadas[p] + 1))
    app._marcar(*A.PESTANAS)
    app.tabs.set(A.P_MON)
    app.redibujar_visible()
    verificar("con Monitor visible no se redibuja ninguna figura", not any(llamadas.values()), str(llamadas))
    app.tabs.set(A.P_PWM)
    app.redibujar_visible()
    app.redibujar_visible()  # sin datos nuevos no se vuelve a dibujar
    verificar("solo se redibuja la pestaña visible y solo si cambió",
              llamadas == {A.P_RESP: 0, A.P_COMP: 0, A.P_PWM: 1, A.P_DIF: 0}, str(llamadas))
    for p, canvas in app.canvases.items():
        canvas.draw = originales[p]


def _prueba_imprimir(app, carpeta):
    original = getattr(os, "startfile", None)
    abiertos = []

    def startfile_falso(ruta, operacion="open"):
        if operacion == "print":
            raise OSError("no hay aplicación asociada para imprimir (simulado)")
        abiertos.append(ruta)

    os.startfile = startfile_falso
    try:
        ruta = app.imprimir(A.P_COMP)
    finally:
        if original is None:
            del os.startfile
        else:
            os.startfile = original
    verificar("imprimir: sin verbo 'print' abre la imagen (respaldo)", abiertos == [ruta] and os.path.isfile(ruta))
    if ruta and os.path.isfile(ruta):
        os.remove(ruta)


def _prueba_conexion_simulada(app):
    original = A.serial.Serial
    A.serial.Serial = SerieFalsa
    try:
        app.combo_puerto.set("SIM1 — puerto simulado")
        app.conectar()
        falsa = SerieFalsa.ultima
        verificar("conexión: indicador verde", app.lbl_conexion.cget("text").startswith("● Conectado"))
        verificar("conexión: se abre sin DTR/RTS (no reinicia el ESP32)", falsa.dtr is False and falsa.rts is False)
        falsa.alimentar("EV,LIS")  # una línea partida en dos lecturas
        falsa.alimentar("TO,v2\nST,CONTROL,CENTROIDE,12.00,33.52,566,509.4,102,515,10.00,30.00,0.200,2.000,4,2,15\n")
        bombear(app, 2.0)
        verificar("conexión: nada enviado antes de 2.5 s", falsa.escritos == [], str(falsa.escritos))
        verificar("conexión: líneas del hilo lector procesadas (incluida la partida)",
                  app.sesion.sp == 12.0 and app.sesion.estado == "CONTROL")
        bombear(app, 1.0)
        verificar("conexión: solo ESTADO enviado por la app, 2.5 s después de conectar",
                  falsa.escritos == ["ESTADO\n"], str(falsa.escritos))
        falsa.desenchufar()
        bombear(app, 0.6)
        verificar("pérdida del puerto: se desconecta limpio", app.conexion is None and
                  app.lbl_conexion.cget("text") == "● Conexión perdida")
        verificar("pérdida del puerto: aviso en el banner", "Se perdió la conexión" in texto_banner(app), texto_banner(app))
        app._iniciar()  # sin conexión: no debe fallar
        app.combo_puerto.set("COM_FALSO")
        app.conectar()
        verificar("puerto que no abre: aviso y sin conexión", app.conexion is None and
                  "No se pudo abrir" in app.lbl_info.cget("text"))
        app.combo_puerto.set("SIM1")
        app.conectar()
        falsa = SerieFalsa.ultima
        app._iniciar()
        verificar("INICIAR envía START y limpia el banner", falsa.escritos == ["START\n"] and texto_banner(app) == "")
        app.desconectar()
        bombear(app, 2.8)
        verificar("tras desconectar no se envía el ESTADO pendiente", falsa.escritos == ["START\n"], str(falsa.escritos))
    finally:
        A.serial.Serial = original


def main():
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")  # la consola de Windows usa cp1252
    carpeta = tempfile.mkdtemp(prefix="prueba_app_v2_")
    inicio = time.monotonic()
    for prueba in (prueba_formulas, prueba_parser, prueba_metricas, prueba_corte_sin_eventos):
        try:
            prueba()
        except Exception:
            verificar(f"{prueba.__name__} sin excepciones", False, traceback.format_exc())
    try:
        prueba_app(carpeta)
    except Exception:
        verificar("prueba_app sin excepciones", False, traceback.format_exc())

    fallos = [r for r in resultados if not r[1]]
    print()
    for nombre, ok, detalle in resultados:
        print(f"[{'OK  ' if ok else 'FALLA'}] {nombre}" + (f"  ({detalle})" if detalle and (not ok or len(detalle) < 90) else ""))
    print(f"\nPNG y CSV en: {carpeta}")
    print(f"{len(resultados) - len(fallos)}/{len(resultados)} verificaciones correctas en {time.monotonic() - inicio:.1f} s")
    print("RESULTADO: " + ("PASS" if not fallos else f"FAIL ({len(fallos)} fallas)"))
    return 0 if not fallos else 1


if __name__ == "__main__":
    sys.exit(main())
