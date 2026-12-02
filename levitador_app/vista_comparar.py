"""Pestaña «Comparar métodos»."""

from __future__ import annotations

from .estilo import (COLOR_BANDA, COLOR_METODO, GRIS, TINTA, _fmt, _limite_simetrico)
from .metricas import (DURACION_MIN_COMPARAR, TOLERANCIA, TOLERANCIA_AMPLIA, T_ESTACIONARIO, tabla_comparacion)
from .protocolo import (METODOS, NOMBRE_METODO)


class VistaComparar:
    # ---- Comparar métodos ----------------------------------------------------
    def _preparar_comparar(self, fig):
        gs = fig.add_gridspec(2, 1, height_ratios=(2.4, 1.2), left=0.09, right=0.985, top=0.93,
                              bottom=0.03, hspace=0.18)
        ax = self.ax_comp = fig.add_subplot(gs[0])
        ax.axhspan(-TOLERANCIA, TOLERANCIA, color=COLOR_BANDA, alpha=0.14, zorder=0)
        ax.axhline(0.0, color=TINTA, ls="--", lw=1.0)
        ax.set_xlabel("Tiempo desde el inicio de cada corrida (s)")
        ax.set_ylabel("Error e = sp − h (cm)")
        self.lineas_comp = {m: ax.plot([], [], color=COLOR_METODO[m], lw=1.5)[0] for m in METODOS}
        self.ventana_comp = [ax.axvline(0.0, color=TINTA, ls=":", lw=1.2, visible=False) for _ in range(2)]
        self.txt_comp_vacio = ax.text(0.5, 0.5, "", transform=ax.transAxes, ha="center", va="center",
                                      fontsize=11, color=GRIS)
        self._clave_leyenda_comp = None
        ax_tabla = fig.add_subplot(gs[1])
        ax_tabla.axis("off")
        columnas = ("Método", "Corrida", f"% ±{TOLERANCIA} cm", f"% ±{TOLERANCIA_AMPLIA:g} cm",
                    "IAE/s (cm)", "Sobreimpulso (cm)", "t_s (s)")
        self.tabla_comp = ax_tabla.table(cellText=[["—"] * len(columnas) for _ in METODOS],
                                         colLabels=columnas, loc="center", cellLoc="center")
        self.tabla_comp.auto_set_font_size(False)
        self.tabla_comp.set_fontsize(9)
        self.tabla_comp.scale(1.0, 1.35)
        for (fila, _col), celda in self.tabla_comp.get_celld().items():
            celda.set_facecolor("#e5e7eb" if fila == 0 else "#ffffff")
            celda.set_edgecolor("#9ca3af")
            celda.get_text().set_color(TINTA)
        for fila, metodo in enumerate(METODOS, start=1):
            celda = self.tabla_comp[fila, 0].get_text()
            celda.set_text(NOMBRE_METODO[metodo])
            celda.set_color(COLOR_METODO[metodo])

    def _dibujar_comparar(self):
        ax = self.ax_comp
        elegidas = self.sesion.corridas_comparables()
        resultado = tabla_comparacion(elegidas)
        clave = tuple((m, elegidas[m].numero) for m in METODOS if m in elegidas)
        y_max, t_max = 5.0, 30.0
        for metodo, linea in self.lineas_comp.items():
            corrida = elegidas.get(metodo)
            linea.set_visible(corrida is not None)
            if corrida is None:
                linea.set_data([], [])
                continue
            t, e = corrida.columna("t"), corrida.columna("e")
            linea.set_data(t, e)
            linea.set_label(f"{NOMBRE_METODO[metodo]} — corrida #{corrida.numero} (ref {corrida.sp:g} cm)")
            y_max = max(y_max, _limite_simetrico(e))
            t_max = max(t_max, float(t[-1]))
        if clave != self._clave_leyenda_comp:
            self._clave_leyenda_comp = clave
            leyenda = ax.get_legend()
            if leyenda is not None:
                leyenda.remove()
            if clave:
                ax.legend(loc="upper right", fontsize=8)
        ax.set_xlim(0.0, t_max * 1.02)
        ax.set_ylim(-y_max, y_max)

        if resultado is None:
            self.txt_comp_vacio.set_text(f"Aún no hay corridas de al menos {DURACION_MIN_COMPARAR:.0f} s.")
            ax.set_title("Comparación de métodos (datos reales)")
            for linea in self.ventana_comp:
                linea.set_visible(False)
            for fila in range(1, len(METODOS) + 1):
                for col in range(1, 7):
                    self.tabla_comp[fila, col].get_text().set_text("—")
            return
        inicio, fin, filas = resultado
        self.txt_comp_vacio.set_text("")
        nota = "" if inicio == T_ESTACIONARIO else " (alguna corrida dura ≤ 30 s: ventana completa)"
        ax.set_title(f"Comparación de métodos — última corrida ≥ {DURACION_MIN_COMPARAR:.0f} s de cada uno — "
                     f"ventana común [{inicio:.1f}, {fin:.1f}] s{nota}")
        for linea, x in zip(self.ventana_comp, (inicio, fin)):
            linea.set_xdata([x, x])
            linea.set_visible(True)
        for n, metodo in enumerate(METODOS, start=1):
            fila = filas.get(metodo)
            textos = ("—",) * 6 if fila is None else (
                f"#{fila['corrida'].numero} (ref {fila['corrida'].sp:g})",
                _fmt(fila["pct_tol"], ".0f", " %"), _fmt(fila["pct_tol_amplia"], ".0f", " %"),
                _fmt(fila["iae_s"], ".2f"), f"{fila['sobreimpulso']:.2f}",
                f"{fila['t_s']:.1f}" if fila["t_s"] is not None else "no establecido")
            for col, texto in enumerate(textos, start=1):
                self.tabla_comp[n, col].get_text().set_text(texto)
