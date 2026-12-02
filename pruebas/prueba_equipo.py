"""
Prueba en el EQUIPO REAL: calibra, controla unos segundos y apaga. El ventilador se enciende.

    python pruebas/prueba_equipo.py COM14 [modo 0-5] [segundos de control] [TANH|SIGMOIDE|RELU]

Registra todo en datos/sesiones/ (mismo formato que la app). Siempre envía STOP al terminar.
"""

import csv
import os
import sys
import time
from datetime import datetime

import serial

RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def main():
    puerto = sys.argv[1]
    modo = int(sys.argv[2]) if len(sys.argv) > 2 else 0
    duracion = float(sys.argv[3]) if len(sys.argv) > 3 else 30
    activacion = sys.argv[4] if len(sys.argv) > 4 else "TANH"
    s = serial.Serial()
    s.port, s.baudrate, s.timeout = puerto, 115200, 0.1
    s.dtr = s.rts = False
    s.open()
    ruta = os.path.join(RAIZ, "datos", "sesiones", datetime.now().strftime("sesion_%Y%m%d_%H%M%S.csv"))
    pendiente = bytearray()
    with open(ruta, "w", newline="", encoding="utf-8") as archivo:
        registro = csv.writer(archivo)
        registro.writerow(("hora", "linea"))

        def anotar(texto):
            registro.writerow((datetime.now().strftime("%H:%M:%S.%f")[:-3], texto))

        def enviar(cmd):
            s.write((cmd + "\n").encode())
            anotar("> " + cmd)

        def leer():
            pendiente.extend(s.read(s.in_waiting or 1))
            *completas, resto = pendiente.split(b"\n")
            pendiente[:] = resto
            lineas = [x.decode("ascii", "replace").strip() for x in completas]
            for x in lineas:
                anotar(x)
            return lineas

        try:
            time.sleep(1.0)
            enviar("STOP")
            enviar(f"MET:{modo}")
            enviar(f"ACT:{activacion}")
            enviar("SP:10")
            enviar("START")
            inicio = ultimo = time.monotonic()
            t_control = None
            motivo = "tiempo de control cumplido"
            ultima_c = 0
            while True:
                ahora = time.monotonic()
                for x in leer():
                    ultimo = ahora
                    if x.startswith("EV,"):
                        print(x)
                    if x.startswith("EV,CONTROL_INICIO"):
                        t_control = ahora
                    if x.startswith("C,") and ahora - ultima_c > 5:
                        ultima_c = ahora
                        print("  rampa:", x)
                    if x.startswith("EV,ERROR"):
                        motivo = x
                        return
                if ahora - ultimo > 4:
                    motivo = "el ESP32 dejó de enviar datos"
                    break
                if t_control and ahora - t_control >= duracion:
                    break
                if ahora - inicio > 130 + duracion:
                    motivo = "tiempo máximo total"
                    break
            print("Fin:", motivo)
        finally:
            enviar("STOP")
            time.sleep(0.3)
            enviar("PWM:0")
            time.sleep(0.5)
            leer()
            s.close()
            print("Ventilador apagado (STOP enviado). Registro:", ruta)
    return ruta


def resumir(ruta):
    filas = [r[1].split(",") for r in csv.reader(open(ruta, encoding="utf-8")) if len(r) > 1]
    c = [(int(p[5]), float(p[3]), float(p[4])) for p in filas if p[0] == "C" and len(p) == 6]  # C,t,fase,d,h,pwm
    d = [(int(p[1]), float(p[2]), int(p[21]), p[22]) for p in filas if p[0] == "D" and len(p) == 24]
    if c:
        print(f"rampa: PWM {c[0][0]} -> {c[-1][0]}, distancia {c[0][1]:.2f} -> {c[-1][1]:.2f} cm, "
              f"altura máx {max(x[2] for x in c):.2f} cm")
    if d:
        t = [(x[0] - d[0][0]) / 1000 for x in d]
        h = [x[1] for x in d]
        print(f"control: {len(d)} muestras en {t[-1]:.1f} s ({(len(d) - 1) / max(t[-1], 1e-3):.1f} Hz)")
        for a in range(0, int(t[-1]) + 1, 3):
            k = [i for i, x in enumerate(t) if a <= x < a + 3]
            if k:
                hs = [h[i] for i in k]
                print(f"  {a:3d}-{a + 3:<3d}s altura min/med/max {min(hs):6.2f}/{sum(hs) / len(hs):6.2f}/{max(hs):6.2f}"
                      f"  PWM {min(d[i][2] for i in k)}-{max(d[i][2] for i in k)}"
                      f"  fallos {sum(d[i][3] != 'OK' for i in k)}")


if __name__ == "__main__":
    antes = set(os.listdir(os.path.join(RAIZ, "datos", "sesiones")))
    main()
    nuevas = sorted(set(os.listdir(os.path.join(RAIZ, "datos", "sesiones"))) - antes)
    if nuevas:
        resumir(os.path.join(RAIZ, "datos", "sesiones", nuevas[-1]))
