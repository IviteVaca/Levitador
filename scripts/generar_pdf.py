"""
Reúne las gráficas en dos PDF, cada uno con Paquete 1 y Paquete 2.

    python scripts/generar_pdf.py
"""

import os

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.backends.backend_pdf import PdfPages
from PIL import Image

RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
RES = os.path.join(RAIZ, "resultados")
SALIDA = os.path.join(RES, "pdf")
SIM = os.path.join(RES, "simulacion", "aprendizajes_260s")
REAL = os.path.join(RES, "equipo_real", "redes_neuronales")

SIMULACION = [
    (f"Paquete {r}", f"SIMULACIÓN (no es el equipo real) — corrida {r}, 260 s\n"
                     "Aprendizaje por refuerzo, supervisado y no supervisado",
     [os.path.join(SIM, n.format(r)) for n in ("refuerzo_corrida{}_SIMULACION.png", "supervisado_corrida{}_SIMULACION.png",
                                              "no_supervisado_refuerzo_lineas_corrida{}_SIMULACION.png")])
    for r in (1, 2)
]
NOMBRES = ("1_Tangente_hiperbolica", "2_Sigmoide", "3_ReLU", "4_Comparacion_solapada")
EQUIPO = [
    ("Paquete 1", "Redes neuronales — equipo real, 30 s por activación\nAltura, error y PWM contra el tiempo",
     [os.path.join(REAL, f"{n}_30s.png") for n in NOMBRES]),
    ("Paquete 2", "Redes neuronales — equipo real\nLas mismas corridas del paquete 1, con otra presentación",
     [os.path.join(REAL, "version_2", f"{n}_v2.png") for n in NOMBRES]),
]


def crear(nombre, paquetes):
    ruta = os.path.join(SALIDA, nombre)
    with PdfPages(ruta) as pdf:
        for titulo, descripcion, imagenes in paquetes:
            portada = plt.figure(figsize=(11.7, 8.3))
            portada.text(0.5, 0.58, titulo, ha="center", fontsize=34, fontweight="bold")
            portada.text(0.5, 0.42, descripcion, ha="center", fontsize=15)
            pdf.savefig(portada)
            plt.close(portada)
            for archivo in imagenes:
                imagen = Image.open(archivo).convert("RGB")
                pagina = plt.figure(figsize=(11.7, 11.7 * imagen.height / imagen.width))
                eje = pagina.add_axes((0, 0, 1, 1))
                eje.imshow(imagen)
                eje.axis("off")
                pdf.savefig(pagina, dpi=200)
                plt.close(pagina)
        paginas = pdf.get_pagecount()
    print(f"{ruta}  ({paginas} páginas)")


if __name__ == "__main__":
    os.makedirs(SALIDA, exist_ok=True)
    crear("Aprendizajes_SIMULACION_paquetes_1_y_2.pdf", SIMULACION)
    crear("Redes_neuronales_EQUIPO_REAL_paquetes_1_y_2.pdf", EQUIPO)
