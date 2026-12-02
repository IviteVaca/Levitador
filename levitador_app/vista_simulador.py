"""Pestaña «Simulador»: dibujo animado del levitador virtual y sus condiciones físicas."""

from __future__ import annotations

import math
import tkinter as tk

import customtkinter as ctk

from .simulado import ConexionSimulada

P_SIM = "Simulador"
D0 = 33.0           # igual que Fisica::D0
CONTROLES = (       # clave, texto, mínimo, máximo, inicial, formato
    ("TEMP", "Temperatura (°C)", 0, 45, 25, "{:.0f}"),
    ("PELOTA", "Diámetro pelota (cm)", 3.0, 4.5, 4.0, "{:.2f}"),
    ("MASA", "Masa pelota (g)", 1.5, 4.0, 2.7, "{:.2f}"),
    ("TUBO", "Diámetro tubo (cm)", 4.4, 6.0, 5.0, "{:.2f}"),
    ("ESFERA", "Imperfección esférica (%)", 0, 6, 1.5, "{:.1f}"),
    ("ROCE", "Roce con el tubo (μ)", 0.0, 1.0, 0.3, "{:.2f}"),
    ("CAPAS", "Capas de aire (%)", 0, 10, 3, "{:.1f}"),
    ("VEL", "Velocidad del tiempo (×)", 1, 10, 1, "{:.0f}"),
)


