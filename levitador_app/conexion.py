"""Puerto serie y registro de sesión."""

from __future__ import annotations

import csv
import os
import serial
import threading
from datetime import datetime


# =============================================================================
# 5. Conexión serie y registro de sesión
# =============================================================================

BAUDIOS = 115200
MAX_BYTES_SIN_FIN = 4096  # basura sin '\n' (p. ej. el arranque del ESP32 a otra velocidad)


class ConexionSerie:
    """Puerto serie con un hilo lector que deja cada línea completa en la cola de la interfaz."""

    def __init__(self, puerto, cola, ident):
        self.puerto = puerto
        self._cola = cola
        self._ident = ident
        self._parar = threading.Event()
        self._ser = serial.Serial()
        self._ser.port = puerto
        self._ser.baudrate = BAUDIOS
        self._ser.timeout = 0.1
        self._ser.write_timeout = 1.0
        # DTR/RTS inactivos al abrir: no se dispara el auto-reset del ESP32, así conectar o
        # reconectar no interrumpe un control en curso.
        self._ser.dtr = False
        self._ser.rts = False
        self._ser.open()
        self._hilo = threading.Thread(target=self._leer, name=f"lector-{puerto}", daemon=True)
        self._hilo.start()

    def _leer(self):
        pendiente = bytearray()
        try:
            while not self._parar.is_set():
                datos = self._ser.read(self._ser.in_waiting or 1)
                if not datos:
                    continue
                pendiente += datos
                *completas, resto = pendiente.split(b"\n")
                pendiente = resto if len(resto) <= MAX_BYTES_SIN_FIN else bytearray()
                hora = datetime.now()
                for cruda in completas:
                    texto = cruda.decode("ascii", errors="replace").strip()
                    if texto:
                        self._cola.put((self._ident, "linea", hora, texto))
        except Exception as exc:  # cualquier fallo del puerto (USB desenchufado...) termina la lectura
            if not self._parar.is_set():
                self._cola.put((self._ident, "perdida", datetime.now(), str(exc) or type(exc).__name__))

    def escribir(self, comando):
        self._ser.write((comando + "\n").encode("ascii", errors="replace"))

    def cerrar(self):
        self._parar.set()
        self._hilo.join(timeout=1.0)
        try:
            self._ser.close()
        except (serial.SerialException, OSError):
            pass  # el puerto ya no existe (desconexión física): no hay nada que cerrar


class RegistroSesion:
    """sesion_YYYYMMDD_HHMMSS.csv (hora, línea cruda). Se crea con la primera línea, no al abrir la app."""

    def __init__(self, carpeta):
        self.carpeta = carpeta
        self.ruta = None
        self.fallo = None
        self._archivo = None
        self._escritor = None
        self._pendiente = False

    def escribir(self, hora, linea):
        if self.fallo is not None:
            return
        try:
            if self._archivo is None:
                os.makedirs(self.carpeta, exist_ok=True)
                self.ruta = os.path.join(self.carpeta, datetime.now().strftime("sesion_%Y%m%d_%H%M%S.csv"))
                self._archivo = open(self.ruta, "w", newline="", encoding="utf-8")
                self._escritor = csv.writer(self._archivo)
                self._escritor.writerow(("hora", "linea"))
            self._escritor.writerow((hora.strftime("%H:%M:%S.%f")[:-3], linea))
            self._pendiente = True
        except OSError as exc:
            self.fallo = str(exc)

    def vaciar(self):
        if self._pendiente and self.fallo is None:
            try:
                self._archivo.flush()
            except OSError as exc:
                self.fallo = str(exc)
            self._pendiente = False

    def cerrar(self):
        if self._archivo is not None:
            try:
                self._archivo.close()
            except OSError:
                pass  # cerrar al salir: si el disco falló ya se informó al escribir
            self._archivo = None
