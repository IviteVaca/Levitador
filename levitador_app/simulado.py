"""Conexión con el levitador virtual (simulador/simulador.cpp), con la misma forma que ConexionSerie."""

from __future__ import annotations

import glob
import os
import subprocess
import threading
from datetime import datetime

from .estilo import CARPETA_APP

PUERTO_SIMULADOR = "SIMULADOR"
OPCION_SIMULADOR = f"{PUERTO_SIMULADOR} — levitador virtual"
EJECUTABLE = os.path.join(CARPETA_APP, "simulador", "bin", "simulador.exe")
SIN_VENTANA = getattr(subprocess, "CREATE_NO_WINDOW", 0)


def compilar_si_hace_falta():
    """Compila el simulador con g++ si no existe o si cambió el firmware o la física."""
    firmware = os.path.join(CARPETA_APP, "firmware", "levitador")
    unidades = [os.path.join(CARPETA_APP, "simulador", "simulador.cpp"), os.path.join(firmware, "Sensor.cpp"),
                *glob.glob(os.path.join(firmware, "src", "modos", "**", "*.cpp"), recursive=True)]
    dependencias = unidades + glob.glob(os.path.join(firmware, "**", "*.h"), recursive=True) + [
        os.path.join(firmware, "levitador.ino"), os.path.join(CARPETA_APP, "simulador", "fisica.h")]
    if os.path.exists(EJECUTABLE) and os.path.getmtime(EJECUTABLE) >= max(map(os.path.getmtime, dependencias)):
        return
    os.makedirs(os.path.dirname(EJECUTABLE), exist_ok=True)
    arduino_falso = os.path.join(CARPETA_APP, "pruebas", "simulador_firmware")
    r = subprocess.run(["g++", "-std=c++17", "-O2", "-static", "-I" + arduino_falso, "-I" + firmware,
                        *unidades, "-o", EJECUTABLE],
                       capture_output=True, text=True, creationflags=SIN_VENTANA)
    if r.returncode != 0:
        raise OSError("no se pudo compilar el simulador:\n" + r.stderr[-800:])


class ConexionSimulada:
    """Las líneas del firmware llegan como "linea" y el estado del mundo como "sim"."""

    def __init__(self, cola, ident):
        compilar_si_hace_falta()
        self.puerto = PUERTO_SIMULADOR
        self._cola = cola
        self._ident = ident
        self._cerrando = False
        self._proceso = subprocess.Popen([EJECUTABLE], stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                         text=True, bufsize=1, creationflags=SIN_VENTANA)
        self._hilo = threading.Thread(target=self._leer, name="lector-simulador", daemon=True)
        self._hilo.start()

    def _leer(self):
        for cruda in self._proceso.stdout:
            texto = cruda.strip()
            if texto:
                tipo = "sim" if texto.startswith("#EST,") else "linea"
                self._cola.put((self._ident, tipo, datetime.now(), texto))
        if not self._cerrando:
            self._cola.put((self._ident, "perdida", datetime.now(), "el simulador se cerró"))

    def escribir(self, comando):
        self._proceso.stdin.write(comando + "\n")
        self._proceso.stdin.flush()

    def cerrar(self):
        self._cerrando = True
        try:
            self.escribir("SIM:SALIR")
            self._proceso.wait(timeout=1.0)
        except (OSError, ValueError, subprocess.TimeoutExpired):
            self._proceso.kill()
        self._hilo.join(timeout=1.0)