class VistaSimulador:
    def _construir_simulador(self):
        self.tabs.add(P_SIM)
        marco = self.tabs.tab(P_SIM)
        self.lienzo = tk.Canvas(marco, background="#ffffff", highlightthickness=0, width=520)
        self.lienzo.pack(side="left", fill="both", expand=True, padx=(0, 8))
        self.lienzo.bind("<Button-1>", self._sim_clic)
        panel = ctk.CTkScrollableFrame(marco, width=290)
        panel.pack(side="right", fill="y")

        ctk.CTkLabel(panel, text="Elija el puerto «SIMULADOR», pulse Conectar\ny luego ▶ INICIAR.",
                     justify="left").pack(padx=12, pady=(10, 6), anchor="w")
        self.sim_controles = {}
        self._sim_arrastrando = None
        for clave, texto, minimo, maximo, inicial, formato in CONTROLES:
            etiqueta = ctk.CTkLabel(panel, text=f"{texto}: {formato.format(inicial)}", anchor="w")
            etiqueta.pack(fill="x", padx=12, pady=(4, 0))
            barra = ctk.CTkSlider(panel, from_=minimo, to=maximo, width=270)
            barra.set(inicial)
            barra.pack(padx=12)
            barra.bind("<ButtonPress-1>", lambda _ev, k=clave: setattr(self, "_sim_arrastrando", k))
            barra.bind("<ButtonRelease-1>", lambda _ev, k=clave: self._sim_enviar_control(k))
            self.sim_controles[clave] = (barra, etiqueta, texto, formato)
        for texto, comando in (("Condiciones aleatorias (recalibra)", self._sim_aleatorio),
                               ("Posición aleatoria", lambda: self._sim_orden("SIM:POSICION")),
                               ("Empujar la pelota", lambda: self._sim_orden("SIM:EMPUJON"))):
            ctk.CTkButton(panel, text=texto, command=comando).pack(fill="x", padx=12, pady=(10, 0))
        self.sim_lectura = ctk.CTkLabel(panel, text="", justify="left", anchor="w", font=ctk.CTkFont("Consolas", 12))
        self.sim_lectura.pack(fill="x", padx=12, pady=12)
        self.sim_estado = None
        self._sim_fase = 0.0
        self.lienzo.bind("<Configure>", lambda _ev: self._sim_dibujar())

    # ---- órdenes -------------------------------------------------------------
    def _sim_orden(self, orden):
        if not isinstance(self.conexion, ConexionSimulada):
            self._info("Conecte primero el puerto SIMULADOR.", error=True)
            return
        self.enviar(orden)

    def _sim_aleatorio(self):
        controlando = self.sesion.estado in ("CONTROL", "CAL_REPOSO", "CAL_RAMPA")
        self._sim_orden("SIM:ALEATORIO")
        if controlando:   # el PWM calibrado ya no vale con otra pelota u otro tubo
            self.enviar("START")

    def _sim_enviar_control(self, clave):
        self._sim_arrastrando = None
        barra, etiqueta, texto, formato = self.sim_controles[clave]
        valor = round(barra.get(), 0 if formato == "{:.0f}" else 2)
        etiqueta.configure(text=f"{texto}: {formato.format(valor)}")
        self._sim_orden(f"SIM:{clave}={valor:g}")

    def _sim_geometria(self):
        ancho, alto = max(self.lienzo.winfo_width(), 400), max(self.lienzo.winfo_height(), 500)
        y_fondo, y_sensor = alto - 90, 50
        return ancho / 2, y_fondo, y_sensor, (y_fondo - y_sensor) / D0

    def _sim_clic(self, evento):
        """Clic en el tubo: coloca la pelota a esa altura."""
        _, y_fondo, _, px_cm = self._sim_geometria()
        h = (y_fondo - evento.y) / px_cm
        if 0 <= h <= 29.5:
            self._sim_orden(f"SIM:ALTURA={h:.1f}")

    # ---- estado y dibujo -----------------------------------------------------
    def _sim_recibir(self, texto):
        campos = texto.split(",")[1:]
        if len(campos) != 15:
            return
        nombres = ("h", "v", "pwm", "TEMP", "PELOTA", "MASA", "TUBO", "pwm_flot", "VEL",
                   "x", "angulo", "tocando", "ESFERA", "ROCE", "CAPAS")
        self.sim_estado = dict(zip(nombres, map(float, campos)))

    def _sim_actualizar(self):
        if self.tabs.get() != P_SIM or self.sim_estado is None:
            return
        s = self.sim_estado
        for clave, (barra, etiqueta, texto, formato) in self.sim_controles.items():
            if clave != self._sim_arrastrando and abs(barra.get() - s[clave]) > 0.02:
                barra.set(s[clave])
                etiqueta.configure(text=f"{texto}: {formato.format(s[clave])}")
        flota = f"{s['pwm_flot']:.0f}" + ("  ¡no puede levantarla!" if s["pwm_flot"] > 1023 else "")
        base, u_n = self.sesion.pwm_eq, self.sesion.u_n
        aviso = ""
        if self.sesion.estado == "CONTROL" and base and u_n and abs(s["pwm_flot"] - base) > u_n:
            aviso = "\n\nLas condiciones cambiaron demasiado:\npulse INICIAR para recalibrar."
        self.sim_lectura.configure(text=f"altura real   {s['h']:6.2f} cm\nvelocidad     {s['v']:6.1f} cm/s\n"
                                        f"PWM           {s['pwm']:6.0f}\nPWM p/ flotar {flota}{aviso}")
        self._sim_dibujar()

    def _sim_dibujar(self):
        c = self.lienzo
        c.delete("all")
        s = self.sim_estado or {"h": 0.0, "pwm": 0.0, "TUBO": 5.0, "PELOTA": 4.0, "TEMP": 25.0}
        x, y_fondo, y_sensor, px_cm = self._sim_geometria()
        medio = s["TUBO"] * px_cm / 2      # misma escala que la regla
        radio = s["PELOTA"] * px_cm / 2

        # tubo, regla y sensor
        c.create_rectangle(x - medio, y_sensor, x + medio, y_fondo, fill="#eef6fc", outline="#4b5563", width=2)
        for cm in range(0, 31, 5):
            y = y_fondo - cm * px_cm
            c.create_line(x - medio - 8, y, x - medio, y, fill="#4b5563")
            c.create_text(x - medio - 12, y, text=f"{cm} cm", anchor="e", fill="#374151")
        c.create_rectangle(x - medio - 6, y_sensor - 22, x + medio + 6, y_sensor, fill="#1d4ed8", outline="")
        c.create_text(x, y_sensor - 11, text="HC-SR04", fill="#ffffff")

        # aire: flechas que suben más rápido cuanto mayor es el PWM
        self._sim_fase = (self._sim_fase + s["pwm"] / 1023 * 18) % 60
        if s["pwm"] > 100:
            for dx in (-medio * 0.75, 0, medio * 0.75):
                y = y_fondo - self._sim_fase
                while y > y_sensor + 20:
                    c.create_line(x + dx, y, x + dx, y - 16, fill="#7dd3fc", arrow="last", width=2)
                    y -= 60

        # referencia
        sp = self.sesion.sp if self.sesion.sp is not None else 10.0
        y_sp = y_fondo - sp * px_cm
        c.create_line(x - medio - 4, y_sp, x + medio + 40, y_sp, dash=(6, 4), fill="#b91c1c", width=2)
        c.create_text(x + medio + 44, y_sp, text=f"ref {sp:g} cm", anchor="w", fill="#b91c1c")

        # pelota (su borde inferior está a la altura h)
        base = y_fondo - s["h"] * px_cm
        # contorno deformado (exagerado 4 veces para que se vea) que gira con la pelota
        xb = x + s.get("x", 0.0) * px_cm
        yc, giro = base - radio, s.get("angulo", 0.0)
        e = 4 * s.get("ESFERA", 0.0) / 100
        puntos = []
        for k in range(36):
            a = math.radians(10 * k)
            r = radio * (1 + e * math.cos(2 * (a - giro)))
            puntos += [xb + r * math.cos(a), yc + r * math.sin(a)]
        roza = bool(s.get("tocando", 0))
        c.create_polygon(puntos, smooth=True, fill="#f59e0b", outline="#dc2626" if roza else "#92400e",
                         width=4 if roza else 2)
        c.create_line(xb, yc, xb + radio * 0.7 * math.cos(giro), yc + radio * 0.7 * math.sin(giro),
                      fill="#92400e", width=3)
        if roza:
            c.create_text(x + medio + 12, yc, text="¡roza el tubo!", anchor="w", fill="#dc2626")

        # ventilador
        yv = y_fondo + 40
        c.create_rectangle(x - medio - 14, y_fondo, x + medio + 14, y_fondo + 78, fill="#e5e7eb", outline="#4b5563")
        for k in range(4):
            a = math.radians(self._sim_fase * 6 + 90 * k)
            c.create_line(x, yv, x + math.cos(a) * medio, yv + math.sin(a) * 30, width=7, fill="#374151",
                          capstyle="round")
        c.create_oval(x - 8, yv - 8, x + 8, yv + 8, fill="#111827")
        c.create_text(12, 14, anchor="nw", fill="#111827",
                      text=f"{s['TEMP']:.0f} °C\npelota Ø {s['PELOTA']:.2f} cm\ntubo Ø {s['TUBO']:.2f} cm")
        if self.sim_estado is None:
            c.create_text(x, (y_fondo + y_sensor) / 2, text="Sin conexión con el simulador", fill="#6b7280")
