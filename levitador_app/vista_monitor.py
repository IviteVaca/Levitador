"""Pestaña «Monitor»."""

from __future__ import annotations

from .estilo import (P_MON)


class VistaMonitor:
    # ---- Monitor -------------------------------------------------------------
    def _dibujar_monitor(self):
        if not self.var_autodesplazar.get():
            return  # pausado: el usuario está leyendo o copiando
        lineas = self.monitor_eventos if self.var_solo_eventos.get() else self.monitor_todas
        self.txt_monitor.configure(state="normal")
        self.txt_monitor.delete("1.0", "end")
        self.txt_monitor.insert("end", "\n".join(lineas))
        self.txt_monitor.configure(state="disabled")
        self.txt_monitor.see("end")

    def _limpiar_monitor(self):
        self.monitor_todas.clear()
        self.monitor_eventos.clear()
        self.redibujar(P_MON)

    def _anotar_monitor(self, hora, texto, es_evento):
        linea = f"{hora:%H:%M:%S}.{hora.microsecond // 1000:03d}  {texto}"
        self.monitor_todas.append(linea)
        if es_evento:
            self.monitor_eventos.append(linea)
        self._sucio[P_MON] = True
