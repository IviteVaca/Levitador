"""Pestaña «Lógica Difusa»."""

from __future__ import annotations

import numpy as np
from matplotlib.lines import Line2D
from matplotlib.patches import Polygon
from .difuso import (CENTROS_SALIDA, ETIQUETAS_ENTRADA, ETIQUETAS_SALIDA, MALLA_Z, MU_SALIDA_MALLA, consecuente, inferir, pertenencias_entrada, pertenencias_fisicas, recortar, redondear_c)
from .estilo import (COLORES_CONJUNTOS, COLOR_BANDA, COLOR_METODO, TINTA)
from .protocolo import (LineaD, METODOS_DIFUSOS, NOMBRE_METODO, SIGLA_METODO)


class VistaDifusa:
    # ---- Lógica difusa -------------------------------------------------------
    def _u_a_delta_pwm(self, u):
        return u * (self.sesion.u_n or 1)

    def _delta_pwm_a_u(self, delta):
        return delta / (self.sesion.u_n or 1)

    def _preparar_difusa(self, fig):
        gs = fig.add_gridspec(2, 3, height_ratios=(1.0, 1.25), width_ratios=(1.0, 1.0, 0.95),
                              left=0.055, right=0.985, top=0.90, bottom=0.2, hspace=0.55, wspace=0.28)
        self.titulo_dif = fig.suptitle("", fontsize=11)
        self.x_norm_entrada = np.linspace(-1.5, 1.5, 301)
        mu_norm = np.array([pertenencias_entrada(x) for x in self.x_norm_entrada])
        self._mu_norm_entrada = mu_norm
        self.ax_ent, self.lineas_ent, self.vl_ent = {}, {}, {}
        for col, eje in enumerate(("e", "de")):
            ax = self.ax_ent[eje] = fig.add_subplot(gs[0, col])
            self.lineas_ent[eje] = [ax.plot([], [], color=COLORES_CONJUNTOS[i], lw=1.6, label=et)[0]
                                    for i, et in enumerate(ETIQUETAS_ENTRADA)]
            self.vl_ent[eje] = ax.axvline(0.0, color=TINTA, lw=2.0, visible=False)
            ax.set_ylim(-0.03, 1.32)
            ax.set_ylabel("μ")
            ax.legend(loc="upper right", ncol=5, fontsize=7, handlelength=1.2, columnspacing=0.8)
        self.ax_ent["e"].set_xlabel("e = sp − h (cm)")
        self.ax_ent["de"].set_xlabel("de = −dh/dt (cm/s)")
        self._escala_dibujada = None

        ax = self.ax_bar = fig.add_subplot(gs[0, 2])
        posiciones = list(range(5)) + list(range(6, 11))
        self.barras = ax.bar(posiciones, [0.0] * 10, width=0.8,
                             color=[COLOR_METODO["CENTROIDE"]] * 5 + [COLOR_METODO["CENTRO_SUMAS"]] * 5)
        self.txt_barras = [ax.text(x, 0.0, "", ha="center", va="bottom", fontsize=7) for x in posiciones]
        ax.set_xticks(posiciones, list(ETIQUETAS_ENTRADA) * 2, fontsize=7.5)
        ax.set_ylim(0.0, 1.25)
        ax.set_title("Pertenencias  μe (azul) · μde (naranja)", fontsize=9.5)
        ax.grid(axis="x", visible=False)

        ax = self.ax_sal = fig.add_subplot(gs[1, 0:2])
        malla = np.array(MALLA_Z)
        self.malla_np = malla
        for k, etiqueta in enumerate(ETIQUETAS_SALIDA):
            ax.plot(malla, MU_SALIDA_MALLA[k], color="#7f8c8d", lw=0.9)
            ax.text(CENTROS_SALIDA[k], 1.02, etiqueta, ha="center", va="bottom", fontsize=8, color=TINTA)
        self.poly_max = Polygon(np.zeros((3, 2)), closed=True, facecolor=COLOR_BANDA, alpha=0.45,
                                edgecolor=COLOR_BANDA, lw=1.2)
        ax.add_patch(self.poly_max)
        self.ln_suma, = ax.plot([], [], ls=":", color=TINTA, lw=1.6)
        self.vl_metodo = {m: ax.axvline(0.0, color=COLOR_METODO[m], lw=1.5, visible=False) for m in METODOS_DIFUSOS}
        ax.set_xlim(-1.03, 1.03)
        ax.set_ylim(0.0, 1.15)
        ax.set_xlabel("u (salida normalizada)")
        ax.set_ylabel("μ")
        self.sec_sal = ax.secondary_xaxis("top", functions=(self._u_a_delta_pwm, self._delta_pwm_a_u))
        self.sec_sal.tick_params(labelsize=7.5)
        # Leyenda en una fila bajo el eje (dentro taparía los conjuntos de salida). Para los métodos se
        # usan muestras propias: las líneas reales nacen ocultas y la leyenda copiaría esa visibilidad.
        self.leyenda_sal = fig.legend(
            [self.poly_max, self.ln_suma] + [Line2D([], [], color=COLOR_METODO[m], lw=1.5) for m in METODOS_DIFUSOS],
            ["agregado por máximo A(z)", "suma S(z)"] + [NOMBRE_METODO[m] for m in METODOS_DIFUSOS],
            loc="lower left", bbox_to_anchor=(0.045, 0.062), ncol=5, fontsize=7.5, frameon=False)

        ax = self.ax_mat = fig.add_subplot(gs[1, 2])
        self.im_mat = ax.imshow(np.zeros((5, 5)), vmin=0.0, vmax=1.0, cmap="viridis")
        self.txt_mat = [[ax.text(j, i, "", ha="center", va="center", fontsize=7.5) for j in range(5)]
                        for i in range(5)]
        ax.set_xticks(range(5), ETIQUETAS_ENTRADA)
        ax.set_yticks(range(5), ETIQUETAS_ENTRADA)
        ax.set_xlabel("de")
        ax.set_ylabel("e")
        ax.set_title("Reglas: w = min(μe, μde) → consecuente", fontsize=9.5)
        ax.grid(False)
        self.txt_pwm_dif = fig.text(0.01, 0.015, "", family="monospace", fontsize=9, va="bottom")

    def _entradas_fisicas(self):
        """(eje, nombre de la normalización, valor, unidad) de las dos entradas del controlador."""
        g = self.sesion.ganancias
        return (("e", "E_N", g["E_N"], "cm"), ("de", "DE_N", g["DE_N"], "cm/s"))

    def _dibujar_escala_entradas(self):
        entradas = self._entradas_fisicas()
        if entradas == self._escala_dibujada:
            return
        self._escala_dibujada = entradas
        for eje, _nombre, norma, _unidad in entradas:
            x = self.x_norm_entrada * norma
            for i, linea in enumerate(self.lineas_ent[eje]):
                linea.set_data(x, self._mu_norm_entrada[:, i])
            self.ax_ent[eje].set_xlim(x[0], x[-1])

    def _dibujar_difusa(self):
        s = self.sesion
        self._dibujar_escala_entradas()
        u_n = s.u_n
        self.sec_sal.set_xlabel(f"ΔPWM = u·U_N  (U_N = {u_n})" if u_n else "ΔPWM = u·U_N  (U_N desconocido)",
                                fontsize=8.5)
        if s.ultima_difusa is None:
            self.titulo_dif.set_text("Lógica difusa — sin datos (inicie el control o pulse «Probar (TEST)»)")
            for eje, nombre, norma, unidad in self._entradas_fisicas():
                self.vl_ent[eje].set_visible(False)
                self.ax_ent[eje].set_title(f"Entrada {eje} ({unidad})   ({nombre} = {norma:g} {unidad})", fontsize=9.5)
            for linea in self.vl_metodo.values():
                linea.set_visible(False)
            self.txt_pwm_dif.set_text("")
            return

        fuente, contexto = s.ultima_difusa
        g = s.ganancias
        es_control = isinstance(fuente, LineaD)
        if es_control:
            mu_e, mu_de, aplicado = fuente.mu_e, fuente.mu_de, fuente.metodo
        else:
            mu_e, mu_de = pertenencias_fisicas(fuente.e, fuente.de, g["E_N"], g["DE_N"])
            aplicado = s.metodo  # una prueba no se aplica: se resalta el método elegido ahora
        r = inferir(mu_e, mu_de)
        u_esp = {"CENTROIDE": fuente.u_cog, "CENTRO_SUMAS": fuente.u_cos, "MEDIA_MAXIMOS": fuente.u_mom}
        u_app = {"CENTROIDE": r.u_cog, "CENTRO_SUMAS": r.u_cos, "MEDIA_MAXIMOS": r.u_mom}
        self.titulo_dif.set_text(f"Lógica difusa — {contexto}" + (
            f" — {'aplicado' if es_control else 'método elegido'}: {NOMBRE_METODO[aplicado]}" if aplicado else ""))

        for (eje, nombre, norma, unidad), valor in zip(self._entradas_fisicas(), (fuente.e, fuente.de)):
            limite = 1.5 * norma
            x = recortar(valor, -limite, limite)  # fuera del gráfico la línea queda en el borde
            self.vl_ent[eje].set_xdata([x, x])
            self.vl_ent[eje].set_visible(True)
            satura = " (satura)" if abs(valor) > norma else ""
            self.ax_ent[eje].set_title(f"{eje} = {valor:+.2f} {unidad} → x = {recortar(valor / norma, -1, 1):+.3f}"
                                       f"{satura}   ({nombre} = {norma:g} {unidad})", fontsize=9.5)

        for barra, texto, mu in zip(self.barras, self.txt_barras, tuple(mu_e) + tuple(mu_de)):
            barra.set_height(mu)
            texto.set_position((barra.get_x() + barra.get_width() / 2, mu + 0.02))
            texto.set_text(f"{mu:.2f}" if mu > 0 else "")

        malla = self.malla_np
        self.poly_max.set_xy(np.column_stack((np.r_[malla[0], malla, malla[-1]],
                                              np.r_[0.0, r.agregado_max, 0.0])))
        self.ln_suma.set_data(malla, r.agregado_suma)
        self.ax_sal.set_ylim(0.0, max(1.15, 1.08 * max(r.agregado_suma)))
        textos = self.leyenda_sal.get_texts()
        manijas = self.leyenda_sal.legend_handles
        for k, metodo in enumerate(METODOS_DIFUSOS):
            es_aplicado = metodo == aplicado
            linea = self.vl_metodo[metodo]
            linea.set_xdata([u_esp[metodo], u_esp[metodo]])
            linea.set_visible(True)
            for artista in (linea, manijas[k + 2]):
                artista.set_linewidth(3.2 if es_aplicado else 1.5)
                artista.set_linestyle("-" if es_aplicado else "--")
            textos[k + 2].set_text(f"{NOMBRE_METODO[metodo]} ({SIGLA_METODO[metodo]}) u = {u_esp[metodo]:+.3f}"
                                   + ((" (aplicada)" if es_control else " (elegido)") if es_aplicado else ""))

        self.im_mat.set_data(np.array(r.fuerzas))
        for i in range(5):
            for j in range(5):
                w = r.fuerzas[i][j]
                texto = self.txt_mat[i][j]
                texto.set_text(f"{ETIQUETAS_SALIDA[consecuente(i, j)]}\n{w:.2f}" if w > 0 else
                               ETIQUETAS_SALIDA[consecuente(i, j)])
                texto.set_color("black" if w > 0.6 else "white")
    
        recalculo = ("recalculado en la app desde los μ: "
                     + "  ".join(f"{SIGLA_METODO[m]} {u_app[m]:+.4f}" for m in METODOS_DIFUSOS))
        if es_control:
            if u_n:
                calculado = int(recortar(redondear_c(fuente.pwm_eq + fuente.u_apl * u_n), 0, 1023))
                formula = (f"PWM = pwm_eq + u·U_N = {fuente.pwm_eq} + ({fuente.u_apl:+.3f})·{u_n} = {calculado}"
                           f"   (enviado al ventilador: {fuente.pwm})")
            else:
                formula = f"PWM = pwm_eq + u·U_N = {fuente.pwm_eq} + ({fuente.u_apl:+.3f})·U_N   (U_N desconocido)"
        else:
            formula = "PWM = pwm_eq + u·U_N   (prueba: el ventilador no cambia)"
        self.txt_pwm_dif.set_text(f"{formula}\n{recalculo}")
