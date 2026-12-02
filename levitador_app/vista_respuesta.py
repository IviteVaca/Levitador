"""Pestaña «Respuesta»: error vs tiempo."""

from __future__ import annotations

from matplotlib.collections import LineCollection
from matplotlib.lines import Line2D
from matplotlib.patches import Patch
from .estilo import (COLORES_CUADRANTE, COLOR_BANDA, COLOR_PICOS, COLOR_TS, ETIQUETAS_CUADRANTE, GRIS, P_RESP, RGBA_CUADRANTE, TINTA, _indices_espaciados, _limite_simetrico, tramos_por_cuadrante)
from .protocolo import (NOMBRE_METODO, METODOS_DIFUSOS)
from .metricas import (TOLERANCIA, TOLERANCIA_AMPLIA, calcular_metricas)


class VistaRespuesta:
    # ---- Respuesta -----------------------------------------------------------
    def _preparar_respuesta(self, fig):
        fig.subplots_adjust(left=0.065, right=0.985, top=0.94, bottom=0.24)
        ax = self.ax_resp = fig.add_subplot(111)
        ax.axhspan(-TOLERANCIA, TOLERANCIA, color=COLOR_BANDA, alpha=0.14, zorder=0)
        ax.axhline(0.0, color=TINTA, ls="--", lw=1.0, zorder=1)
        self.lc_resp = LineCollection([], linewidths=1.9, zorder=3)
        ax.add_collection(self.lc_resp)
        self.mk_cruces, = ax.plot([], [], "o", color=TINTA, ms=5, zorder=5)
        self.mk_picos, = ax.plot([], [], "D", color=COLOR_PICOS, ms=5, zorder=5)
        self.linea_ts = ax.axvline(0.0, color=COLOR_TS, ls=":", lw=2.2, visible=False, zorder=4)
        self.txt_ts = ax.text(0.0, 0.0, "", color=COLOR_TS, fontsize=9, ha="left", va="bottom", visible=False)
        self.txt_resp_vacio = ax.text(0.5, 0.5, "", transform=ax.transAxes, ha="center", va="center",
                                      fontsize=12, color=GRIS)
        ax.set_xlabel("Tiempo desde CONTROL_INICIO (s)")
        ax.set_ylabel("Error e = sp − h (cm)")
        manijas = [Line2D([], [], color=c, lw=3) for c in COLORES_CUADRANTE]
        manijas += [Patch(color=COLOR_BANDA, alpha=0.35), Line2D([], [], color=TINTA, ls="--"),
                    Line2D([], [], color=TINTA, marker="o", ls=""), Line2D([], [], color=COLOR_PICOS, marker="D", ls=""),
                    Line2D([], [], color=COLOR_TS, ls=":", lw=2)]
        etiquetas = list(ETIQUETAS_CUADRANTE) + [f"banda ±{TOLERANCIA} cm", "ref (e = 0)",
                                                 "cruces b", "picos c", "t_s establecimiento"]
        # Debajo del eje: dentro taparía las etiquetas de los picos.
        ax.legend(manijas, etiquetas, loc="upper center", bbox_to_anchor=(0.5, -0.095), ncol=5, fontsize=8,
                  frameon=False)
        self.txt_metricas = fig.text(0.01, 0.015, "", family="monospace", fontsize=9, va="bottom")
        self.textos_cruces, self.textos_picos = [], []

    @staticmethod
    def _pool_textos(ax, pool, cantidad, **estilo):
        while len(pool) < cantidad:
            pool.append(ax.text(0.0, 0.0, "", zorder=6, **estilo))
        for k, texto in enumerate(pool):
            texto.set_visible(k < cantidad)
        return pool

    def _corrida_mostrada(self):
        corridas = self.sesion.corridas
        if self.corrida_vista is not None and self.corrida_vista not in corridas:
            self.corrida_vista = None  # se descartó por el límite de memoria
        if self.corrida_vista is not None:
            return self.corrida_vista
        return corridas[-1] if corridas else None

    def _dibujar_respuesta(self):
        ax = self.ax_resp
        corrida = self._corrida_mostrada()
        corridas = self.sesion.corridas
        if corrida is None:
            self.lbl_vista.configure(text="Sin corridas")
            self.lc_resp.set_segments([])
            for marca in (self.mk_cruces, self.mk_picos):
                marca.set_data([], [])
            for pool in (self.textos_cruces, self.textos_picos):
                self._pool_textos(ax, pool, 0)
            self.linea_ts.set_visible(False)
            self.txt_ts.set_visible(False)
            self.txt_resp_vacio.set_text("Sin corridas todavía: pulse ▶ INICIAR")
            ax.set_title("Error vs Tiempo")
            ax.set_xlim(0, 30)
            ax.set_ylim(-10, 10)
            self.txt_metricas.set_text("")
            return

        en_vivo = corrida is self.sesion.activa
        self.lbl_vista.configure(text=f"Corrida {corridas.index(corrida) + 1} de {len(corridas)}"
                                      + (" (en vivo)" if self.corrida_vista is None else ""))
        self.txt_resp_vacio.set_text("")
        t, e, de = corrida.columna("t"), corrida.columna("e"), corrida.columna("de")
        if len(t) >= 2:
            tramos, cuadrantes = tramos_por_cuadrante(t, e, de)
            self.lc_resp.set_segments(tramos)
            self.lc_resp.set_color(RGBA_CUADRANTE[cuadrantes])
        else:
            self.lc_resp.set_segments([])

        m = calcular_metricas(t, e)
        t_fin = max(10.0, float(t[-1]))
        y_max = _limite_simetrico(e)
        ax.set_xlim(0.0, t_fin * 1.02)
        ax.set_ylim(-y_max, y_max)
        separacion = 0.018 * t_fin

        self.mk_cruces.set_data(m.cruces, [0.0] * len(m.cruces))
        elegidos = _indices_espaciados(m.cruces, separacion)
        for texto, k in zip(self._pool_textos(ax, self.textos_cruces, len(elegidos), color=TINTA,
                                              fontsize=8, ha="center", va="bottom"), elegidos):
            texto.set_position((m.cruces[k], 0.035 * y_max))
            texto.set_text(f"b{k + 1}")

        self.mk_picos.set_data([p[0] for p in m.picos], [p[1] for p in m.picos])
        elegidos = _indices_espaciados([p[0] for p in m.picos], separacion)
        for texto, k in zip(self._pool_textos(ax, self.textos_picos, len(elegidos), color=COLOR_PICOS,
                                              fontsize=8, ha="center"), elegidos):
            t_p, e_p = m.picos[k]
            arriba = e_p > 0
            texto.set_position((t_p, e_p + (0.04 if arriba else -0.04) * y_max))
            texto.set_verticalalignment("bottom" if arriba else "top")
            texto.set_text(f"c{k + 1}\n{e_p:+.1f}" if arriba else f"{e_p:+.1f}\nc{k + 1}")

        if m.t_s is not None:
            self.linea_ts.set_xdata([m.t_s, m.t_s])
            self.txt_ts.set_position((m.t_s, -0.92 * y_max))
            self.txt_ts.set_text(f" t_s = {m.t_s:.1f} s")
        self.linea_ts.set_visible(m.t_s is not None)
        self.txt_ts.set_visible(m.t_s is not None)

        tipo = "Fuzzy PD — " if corrida.metodo in METODOS_DIFUSOS else ""
        ax.set_title(f"{tipo}{NOMBRE_METODO[corrida.metodo]} — Error vs Tiempo — "
                     f"Corrida #{corrida.numero} (ref = {corrida.sp:g} cm)")
        self.txt_metricas.set_text(self._texto_metricas(m, corrida, en_vivo))

    @staticmethod
    def _texto_metricas(m, corrida, en_vivo):
        sobre = f"{m.sobreimpulso:.2f} cm" + (f" ({m.sobreimpulso_pct:.0f} % de |e0|)"
                                              if m.sobreimpulso_pct is not None else "")
        if m.pct_tol is not None:
            permanencia = (f"desde 30 s: {m.pct_tol:.0f} % dentro de ±{TOLERANCIA} cm, "
                           f"{m.pct_tol_amplia:.0f} % dentro de ±{TOLERANCIA_AMPLIA:g} cm")
        else:
            permanencia = "desde 30 s: — (la corrida aún no llega a 30 s)"
        extra = f"{len(corrida)} muestras, {corrida.duracion:.1f} s" + (", en curso" if en_vivo else "")
        if corrida.descartados:
            extra += f", se descartaron los {corrida.descartados} puntos más antiguos"
        return (f"e0 = {m.e0:+.2f} cm    e final (prom. 3 s) = {m.e_final:+.2f} cm    "
                f"t_s = {f'{m.t_s:.1f} s' if m.t_s is not None else 'no establecido'}    "
                f"sobreimpulso = {sobre}    IAE = {m.iae:.1f} cm·s\n{permanencia}    |    {extra}")

    def _ver_corrida(self, paso):
        corridas = self.sesion.corridas
        if not corridas:
            return
        k = corridas.index(self._corrida_mostrada()) + paso
        k = max(0, min(k, len(corridas) - 1))
        self.corrida_vista = None if k == len(corridas) - 1 else corridas[k]
        self.redibujar(P_RESP)

    def _nueva_corrida(self):
        if self.sesion.nueva_corrida_manual():
            self.corrida_vista = None
            self._info("Nueva corrida: los próximos datos de control empiezan en t = 0.")
        else:
            self._info("No hay control en curso: la próxima corrida empieza con ▶ INICIAR.")
