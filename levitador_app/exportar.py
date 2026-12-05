"""Guardar PNG/CSV e imprimir."""

from __future__ import annotations

import csv
import itertools
import os
import tempfile
from datetime import datetime
from tkinter import filedialog, messagebox
from .estilo import (CARPETA_APP, P_COMP, P_DIF, P_PWM, P_RESP, _fmt)
from .sesion import (ENCABEZADO_CSV_CORRIDA)
from .protocolo import (METODOS)
from .metricas import (tabla_comparacion)


class Exportar:
    # ------------------------------------------------------------------ guardar e imprimir
    def _nombre_sugerido(self, pestana):
        sello = datetime.now().strftime("%Y%m%d_%H%M%S")
        if pestana == P_RESP:
            corrida = self._corrida_mostrada()
            if corrida is not None:
                return f"respuesta_corrida{corrida.numero}_{corrida.metodo.lower()}_sp{corrida.sp:g}_{sello}"
        base = {P_RESP: "respuesta", P_COMP: "comparar_metodos", P_PWM: "pwm_vs_altura", P_DIF: "logica_difusa"}
        return f"{base[pestana]}_{sello}"

    @staticmethod
    def _carpeta_graficas():
        carpeta = os.path.join(CARPETA_APP, "resultados", "graficas")
        os.makedirs(carpeta, exist_ok=True)
        return carpeta

    def exportar_figura(self, pestana, ruta, dpi=150):
        self._actualizar_artistas(pestana)  # el archivo lleva los últimos datos aunque falte un redibujo
        self._sucio[pestana] = True         # savefig no toca la pantalla: el próximo tick la pone al día
        figura = self.figuras[pestana]
        figura.savefig(ruta, dpi=dpi, facecolor=figura.get_facecolor())

    def exportar_csv(self, pestana, ruta):
        """Escribe el CSV de la pestaña (encabezado + datos). Devuelve el número de filas de datos."""
        filas = list(self._filas_csv(pestana))
        with open(ruta, "w", newline="", encoding="utf-8") as archivo:
            csv.writer(archivo).writerows(filas)
        return len(filas) - 1

    def _hay_datos_csv(self, pestana):
        return next(itertools.islice(self._filas_csv(pestana), 1, None), None) is not None

    def _filas_csv(self, pestana):
        if pestana == P_RESP:
            yield ENCABEZADO_CSV_CORRIDA
            corrida = self._corrida_mostrada()
            if corrida is not None:
                yield from corrida.filas_csv()
        elif pestana == P_COMP:
            yield ("metodo", "corrida", "setpoint_cm", "duracion_s", "ventana_ini_s", "ventana_fin_s",
                   "pct_dentro_1_5cm", "pct_dentro_3cm", "iae_por_s_cm", "sobreimpulso_cm", "t_s_s")
            resultado = tabla_comparacion(self.sesion.corridas_comparables())
            if resultado is not None:
                inicio, fin, filas = resultado
                for metodo in METODOS:
                    f = filas.get(metodo)
                    if f is not None:
                        c = f["corrida"]
                        yield (metodo, c.numero, f"{c.sp:.2f}", f"{c.duracion:.2f}", f"{inicio:.1f}", f"{fin:.2f}",
                               _fmt(f["pct_tol"], ".1f"), _fmt(f["pct_tol_amplia"], ".1f"), _fmt(f["iae_s"], ".4f"),
                               f"{f['sobreimpulso']:.2f}", _fmt(f["t_s"], ".2f"))
        elif pestana == P_PWM:
            yield ("curva", "origen", "t_ms", "pwm", "altura_cm")
            for curva in self.sesion.curvas:
                for origen, t_ms, pwm, h in zip(curva.origen, curva.t_ms, curva.pwm, curva.h):
                    yield (curva.nombre, origen, t_ms, pwm, f"{h:.2f}")

    def _guardar_png(self, pestana):
        ruta = filedialog.asksaveasfilename(
            parent=self, title="Guardar gráfica", initialdir=self._carpeta_graficas(),
            initialfile=self._nombre_sugerido(pestana) + ".png", defaultextension=".png",
            filetypes=[("Imagen PNG", "*.png"), ("Documento PDF", "*.pdf"), ("Vectorial SVG", "*.svg")])
        if not ruta:
            return
        try:
            self.exportar_figura(pestana, ruta)
        except (OSError, ValueError) as exc:
            messagebox.showerror("Guardar gráfica", f"No se pudo guardar:\n{exc}", parent=self)
            return
        self._info(f"Gráfica guardada: {ruta}")

    def _guardar_csv(self, pestana):
        if not self._hay_datos_csv(pestana):
            self._info("No hay datos para guardar en esta pestaña.", error=True)
            return
        ruta = filedialog.asksaveasfilename(
            parent=self, title="Guardar datos", initialdir=self._carpeta_graficas(),
            initialfile=self._nombre_sugerido(pestana) + ".csv", defaultextension=".csv",
            filetypes=[("CSV", "*.csv")])
        if not ruta:
            return
        try:
            filas = self.exportar_csv(pestana, ruta)
        except OSError as exc:
            messagebox.showerror("Guardar CSV", f"No se pudo guardar:\n{exc}", parent=self)
            return
        self._info(f"CSV guardado ({filas} filas): {ruta}")

    def imprimir(self, pestana):
        """Guarda la figura como PNG temporal y la manda a la impresora de Windows. Devuelve la ruta."""
        ruta = os.path.join(tempfile.gettempdir(), self._nombre_sugerido(pestana) + ".png")
        try:
            self.exportar_figura(pestana, ruta)
        except (OSError, ValueError) as exc:
            messagebox.showerror("Imprimir", f"No se pudo preparar la imagen:\n{exc}", parent=self)
            return None
        abrir = getattr(os, "startfile", None)  # solo existe en Windows
        if abrir is None:
            self._info(f"Impresión directa solo en Windows. Imagen guardada en {ruta}", error=True)
            return ruta
        try:
            abrir(ruta, "print")
            self._info("Enviado a imprimir (Windows abrirá su diálogo de impresión).")
        except OSError:
            try:
                abrir(ruta)  # sin programa asociado a "imprimir": se abre la imagen para imprimir desde el visor
                self._info("No hay impresión directa para PNG: se abrió la imagen, imprímala con Ctrl+P.")
            except OSError as exc:
                messagebox.showerror("Imprimir", f"No se pudo imprimir ni abrir la imagen:\n{exc}", parent=self)
        return ruta
