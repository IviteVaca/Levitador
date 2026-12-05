"""
Prueba de extremo a extremo SIN hardware: levitador.ino (real) + pelota simulada + app real.

Uso:  python pruebas/simulador_firmware/probar.py        (necesita g++)
Gráficas y CSV quedan en resultados/simulacion/firmware/.
"""

import glob
import os
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime

import numpy as np

AQUI = os.path.dirname(os.path.abspath(__file__))
RAIZ = os.path.dirname(os.path.dirname(AQUI))
sys.path.insert(0, RAIZ)
import app as A  # noqa: E402
from levitador_app.sesion import Sesion  # noqa: E402

SALIDA = os.path.join(RAIZ, "resultados", "simulacion", "firmware")
EXE = os.path.join(AQUI, "arnes.exe")
fallas = []


def verificar(nombre, ok, detalle=""):
    print(f"[{'OK   ' if ok else 'FALLA'}] {nombre}" + (f"  ({detalle})" if detalle else ""))
    if not ok:
        fallas.append(nombre)


def compilar():
    control = glob.glob(os.path.join(RAIZ, "firmware", "levitador", "src", "modos", "**", "*.cpp"), recursive=True)
    subprocess.run(["g++", "-std=c++17", "-O2", "-static", "-Wall", "-I" + AQUI,
                    "-I" + os.path.join(RAIZ, "firmware", "levitador"), os.path.join(AQUI, "arnes.cpp"),
                    os.path.join(RAIZ, "firmware", "levitador", "Sensor.cpp"), *control, "-x", "none",
                    "-o", EXE], check=True)


def correr(guion, semilla=1, hover=0, factor=1):
    r = subprocess.run([EXE, str(semilla), str(hover), str(factor)], input="\n".join(guion) + "\n",
                       capture_output=True, text=True, check=True, timeout=300)
    return r.stdout.splitlines()


def serie(lineas):
    return [x for x in lineas if x and not x.startswith("#")]


def tramo_control(lineas):
    """(t desde CONTROL_INICIO, altura real) de la primera corrida; None si nunca controló."""
    t0, datos = None, []
    for x in lineas:
        if x.startswith("EV,CONTROL_INICIO"):
            t0 = -1
        elif x.startswith("#REAL") and t0 is not None:
            _, t, h = x.split(",")
            t0 = int(t) if t0 == -1 else t0
            datos.append(((int(t) - t0) / 1000, float(h)))
        elif x == "#CMD,STOP" or x.startswith("EV,ERROR"):
            if t0 is not None:
                break
    return np.array(datos) if datos else None


def prueba_comandos():
    print("\n== Comandos y errores ==")
    guion = ["ESPERA 0.5", "CMD ESTADO", "CMD GAN", "CMD GAN:12,40,0.25,3", "CMD GAN:99,1,1,1",
             "CMD GAN:10,30,0.2,2", "CMD TEST:5,0", "CMD MEDIR", "CMD ESPERA:150", "CMD PINES:4,2,15",
             *[f"CMD MET:{n}" for n in range(6)], "CMD MET:9", "CMD ACT:RELU", "CMD ACT:SIGMOIDE",
             "CMD ACT:TANH", "CMD SP:99", "CMD SP:12", "CMD HOLA", "CMD PWM:500", "ESPERA 1", "CMD PWM:0",
             "CMD BARRIDO:SUBE", "ESPERA 35", "CMD BARRIDO:BAJA", "ESPERA 2", "CMD STOP", "CMD ESTADO"]
    out = serie(correr(guion))
    s = Sesion()
    malas = [x for x in out if s.procesar(x) is None]
    verificar("la app entiende todas las líneas del firmware", not malas, f"{len(out)} líneas, malas {malas[:3]}")
    for prefijo in ("EV,LISTO", "ST,IDLE", "EV,GAN,12.00,40.00,0.25,3.00", "EV,ERROR,PARAMETRO", "T,5.00",
                    "M,", "EV,ESPERA,150", "EV,PINES,4,2,15", "EV,METODO,HIBRIDO", "EV,ACT,RELU",
                    "EV,ERROR,SP_FUERA_RANGO", "EV,SP,12.00", "EV,ERROR,COMANDO_DESCONOCIDO", "EV,MANUAL,500",
                    "EV,BARRIDO_INICIO,SUBE", "B,", "EV,BARRIDO_FIN", "EV,BARRIDO_INICIO,BAJA", "EV,STOP"):
        verificar(f"respuesta {prefijo}", any(x.startswith(prefijo) for x in out))

    out = serie(correr(["CMD START", "ESPERA 5", "CMD STOP", "ESPERA 1"]))
    k = out.index("EV,STOP")
    despues = out[k + 1:]
    verificar("STOP durante la calibración apaga",
              not any(x.startswith("C,") for x in despues)
              and all(x.split(",")[4] == "0" for x in despues if x.startswith("M,")))
    out = serie(correr(["PEGADA 1", "CMD START", "ESPERA 100"]))
    verificar("pelota trabada: EV,ERROR,NO_DESPEGA", any(x.startswith("EV,ERROR,NO_DESPEGA") for x in out))
    out = serie(correr(["SENSOR 0", "CMD START", "ESPERA 3"]))
    verificar("sin sensor al iniciar: CAL_SENSOR", any(x.startswith("EV,ERROR,CAL_SENSOR") for x in out))
    out = serie(correr(["CMD START", "ESPERA 70", "SENSOR 0", "ESPERA 3", "CMD ESTADO"]))
    verificar("sensor perdido en control: apaga", "EV,ERROR,SENSOR_SIN_ECO" in out)
    verificar("tras el error queda en IDLE con PWM 0",
              out[-1].startswith("ST,IDLE") and out[-1].split(",")[8] == "0", out[-1])


