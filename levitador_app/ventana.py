"""Ventana principal: panel, redibujo, conexión y comandos."""

from __future__ import annotations

import os
import customtkinter as ctk
import math
import matplotlib
import queue
import serial
import time
import tkinter as tk
from collections import deque
from datetime import datetime
from matplotlib.backends.backend_tkagg import FigureCanvasTkAgg
from matplotlib.figure import Figure
from serial.tools import list_ports
from .conexion import (BAUDIOS, ConexionSerie, RegistroSesion)
from .estilo import (CARPETA_SESIONES, COLOR_FLAG, COLOR_METODO, DESCRIPCION_ESTADO, ESPERA_ESTADO_MS, ESTILO_MPL, FONDO_FIGURA, GRIS, GRIS_CLARO, MAX_LINEAS_MONITOR, MAX_LINEAS_POR_TICK, PERIODO_COLA_MS, PERIODO_PANEL_S, PERIODO_REDIBUJO_MS, PESTANAS, P_COMP, P_DIF, P_MON, P_PWM, P_RESP, ROJO, ROJO_OSCURO, ROJO_TEXTO, TAM_FIGURA, TEXTO_AYUDA_INICIAR, TINTA, TIPOS_DE_DATOS, VERDE, VERDE_OSCURO, _fmt)
from .exportar import (Exportar)
from .protocolo import (METODOS, NOMBRE_METODO)
from .sesion import (RANGOS_GANANCIAS, Sesion)
from .vista_comparar import (VistaComparar)
from .vista_difusa import (VistaDifusa)
from .vista_monitor import (VistaMonitor)
from .vista_pwm import (VistaPWM)
from .vista_respuesta import (VistaRespuesta)

from .simulado import (OPCION_SIMULADOR, PUERTO_SIMULADOR, ConexionSimulada)
from .vista_simulador import VistaSimulador

GRUPOS_METODOS = (   # (grupo, ((texto, método, activación),))
    ("Difusos", (("Fuzzy-Derivada (centroide)", "CENTROIDE", None), ("Resp. media máximo", "MEDIA_MAXIMOS", None),
                 ("Centro suma", "CENTRO_SUMAS", None))),
    ("Redes neuronales", (("Red neuronal sigmoide", "NEURONAL", "SIGMOIDE"),
                          ("Red neuronal tangente hiperbólica", "NEURONAL", "TANH"),
                          ("Red neuronal ReLU", "NEURONAL", "RELU"))),
    ("Otros", (("Aprendizaje por refuerzo (PPO)", "REFUERZO", None), ("Híbrido (atención)", "HIBRIDO", None))),
)
OPCIONES_METODO = tuple(o for _grupo, opciones in GRUPOS_METODOS for o in opciones)


