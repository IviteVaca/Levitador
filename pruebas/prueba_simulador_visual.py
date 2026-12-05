"""
Abre la app, la conecta al levitador virtual, controla con varios modos y condiciones, y guarda
capturas de la ventana. Tarda ~1 minuto y no necesita hardware.
    python pruebas/prueba_simulador_visual.py
"""

import os
import sys
import tempfile
import time

from PIL import ImageGrab

RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, RAIZ)
from levitador_app.ventana import App  # noqa: E402
from levitador_app.vista_simulador import P_SIM  # noqa: E402

SALIDA = os.path.join(RAIZ, "resultados", "simulacion", "firmware")


def correr(app, segundos):
    fin = time.monotonic() + segundos
    while time.monotonic() < fin:
        app.update()
        time.sleep(0.01)


def capturar(app, nombre):
    app.lift()
    correr(app, 0.5)
    x, y = app.winfo_rootx(), app.winfo_rooty()
    ImageGrab.grab((x, y, x + app.winfo_width(), y + app.winfo_height()), all_screens=True).save(
        os.path.join(SALIDA, nombre))


def main():
    os.makedirs(SALIDA, exist_ok=True)
    app = App(carpeta_registro=os.path.join(tempfile.mkdtemp(), "sesiones"))
    app.attributes("-topmost", True)
    app.combo_puerto.set("SIMULADOR — levitador virtual")
    app.conectar()
    app.tabs.set(P_SIM)
    correr(app, 3)
    app.enviar("SIM:VEL=10")
    app.enviar("MET:4")
    app.enviar("START")
    correr(app, 12)
    s = app.sim_estado
    print(f"refuerzo, nominal   : estado={app.sesion.estado} altura={s['h']:.1f} cm")
    capturar(app, "simulador_1.png")
    for orden in ("SIM:TEMP=38", "SIM:PELOTA=3.8", "SIM:TUBO=4.9", "SIM:EMPUJON", "MET:5"):
        app.enviar(orden)
    correr(app, 5)
    s = app.sim_estado
    print(f"híbrido, cambiado   : T={s['TEMP']:.0f} altura={s['h']:.1f} cm PWM={s['pwm']:.0f}")
    capturar(app, "simulador_2.png")
    app._sim_aleatorio()   # recalibra solo
    correr(app, 12)
    s = app.sim_estado
    print(f"condiciones azar    : T={s['TEMP']:.0f} d={s['PELOTA']} tubo={s['TUBO']} altura={s['h']:.1f} cm")
    app.enviar("STOP")
    correr(app, 1)
    print(f"tras STOP           : estado={app.sesion.estado} pwm={app.sim_estado['pwm']:.0f}")
    print(f"líneas válidas={app.sesion.lineas_validas} inválidas={app.sesion.lineas_invalidas} "
          f"corridas={[(c.metodo, round(c.duracion)) for c in app.sesion.corridas]}")
    app.cerrar()


if __name__ == "__main__":
    main()
