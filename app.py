"""
Levitador neumático — app de escritorio. Ejecutar:  python app.py

El código está en levitador_app/:
  difuso.py, protocolo.py, metricas.py, sesion.py, conexion.py   (sin interfaz)
  ventana.py, estilo.py, vista_*.py, exportar.py                  (interfaz)
Aquí se reexporta lo que usa pruebas/prueba_app_sin_hardware.py.
"""

from tkinter import messagebox
import serial
from matplotlib.colors import to_rgba

from levitador_app.ventana import (  # noqa: F401
    App,
    main,
)
from levitador_app.difuso import (  # noqa: F401
    ETIQUETAS_SALIDA,
    consecuente,
    inferir,
    pertenencias_entrada,
    pertenencias_fisicas,
)
from levitador_app.protocolo import (  # noqa: F401
    LineaD,
    LineaST,
    LineaT,
    parsear_linea,
)
from levitador_app.estilo import (  # noqa: F401
    PESTANAS,
    P_COMP,
    P_DIF,
    P_MON,
    P_PWM,
    P_RESP,
    TAM_FIGURA,
)
from levitador_app.sesion import (  # noqa: F401
    Sesion,
)
from levitador_app.metricas import (  # noqa: F401
    calcular_metricas,
    tabla_comparacion,
)

if __name__ == "__main__":
    main()