class App(VistaSimulador, VistaRespuesta, VistaComparar, VistaPWM, VistaDifusa, VistaMonitor, Exportar, ctk.CTk):
    def __init__(self, carpeta_registro=None, oculta=False):
        ctk.set_appearance_mode("dark")
        ctk.set_default_color_theme("blue")
        super().__init__()
        if oculta:
            self.withdraw()
        matplotlib.rcParams.update(ESTILO_MPL)
        self.title("Levitador neumático — difuso, red neuronal, refuerzo e híbrido")
        self.geometry("1460x900")
        self.minsize(1150, 720)

        self.sesion = Sesion()
        self.cola = queue.Queue()
        self.conexion = None
        self.ident_conexion = 0
        self.registro = RegistroSesion(carpeta_registro or CARPETA_SESIONES)
        self.monitor_todas = deque(maxlen=MAX_LINEAS_MONITOR)
        self.monitor_eventos = deque(maxlen=MAX_LINEAS_MONITOR)
        self.corrida_vista = None  # None = seguir la última corrida
        self.figuras, self.canvases = {}, {}
        self._sucio = dict.fromkeys(PESTANAS, True)
        self._textos_panel = {}
        self._panel_pendiente = True
        self._t_panel = 0.0
        self._id_estado_inicial = None
        self._fallo_registro_avisado = False

        self.f_titulo = ctk.CTkFont(size=14, weight="bold")
        self.f_grande = ctk.CTkFont(size=17, weight="bold")
        self.f_valor = ctk.CTkFont(size=13, weight="bold")
        self.f_chica = ctk.CTkFont(size=11)

        self.grid_columnconfigure(1, weight=1)
        self.grid_rowconfigure(0, weight=1)
        self._construir_panel()
        self._construir_pestanas()
        self.lbl_info = ctk.CTkLabel(self, text="", anchor="w", text_color=GRIS_CLARO)
        self.lbl_info.grid(row=1, column=0, columnspan=2, sticky="ew", padx=12, pady=(0, 6))

        self.refrescar_puertos()
        self._actualizar_panel()
        self.protocol("WM_DELETE_WINDOW", self.cerrar)
        self._id_cola = self.after(PERIODO_COLA_MS, self._tick_cola)
        self._id_redibujo = self.after(PERIODO_REDIBUJO_MS, self._tick_redibujo)

    # ------------------------------------------------------------------ panel izquierdo
    def _seccion(self, titulo):
        marco = ctk.CTkFrame(self.panel)
        marco.pack(fill="x", padx=4, pady=(0, 8))
        ctk.CTkLabel(marco, text=titulo, font=self.f_titulo, anchor="w").pack(fill="x", padx=10, pady=(6, 2))
        return marco

    @staticmethod
    def _fila(padre):
        fila = ctk.CTkFrame(padre, fg_color="transparent")
        fila.pack(fill="x", padx=10, pady=3)
        return fila

    @staticmethod
    def _boton(padre, texto, comando, ancho=70, **opciones):
        boton = ctk.CTkButton(padre, text=texto, command=comando, width=ancho, height=28, **opciones)
        boton.pack(side="left", padx=(0, 6))
        return boton

    @staticmethod
    def _entrada(padre, ancho, texto_inicial=""):
        entrada = ctk.CTkEntry(padre, width=ancho)
        entrada.insert(0, texto_inicial)
        entrada.pack(side="left", padx=(0, 6))
        return entrada

    def _construir_panel(self):
        self.panel = ctk.CTkScrollableFrame(self, width=330)
        self.panel.grid(row=0, column=0, sticky="nsw", padx=(8, 4), pady=8)

        sec = self._seccion("Conexión")
        fila = self._fila(sec)
        self.combo_puerto = ctk.CTkComboBox(fila, values=[""], width=240)
        self.combo_puerto.pack(side="left", padx=(0, 6))
        self._boton(fila, "⟳", self.refrescar_puertos, ancho=34)
        fila = self._fila(sec)
        self.btn_conectar = self._boton(fila, "Conectar", self._alternar_conexion, ancho=120)
        self.lbl_conexion = ctk.CTkLabel(fila, text="● Desconectado", text_color=GRIS)
        self.lbl_conexion.pack(side="left", padx=6)

        sec = self._seccion("Control")
        self.var_metodo = tk.IntVar(value=-1)
        self.activacion = "TANH"
        n = 0
        for grupo, opciones in GRUPOS_METODOS:
            ctk.CTkLabel(sec, text=grupo, anchor="w", text_color=GRIS, font=self.f_chica).pack(
                fill="x", padx=10, pady=(4, 0))
            for texto, _met, _act in opciones:
                ctk.CTkRadioButton(sec, text=texto, variable=self.var_metodo, value=n,
                                   command=self._al_elegir_metodo).pack(anchor="w", padx=18, pady=2)
                n += 1
        fila = self._fila(sec)
        ctk.CTkLabel(fila, text="Setpoint (cm)").pack(side="left", padx=(0, 6))
        self.ent_sp = self._entrada(fila, 64, "10")
        self.ent_sp.bind("<Return>", lambda _evento: self._enviar_sp())
        self._boton(fila, "Set", self._enviar_sp, ancho=50)
        fila = self._fila(sec)
        for valor in (5, 10, 15, 20):
            self._boton(fila, str(valor), lambda v=valor: self._enviar_sp(v), ancho=46)
        self.btn_iniciar = ctk.CTkButton(sec, text="▶  INICIAR", height=46, font=self.f_grande,
                                         fg_color=VERDE, hover_color=VERDE_OSCURO, command=self._iniciar)
        self.btn_iniciar.pack(fill="x", padx=10, pady=(8, 4))
        ctk.CTkButton(sec, text="■  DETENER", height=46, font=self.f_grande, fg_color=ROJO,
                      hover_color=ROJO_OSCURO, command=lambda: self.enviar("STOP")).pack(fill="x", padx=10, pady=4)
        ctk.CTkLabel(sec, text=TEXTO_AYUDA_INICIAR, wraplength=300, justify="left", anchor="w",
                     text_color=GRIS, font=self.f_chica).pack(fill="x", padx=10, pady=(2, 8))

        sec = self._seccion("Estado")
        self.banner = ctk.CTkLabel(sec, text="", fg_color="#8b1e1e", text_color="white", corner_radius=6,
                                   wraplength=290, justify="left", anchor="w")
        self.marco_valores = ctk.CTkFrame(sec, fg_color="transparent")
        self.marco_valores.pack(fill="x", padx=10)
        self.valores = {}
        filas = (("estado", "Estado"), ("metodo", "Método"), ("sp", "Setpoint"), ("h", "Altura"),
                 ("pwm", "PWM"), ("flag", "Sensor"), ("d0", "d0 (fondo)"), ("h_util", "Altura útil"),
                 ("pwm_desp", "PWM despegue"), ("pwm_eq", "PWM equilibrio"), ("u_n", "U_N"))
        for r, (clave, texto) in enumerate(filas):
            ctk.CTkLabel(self.marco_valores, text=texto, text_color=GRIS, anchor="w").grid(
                row=r, column=0, sticky="w")
            etiqueta = ctk.CTkLabel(self.marco_valores, text="—", anchor="w", font=self.f_valor)
            etiqueta.grid(row=r, column=1, sticky="w", padx=(12, 0))
            self.valores[clave] = etiqueta
        ctk.CTkButton(sec, text="Pedir estado (ESTADO)", height=26, command=lambda: self.enviar("ESTADO")).pack(
            fill="x", padx=10, pady=(4, 10))

        sec = self._seccion("Ganancias")
        marco = ctk.CTkFrame(sec, fg_color="transparent")
        marco.pack(fill="x", padx=10)
        self.ent_gan = {}
        for r, (clave, texto) in enumerate((("E_N", "E_N (cm)"), ("DE_N", "DE_N (cm/s)"),
                                            ("U_FRAC", "U_FRAC"), ("KI", "KI (PWM/cm·s)"))):
            ctk.CTkLabel(marco, text=texto, anchor="w").grid(row=r, column=0, sticky="w", pady=2)
            entrada = ctk.CTkEntry(marco, width=90)
            entrada.grid(row=r, column=1, sticky="w", padx=(12, 0), pady=2)
            self.ent_gan[clave] = entrada
        fila = self._fila(sec)
        self._boton(fila, "Aplicar", self._aplicar_ganancias, ancho=90)
        self._boton(fila, "Leer", lambda: self.enviar("GAN"), ancho=70)
        self._llenar_ganancias()

        sec = self._seccion("Manual")
        fila = self._fila(sec)
        ctk.CTkLabel(fila, text="PWM").pack(side="left", padx=(0, 6))
        self.ent_pwm = self._entrada(fila, 64, "0")
        self.ent_pwm.bind("<Return>", lambda _evento: self._enviar_pwm())
        self._boton(fila, "Enviar", self._enviar_pwm, ancho=64)
        self._boton(fila, "Medir", lambda: self.enviar("MEDIR"), ancho=64)
        fila = self._fila(sec)
        self._boton(fila, "Barrido ▲", lambda: self.enviar("BARRIDO:SUBE"), ancho=110)
        self._boton(fila, "Barrido ▼", lambda: self.enviar("BARRIDO:BAJA"), ancho=110)
        fila = self._fila(sec)
        ctk.CTkLabel(fila, text="Espera (ms)").pack(side="left", padx=(0, 6))
        self.ent_espera = self._entrada(fila, 70, "300")
        self._boton(fila, "Fijar", self._fijar_espera, ancho=60)

        sec = self._seccion("Pines")
        fila = self._fila(sec)
        self.ent_pines = []
        for texto, inicial in (("TRIG", "27"), ("ECHO", "26"), ("FAN", "25")):
            ctk.CTkLabel(fila, text=texto, font=self.f_chica).pack(side="left", padx=(0, 3))
            self.ent_pines.append(self._entrada(fila, 38, inicial))
        self._boton(fila, "Aplicar", self._aplicar_pines, ancho=64)

    # ------------------------------------------------------------------ pestañas
    def _construir_pestanas(self):
        self.tabs = ctk.CTkTabview(self, command=self._al_cambiar_pestana)
        self.tabs.grid(row=0, column=1, sticky="nsew", padx=(4, 8), pady=(0, 4))
        for nombre in PESTANAS:
            self.tabs.add(nombre)

        barra = self._barra(P_RESP)
        self._boton(barra, "◀", lambda: self._ver_corrida(-1), ancho=34)
        self.lbl_vista = ctk.CTkLabel(barra, text="Sin corridas", width=170)
        self.lbl_vista.pack(side="left", padx=(0, 6))
        self._boton(barra, "▶", lambda: self._ver_corrida(1), ancho=34)
        self._boton(barra, "Nueva corrida", self._nueva_corrida, ancho=120)
        self._botones_exportar(barra, P_RESP, con_csv=True)
        self._preparar_respuesta(self._figura(P_RESP))

        barra = self._barra(P_COMP)
        self._botones_exportar(barra, P_COMP, con_csv=True)
        self._preparar_comparar(self._figura(P_COMP))

        barra = self._barra(P_PWM)
        self._boton(barra, "Nueva corrida", self._nueva_curva, ancho=120)
        self._botones_exportar(barra, P_PWM, con_csv=True)
        self._preparar_pwm(self._figura(P_PWM))

        barra = self._barra(P_DIF)
        ctk.CTkLabel(barra, text="Probar e (cm)").pack(side="left", padx=(0, 4))
        self.ent_test_e = self._entrada(barra, 60, "5")
        ctk.CTkLabel(barra, text="de (cm/s)").pack(side="left", padx=(0, 4))
        self.ent_test_de = self._entrada(barra, 60, "0")
        self._boton(barra, "Probar (TEST)", self._probar, ancho=110)
        self._botones_exportar(barra, P_DIF, con_csv=False)
        self._preparar_difusa(self._figura(P_DIF))

        self._construir_monitor()
        self._construir_simulador()

    def _barra(self, pestana):
        barra = ctk.CTkFrame(self.tabs.tab(pestana), fg_color="transparent")
        barra.pack(fill="x", pady=(0, 4))
        return barra

    def _botones_exportar(self, barra, pestana, con_csv):
        self._boton(barra, "Guardar PNG", lambda: self._guardar_png(pestana), ancho=110)
        if con_csv:
            self._boton(barra, "Guardar CSV", lambda: self._guardar_csv(pestana), ancho=110)
        self._boton(barra, "Imprimir", lambda: self.imprimir(pestana), ancho=90)

    def _figura(self, pestana):
        figura = Figure(figsize=TAM_FIGURA, dpi=100)
        canvas = FigureCanvasTkAgg(figura, master=self.tabs.tab(pestana))
        canvas.get_tk_widget().configure(background=FONDO_FIGURA, highlightthickness=0)
        canvas.get_tk_widget().pack(fill="both", expand=True)
        self.figuras[pestana] = figura
        self.canvases[pestana] = canvas
        return figura

    def _construir_monitor(self):
        marco = self.tabs.tab(P_MON)
        barra = ctk.CTkFrame(marco, fg_color="transparent")
        barra.pack(fill="x", pady=(0, 4))
        self.var_autodesplazar = tk.BooleanVar(value=True)
        self.var_solo_eventos = tk.BooleanVar(value=False)
        ctk.CTkCheckBox(barra, text="Actualizar y desplazar al final", variable=self.var_autodesplazar,
                        command=lambda: self._marcar(P_MON)).pack(side="left", padx=(0, 16))
        ctk.CTkCheckBox(barra, text="Solo eventos (ocultar D/C/B/M)", variable=self.var_solo_eventos,
                        command=lambda: self._marcar(P_MON)).pack(side="left", padx=(0, 16))
        self._boton(barra, "Limpiar", self._limpiar_monitor, ancho=80)
        self.txt_monitor = ctk.CTkTextbox(marco, font=ctk.CTkFont(family="Consolas", size=12), wrap="none")
        self.txt_monitor.pack(fill="both", expand=True)
        self.txt_monitor.configure(state="disabled")
        fila = ctk.CTkFrame(marco, fg_color="transparent")
        fila.pack(fill="x", pady=(6, 0))
        self.ent_comando = ctk.CTkEntry(fila, placeholder_text="Comando (p. ej. TEST:5,0 · GAN · ESTADO)")
        self.ent_comando.pack(side="left", fill="x", expand=True, padx=(0, 6))
        self.ent_comando.bind("<Return>", lambda _evento: self._enviar_comando_manual())
        self._boton(fila, "Enviar", self._enviar_comando_manual, ancho=90)

    # ------------------------------------------------------------------ redibujo
    def _marcar(self, *pestanas):
        for pestana in pestanas:
            self._sucio[pestana] = True

    def _actualizar_artistas(self, pestana):
        """Pone los datos actuales en los artistas existentes de la pestaña (sin recrear la figura)."""
        dibujantes = {P_RESP: self._dibujar_respuesta, P_COMP: self._dibujar_comparar, P_PWM: self._dibujar_pwm,
                      P_DIF: self._dibujar_difusa, P_MON: self._dibujar_monitor}
        dibujantes[pestana]()

    def redibujar(self, pestana):
        self._actualizar_artistas(pestana)
        self._sucio[pestana] = False
        if pestana in self.canvases:
            self.canvases[pestana].draw()  # síncrono: así el tick mide lo que de verdad cuesta

    def redibujar_visible(self):
        visible = self.tabs.get()
        if self._sucio.get(visible):
            self.redibujar(visible)

    def _tick_redibujo(self):
        inicio = time.perf_counter()
        self.redibujar_visible()
        costo_ms = 1000.0 * (time.perf_counter() - inicio)
        # Como máximo 2 redibujos por segundo y, si dibujar es caro (figura grande o corrida larga),
        # se espera el doble de lo que costó: la interfaz nunca pasa más de 1/3 del tiempo dibujando.
        self._id_redibujo = self.after(max(PERIODO_REDIBUJO_MS, int(2 * costo_ms)), self._tick_redibujo)

    def _al_cambiar_pestana(self):
        self.after_idle(self.redibujar_visible)

    # ------------------------------------------------------------------ recepción
    def _tick_cola(self):
        self.vaciar_cola()
        self._id_cola = self.after(PERIODO_COLA_MS, self._tick_cola)

    def vaciar_cola(self):
        """Procesa lo que dejó el hilo lector (como mucho MAX_LINEAS_POR_TICK por llamada)."""
        for _ in range(MAX_LINEAS_POR_TICK):
            try:
                ident, tipo, hora, dato = self.cola.get_nowait()
            except queue.Empty:
                break
            if tipo == "linea":
                self._recibir_linea(hora, dato)
            elif tipo == "sim":
                if ident == self.ident_conexion:
                    self._sim_recibir(dato)
            elif ident == self.ident_conexion and self.conexion is not None:
                self._perdida_conexion(dato)  # un aviso de una conexión vieja ya no importa
        self.registro.vaciar()
        if self.registro.fallo and not self._fallo_registro_avisado:
            self._fallo_registro_avisado = True
            self._info(f"No se pudo escribir el registro de sesión: {self.registro.fallo}", error=True)
        self._aplicar_cambios()
        self._sim_actualizar()

    def _recibir_linea(self, hora, texto):
        self.registro.escribir(hora, texto)
        objeto = self.sesion.procesar(texto)
        if objeto is None:
            self._anotar_monitor(hora, f"{texto}    ← línea no válida (ignorada)", es_evento=True)
        else:
            self._anotar_monitor(hora, texto, es_evento=not texto.startswith(TIPOS_DE_DATOS))

    def _aplicar_cambios(self):
        cambios = self.sesion.tomar_cambios()
        destino = {"respuesta": P_RESP, "comparar": P_COMP, "pwm": P_PWM, "difusa": P_DIF}
        self._marcar(*(destino[c] for c in cambios if c in destino))
        if "error" in cambios:
            self._mostrar_banner(self.sesion.ultimo_error[1])
        if "ganancias" in cambios:
            self._llenar_ganancias()
        if "pines" in cambios and self.sesion.pines:
            for entrada, valor in zip(self.ent_pines, self.sesion.pines):
                self._poner_entrada(entrada, str(valor))
        if "espera" in cambios and self.sesion.espera_ms is not None:
            self._poner_entrada(self.ent_espera, str(self.sesion.espera_ms))
        if cambios & {"panel", "pwm", "difusa", "ganancias"}:
            self._panel_pendiente = True
        ahora = time.monotonic()
        if self._panel_pendiente and ahora - self._t_panel >= PERIODO_PANEL_S:
            self._actualizar_panel()
            self._t_panel = ahora

    def _tiene_foco(self, widget):
        try:
            foco = self.focus_get()
        except KeyError:  # el foco está en un menú desplegable que tkinter no conoce
            return False
        return foco is not None and (str(foco) == str(widget) or str(foco).startswith(str(widget) + "."))

    def _poner_entrada(self, entrada, texto):
        if self._tiene_foco(entrada):  # no pisar lo que el usuario está escribiendo
            return
        entrada.delete(0, "end")
        entrada.insert(0, texto)

    def _llenar_ganancias(self):
        for clave, entrada in self.ent_gan.items():
            self._poner_entrada(entrada, f"{self.sesion.ganancias[clave]:g}")

    def _poner(self, clave, texto, color=None):
        if self._textos_panel.get(clave) != (texto, color):
            self._textos_panel[clave] = (texto, color)
            self.valores[clave].configure(text=texto, text_color=color or GRIS_CLARO)

    def _actualizar_panel(self):
        s = self.sesion
        self._panel_pendiente = False
        self._poner("estado", f"{DESCRIPCION_ESTADO[s.estado]} ({s.estado})" if s.estado else "—")
        self._poner("metodo", NOMBRE_METODO.get(s.metodo, "—"), COLOR_METODO.get(s.metodo))
        self._poner("sp", _fmt(s.sp, ".2f", " cm"))
        self._poner("h", _fmt(s.h, ".2f", " cm"))
        self._poner("pwm", _fmt(s.pwm, "d"))
        self._poner("flag", s.flag or "—", COLOR_FLAG.get(s.flag))
        self._poner("d0", _fmt(s.d0, ".2f", " cm"))
        self._poner("h_util", _fmt(s.h_max, ".2f", " cm"))
        self._poner("pwm_desp", _fmt(s.pwm_desp, "d"))
        self._poner("pwm_eq", _fmt(s.pwm_eq, ".0f"))
        self._poner("u_n", _fmt(s.u_n, "d"))
        if s.metodo in METODOS:
            self._marcar_metodo(s.metodo)

    def _mostrar_banner(self, texto):
        self.banner.configure(text=f"⚠ {texto}")
        self.banner.pack(fill="x", padx=10, pady=(0, 6), before=self.marco_valores)

    def _ocultar_banner(self):
        self.banner.pack_forget()

    def _info(self, texto, error=False):
        self.lbl_info.configure(text=f"{datetime.now():%H:%M:%S}  {texto}",
                                text_color=ROJO_TEXTO if error else GRIS_CLARO)

    # ------------------------------------------------------------------ conexión
    def refrescar_puertos(self):
        try:
            puertos = sorted(list_ports.comports(), key=lambda p: p.device)
        except OSError:
            puertos = []
        opciones = [f"{p.device} — {p.description}" if p.description and p.description != "n/a" else p.device
                    for p in puertos]
        opciones.append(OPCION_SIMULADOR)
        actual = self.combo_puerto.get()
        self.combo_puerto.configure(values=opciones or [""])
        if actual not in opciones:
            preferido = next((o for o in opciones if o.split(" — ")[0] == "COM14"), None)
            self.combo_puerto.set(preferido or (opciones[0] if opciones else ""))

    def _alternar_conexion(self):
        if self.conexion is None:
            self.conectar()
        else:
            self.desconectar()
            self._info("Desconectado.")

    def conectar(self):
        puerto = self.combo_puerto.get().split(" — ")[0].strip()
        if not puerto:
            self._info("No hay puerto elegido: conecte el ESP32 y pulse ⟳.", error=True)
            return
        try:
            if puerto == PUERTO_SIMULADOR:
                conexion = ConexionSimulada(self.cola, self.ident_conexion + 1)
            else:
                conexion = ConexionSerie(puerto, self.cola, self.ident_conexion + 1)
        except (serial.SerialException, OSError, ValueError) as exc:
            self._info(f"No se pudo abrir {puerto}: {exc}", error=True)
            return
        self.ident_conexion += 1
        self.conexion = conexion
        if puerto == PUERTO_SIMULADOR:   # lo simulado no se mezcla con las sesiones reales
            self.registro.cerrar()
            self._registro_real = self.registro
            self.registro = RegistroSesion(os.path.join(os.path.dirname(self._registro_real.carpeta), "simulaciones"))
        self.btn_conectar.configure(text="Desconectar")
        self.lbl_conexion.configure(text=f"● Conectado ({puerto})", text_color="#2ecc71")
        self._info(f"Conectado a {puerto} a {BAUDIOS} baudios.")
        self._id_estado_inicial = self.after(ESPERA_ESTADO_MS, self._pedir_estado_inicial)

    def _pedir_estado_inicial(self):
        # Lo único que la app envía sin que el usuario lo pida: sincroniza estado, ganancias y pines.
        self._id_estado_inicial = None
        if self.conexion is not None:
            self.enviar("ESTADO")

    def desconectar(self):
        if self._id_estado_inicial is not None:
            self.after_cancel(self._id_estado_inicial)
            self._id_estado_inicial = None
        if self.conexion is not None:
            self.conexion.cerrar()
            self.conexion = None
        if getattr(self, "_registro_real", None) is not None:
            self.registro.cerrar()
            self.registro = RegistroSesion(self._registro_real.carpeta)
            self._registro_real = None
        self.sim_estado = None
        self.sesion.conexion_terminada()
        self._aplicar_cambios()
        self.btn_conectar.configure(text="Conectar")
        self.lbl_conexion.configure(text="● Desconectado", text_color=GRIS)

    def _perdida_conexion(self, motivo):
        puerto = self.conexion.puerto if self.conexion is not None else "el puerto"
        self.desconectar()
        self.lbl_conexion.configure(text="● Conexión perdida", text_color=ROJO_TEXTO)
        texto = f"Se perdió la conexión con {puerto}: {motivo}"
        self._mostrar_banner(texto)
        self._info(texto, error=True)

    def enviar(self, comando):
        if self.conexion is None:
            self._info(f"Sin conexión: no se envió «{comando}».", error=True)
            return False
        try:
            self.conexion.escribir(comando)
        except (serial.SerialException, OSError) as exc:
            self._perdida_conexion(str(exc))
            return False
        hora = datetime.now()
        self.registro.escribir(hora, f"> {comando}")
        self._anotar_monitor(hora, f"> {comando}", es_evento=True)
        return True

    # ------------------------------------------------------------------ comandos del usuario
    def _leer_numero(self, entrada, nombre, minimo, maximo, entero=False):
        texto = entrada.get().strip().replace(",", ".")
        try:
            valor = int(texto) if entero else float(texto)
        except ValueError:
            valor = None
        if valor is None or not math.isfinite(valor) or not minimo <= valor <= maximo:
            self._info(f"{nombre}: escriba un número entre {minimo:g} y {maximo:g}.", error=True)
            return None
        return valor

    def _al_elegir_metodo(self):
        _texto, metodo, activacion = OPCIONES_METODO[self.var_metodo.get()]
        if activacion and self.enviar(f"ACT:{activacion}"):
            self.activacion = activacion
        if not self.enviar(f"MET:{METODOS.index(metodo)}"):
            self._marcar_metodo(self.sesion.metodo)

    def _marcar_metodo(self, metodo):
        """Marca en la lista el método que informa el ESP32 (no envía nada)."""
        activacion = self.activacion if metodo == "NEURONAL" else None
        n = next((k for k, (_t, m, a) in enumerate(OPCIONES_METODO) if m == metodo and a == activacion), -1)
        if self.var_metodo.get() != n:
            self.var_metodo.set(n)

    def _enviar_sp(self, valor=None):
        if valor is None:
            valor = self._leer_numero(self.ent_sp, "Setpoint", 0.0, 100.0)
            if valor is None:
                return
        else:
            self._poner_entrada(self.ent_sp, str(valor))
        self.enviar(f"SP:{valor:g}")  # el ESP32 valida el rango real y responde EV,SP o EV,ERROR

    def _iniciar(self):
        if self.enviar("START"):
            self._ocultar_banner()

    def _aplicar_ganancias(self):
        valores = []
        for clave, entrada in self.ent_gan.items():
            valor = self._leer_numero(entrada, clave, *RANGOS_GANANCIAS[clave])
            if valor is None:
                return
            valores.append(f"{valor:g}")
        self.enviar("GAN:" + ",".join(valores))

    def _enviar_pwm(self):
        valor = self._leer_numero(self.ent_pwm, "PWM", 0, 1023, entero=True)
        if valor is not None:
            self.enviar(f"PWM:{valor}")

    def _fijar_espera(self):
        valor = self._leer_numero(self.ent_espera, "Espera", 120, 5000, entero=True)
        if valor is not None:
            self.enviar(f"ESPERA:{valor}")

    def _aplicar_pines(self):
        pines = []
        for entrada, nombre in zip(self.ent_pines, ("TRIG", "ECHO", "FAN")):
            valor = self._leer_numero(entrada, nombre, 0, 39, entero=True)
            if valor is None:
                return
            pines.append(str(valor))
        self.enviar("PINES:" + ",".join(pines))

    def _probar(self):
        e = self._leer_numero(self.ent_test_e, "e", -1000.0, 1000.0)
        de = self._leer_numero(self.ent_test_de, "de", -10000.0, 10000.0)
        if e is not None and de is not None:
            self.enviar(f"TEST:{e:g},{de:g}")

    def _enviar_comando_manual(self):
        comando = self.ent_comando.get().strip()
        if comando and self.enviar(comando):
            self.ent_comando.delete(0, "end")

    # ------------------------------------------------------------------ cierre
    def cerrar(self):
        for id_after in (self._id_cola, self._id_redibujo):
            self.after_cancel(id_after)
        self.desconectar()
        self.registro.vaciar()
        self.registro.cerrar()
        self.destroy()


def main():
    App().mainloop()