def prueba_app():
    print("\n== Seis modos seguidos, vistos por la app ==")
    guion = []
    for n in range(6):
        guion += [f"CMD MET:{n}", "CMD START", "ESPERA 110", "CMD STOP", "ESPERA 8"]
    out = serie(correr(guion, semilla=7, hover=890))
    app = A.App(carpeta_registro=SALIDA, oculta=True)
    for x in out:
        app._recibir_linea(datetime.now(), x)
    app._aplicar_cambios()
    s = app.sesion
    verificar("ninguna línea inválida", s.lineas_invalidas == 0, f"{s.lineas_validas} válidas")
    metodos = {c.metodo for c in s.corridas}
    verificar("hay corrida de los 6 modos", metodos == set(A.METODOS) if hasattr(A, "METODOS") else len(metodos) == 6,
              ", ".join(sorted(metodos)))
    for pestana, nombre in ((A.P_RESP, "respuesta"), (A.P_COMP, "comparar"), (A.P_PWM, "pwm_altura"),
                            (A.P_DIF, "difusa")):
        app.exportar_figura(pestana, os.path.join(SALIDA, nombre + ".png"))
    app.exportar_csv(A.P_COMP, os.path.join(SALIDA, "comparar.csv"))
    app.cerrar()


def evaluar(caso):
    modo, semilla, hover, factor = caso
    out = correr([f"CMD MET:{modo}", "CMD START", "ESPERA 130", "CMD STOP"], semilla, hover, factor)
    d = tramo_control(out)
    if d is None or d[-1, 0] < 30:
        return None
    e = np.abs(10 - d[(d[:, 0] >= 10) & (d[:, 0] <= 40), 1])
    return 100 * np.mean(e <= 1.5), 100 * np.mean(e <= 3), e.mean()


def prueba_robustez():
    nombres = ("CENTROIDE", "CENTRO_SUMAS", "MEDIA_MAXIMOS", "NEURONAL", "REFUERZO", "HIBRIDO")
    for titulo, hover, factor in (("Con calibración real del firmware, PWM de flotación 780-980", 0, 1),
                                  ("Fuera de lo entrenado: flotación en PWM 600", 600, 1),
                                  ("Flotación en PWM 225, misma sensibilidad", 225, 1),
                                  ("Pelota 3 veces más sensible al PWM", 0, 3),
                                  ("Pelota 6 veces más sensible al PWM", 0, 6)):
        print(f"\n== {titulo} (40 pelotas por modo, ref 10 cm, de 10 a 40 s) ==")
        print(f"{'modo':14s} {'arrancó':>8s} {'% ±1.5':>7s} {'% ±3':>6s} {'|e| cm':>7s} {'malas*':>7s}")
        for m, nombre in enumerate(nombres):
            with ThreadPoolExecutor(8) as ex:
                res = list(ex.map(evaluar, [(m, 3000 + k, hover, factor) for k in range(40)]))
            ok = np.array([r for r in res if r is not None])
            if not len(ok):
                print(f"{nombre:14s} {0:5d}/40")
                continue
            print(f"{nombre:14s} {len(ok):5d}/40 {ok[:, 0].mean():7.1f} {ok[:, 1].mean():6.1f} "
                  f"{ok[:, 2].mean():7.2f} {int(np.sum(ok[:, 0] < 50)):7d}")
    print("* malas: pelotas con menos del 50 % del tiempo dentro de ±1.5 cm")


if __name__ == "__main__":
    os.makedirs(SALIDA, exist_ok=True)
    compilar()
    prueba_comandos()
    prueba_app()
    prueba_robustez()
    print(f"\nVerificaciones fallidas: {len(fallas)} {fallas}")
    sys.exit(1 if fallas else 0)
