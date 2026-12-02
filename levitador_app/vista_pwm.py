"""Pestaña «PWM vs Altura»."""

from __future__ import annotations

from .estilo import (GRIS, PALETA_CURVAS, P_PWM)


class VistaPWM:
    # ---- PWM vs Altura -------------------------------------------------------
    def _preparar_pwm(self, fig):
        fig.subplots_adjust(left=0.065, right=0.985, top=0.93, bottom=0.09)
        ax = self.ax_pwm = fig.add_subplot(111)
        ax.set_title("PWM vs Altura (rampa de calibración, control, barridos y PWM manual)")
        ax.set_xlabel("PWM (0–1023)")
        ax.set_ylabel("Altura h (cm)")
        ax.set_xlim(0, 1023)
        self.lineas_pwm = {}
        self.vl_desp = ax.axvline(0, color="#ff7f50", ls="--", lw=1.2, visible=False)
        self.vl_eq = ax.axvline(0, color="#2ecc71", ls="--", lw=1.2, visible=False)
        self.hl_hmax = ax.axhline(0, color="#e74c3c", ls=":", lw=1.2, visible=False)
        self.txt_pwm_marcas = ax.text(0.01, 0.98, "", transform=ax.transAxes, va="top", fontsize=9)
        self.txt_pwm_vacio = ax.text(0.5, 0.5, "", transform=ax.transAxes, ha="center", va="center",
                                     fontsize=11, color=GRIS)

    def _dibujar_pwm(self):
        ax, s = self.ax_pwm, self.sesion
        vivas = {c.numero for c in s.curvas}
        cambio = False
        for numero in [n for n in self.lineas_pwm if n not in vivas]:
            self.lineas_pwm.pop(numero).remove()
            cambio = True
        h_dato_max = 0.0
        for curva in s.curvas:
            linea = self.lineas_pwm.get(curva.numero)
            if linea is None:
                color = PALETA_CURVAS[(curva.numero - 1) % len(PALETA_CURVAS)]
                linea = self.lineas_pwm[curva.numero] = ax.plot([], [], lw=1.4, color=color, label=curva.nombre)[0]
                cambio = True
            linea.set_data(curva.pwm, curva.h)
            if len(curva):
                h_dato_max = max(h_dato_max, max(curva.h))
        if cambio:
            leyenda = ax.get_legend()
            if leyenda is not None:
                leyenda.remove()
            if self.lineas_pwm:
                ax.legend(loc="lower right", fontsize=8)

        marcas = []
        for linea, valor, nombre in ((self.vl_desp, s.pwm_desp, "PWM despegue"),
                                     (self.vl_eq, s.pwm_eq, "PWM equilibrio")):
            if valor is not None:
                linea.set_xdata([valor, valor])
                marcas.append(f"{nombre} = {valor:.0f}")
            linea.set_visible(valor is not None)
        if s.h_max is not None:
            self.hl_hmax.set_ydata([s.h_max, s.h_max])
            marcas.append(f"altura útil = {s.h_max:.1f} cm")
        self.hl_hmax.set_visible(s.h_max is not None)
        self.txt_pwm_marcas.set_text("   ".join(marcas))
        self.txt_pwm_vacio.set_text("" if any(len(c) for c in s.curvas) else
                                    "Sin datos: se llena con la rampa de INICIAR, el control, los barridos y el PWM manual.")
        ax.set_ylim(0.0, max(s.h_max or 0.0, h_dato_max, 10.0) + 2.0)

    def _nueva_curva(self):
        self.sesion.nueva_curva()
        self._marcar(P_PWM)
        self._info(f"Los próximos puntos PWM–altura van a «{self.sesion.curva_actual.nombre}».")
