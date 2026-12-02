import serial
import time
import re
import csv
import os
from datetime import datetime

PORT = "COM14"
BAUD = 115200
TUBO = 37.0
PWM_MAX = 1023

print("=" * 60)
print("  AUDITORIA COMPLETA - ESP32 Pelota Flotante (10-bit)")
print(f"  {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
print("=" * 60)

print(f"\nConectando a {PORT}...")
ser = serial.Serial(PORT, BAUD, timeout=2)
time.sleep(2)

while ser.in_waiting:
    ser.read(ser.in_waiting)

# Configurar pines
print("Configurando pines: TRIG=4, ECHO=2...")
for cmd in [b"TRIG:4\n", b"ECHO:2\n"]:
    ser.write(cmd)
    time.sleep(0.5)
    while ser.in_waiting:
        ser.readline()

def leer_lineas(timeout_s=1.0):
    lines = []
    t0 = time.time()
    while time.time() - t0 < timeout_s:
        if ser.in_waiting:
            line = ser.readline().decode("utf-8", errors="ignore").strip()
            if line:
                lines.append(line)
            t0 = time.time()
        time.sleep(0.05)
    return lines

def medir(n=5):
    lecturas = []
    for _ in range(n):
        ser.write(b"m\n")
        time.sleep(0.3)
        for line in leer_lineas(0.3):
            m = re.search(r"Dist:\s*([\d.]+)", line)
            if m:
                lecturas.append(float(m.group(1)))
    if lecturas:
        return sum(lecturas) / len(lecturas)
    return -1

def apagar():
    ser.write(b"0\n")
    time.sleep(0.5)
    leer_lineas(0.5)

# ============================================================
# FASE 1: Lectura del sensor sin ventilador
# ============================================================
print("\n" + "=" * 60)
print("  FASE 1: SENSOR (ventilador apagado)")
print("=" * 60)

apagar()
time.sleep(1)

print("\n  Midiendo 10 veces en reposo...")
reposo = []
for i in range(10):
    ser.write(b"m\n")
    time.sleep(0.4)
    for line in leer_lineas(0.3):
        m = re.search(r"Dist:\s*([\d.]+)", line)
        if m:
            d = float(m.group(1))
            a = TUBO - d
            reposo.append((d, a))
            print(f"    [{i+1:2d}] Dist={d:6.2f} cm  Altura={a:6.2f} cm")

if reposo:
    dist_prom = sum(r[0] for r in reposo) / len(reposo)
    alt_prom = sum(r[1] for r in reposo) / len(reposo)
    dist_min = min(r[0] for r in reposo)
    dist_max = max(r[0] for r in reposo)
    print(f"\n  Distancia promedio: {dist_prom:.2f} cm (min={dist_min:.2f}, max={dist_max:.2f})")
    print(f"  Altura promedio:    {alt_prom:.2f} cm")
    print(f"  Variacion sensor:   {dist_max - dist_min:.2f} cm")

# ============================================================
# FASE 2: Barrido PWM general (0-1023, paso 20)
# ============================================================
print("\n" + "=" * 60)
print("  FASE 2: BARRIDO PWM (0-1023, paso 20)")
print("=" * 60)

datos_pwm = []
apagar()
time.sleep(2)

print(f"\n  {'PWM':>5} | {'Dist(cm)':>10} | {'Altura(cm)':>10} | {'Barra'}")
print("  " + "-" * 55)

for pwm in range(0, PWM_MAX + 1, 20):
    cmd = f"{pwm}\n".encode()
    ser.write(cmd)

    if pwm == 0:
        time.sleep(0.5)
    elif pwm <= 700:
        time.sleep(0.8)
    else:
        time.sleep(2.0)

    leer_lineas(0.3)

    lecturas_d = []
    for _ in range(3):
        ser.write(b"m\n")
        time.sleep(0.3)
        for line in leer_lineas(0.3):
            m = re.search(r"Dist:\s*([\d.]+)", line)
            if m:
                lecturas_d.append(float(m.group(1)))

    if lecturas_d:
        dist = sum(lecturas_d) / len(lecturas_d)
        alt = TUBO - dist
        if alt < 0:
            alt = 0
        datos_pwm.append((pwm, dist, alt))
        bar = "#" * int(alt)
        print(f"  {pwm:>5} | {dist:>10.2f} | {alt:>10.2f} | {bar}")
    else:
        datos_pwm.append((pwm, -1, -1))
        print(f"  {pwm:>5} | {'ERROR':>10} | {'ERROR':>10} |")

apagar()
time.sleep(2)

# ============================================================
# FASE 3: Zona activa detallada (700-1023, paso 4)
# ============================================================
print("\n" + "=" * 60)
print("  FASE 3: ZONA ACTIVA DETALLADA (700-1023, paso 4)")
print("=" * 60)

datos_activa = []

print(f"\n  {'PWM':>5} | {'Dist(cm)':>10} | {'Altura(cm)':>10}")
print("  " + "-" * 40)

for pwm in range(700, PWM_MAX + 1, 4):
    cmd = f"{pwm}\n".encode()
    ser.write(cmd)
    time.sleep(2.0)

    leer_lineas(0.3)

    lecturas_d = []
    for _ in range(5):
        ser.write(b"m\n")
        time.sleep(0.3)
        for line in leer_lineas(0.3):
            m = re.search(r"Dist:\s*([\d.]+)", line)
            if m:
                lecturas_d.append(float(m.group(1)))

    if lecturas_d:
        dist = sum(lecturas_d) / len(lecturas_d)
        alt = TUBO - dist
        if alt < 0:
            alt = 0
        datos_activa.append((pwm, dist, alt))
        print(f"  {pwm:>5} | {dist:>10.2f} | {alt:>10.2f}")
    else:
        datos_activa.append((pwm, -1, -1))
        print(f"  {pwm:>5} | {'ERROR':>10} | {'ERROR':>10}")

apagar()
time.sleep(2)

# ============================================================
# FASE 4: Estado del firmware
# ============================================================
print("\n" + "=" * 60)
print("  FASE 4: ESTADO ACTUAL DEL FIRMWARE")
print("=" * 60)

ser.write(b"p\n")
time.sleep(0.5)
for line in leer_lineas(0.5):
    print(f"  {line}")

ser.write(b"PINS\n")
time.sleep(0.5)
for line in leer_lineas(0.5):
    print(f"  {line}")

# ============================================================
# FASE 5: Test adaptativo (objetivo 20 cm)
# ============================================================
print("\n" + "=" * 60)
print("  FASE 5: TEST ADAPTATIVO (objetivo=20 cm)")
print("=" * 60)

datos_adapt = []
ser.write(b"g20\n")
time.sleep(0.5)

timeout_start = time.time()
while time.time() - timeout_start < 120:
    if ser.in_waiting:
        line = ser.readline().decode("utf-8", errors="ignore").strip()
        if line:
            print(f"  {line}")

            m = re.match(r"ADAPT: step=(\d+) target=([\d.]+) actual=([\d.]+) error=([-\d.]+) pwm=(\d+)", line)
            if m:
                datos_adapt.append({
                    "step": int(m.group(1)),
                    "target": float(m.group(2)),
                    "actual": float(m.group(3)),
                    "error": float(m.group(4)),
                    "pwm": int(m.group(5))
                })

            if "ADAPT_OK" in line or "ADAPT_FAIL" in line:
                break
    time.sleep(0.1)

# ============================================================
# FASE 6: Test modo aprendido (30 segundos)
# ============================================================
print("\n" + "=" * 60)
print("  FASE 6: TEST MODO APRENDIDO (30 segundos)")
print("=" * 60)

datos_aprend = []
# Ya debería estar en modo aprendido tras adaptativo
# Si no, activarlo
start = time.time()
while time.time() - start < 30:
    if ser.in_waiting:
        line = ser.readline().decode("utf-8", errors="ignore").strip()
        if line:
            print(f"  {line}")
            m = re.match(r"APREND: alt=([\d.]+) sp=([\d.]+) err=([-\d.]+) pwm=(\d+) corr=([-\d]+) ok=(\d+)/(\d+) ciclo=(\d+) datos=(\d+)", line)
            if m:
                datos_aprend.append({
                    "alt": float(m.group(1)),
                    "sp": float(m.group(2)),
                    "err": float(m.group(3)),
                    "pwm": int(m.group(4)),
                    "corr": int(m.group(5)),
                    "ok": int(m.group(6)),
                    "ciclo": int(m.group(8)),
                    "datos": int(m.group(9))
                })
            if "APREND_ESTABLE" in line:
                print("\n  *** ESTABILIDAD ALCANZADA ***")
                # Monitorear 10 segundos mas
                extra_start = time.time()
                while time.time() - extra_start < 10:
                    if ser.in_waiting:
                        line2 = ser.readline().decode("utf-8", errors="ignore").strip()
                        if line2:
                            print(f"  {line2}")
                            m2 = re.match(r"APREND: alt=([\d.]+) sp=([\d.]+) err=([-\d.]+) pwm=(\d+) corr=([-\d]+) ok=(\d+)/(\d+) ciclo=(\d+) datos=(\d+)", line2)
                            if m2:
                                datos_aprend.append({
                                    "alt": float(m2.group(1)),
                                    "sp": float(m2.group(2)),
                                    "err": float(m2.group(3)),
                                    "pwm": int(m2.group(4)),
                                    "corr": int(m2.group(5)),
                                    "ok": int(m2.group(6)),
                                    "ciclo": int(m2.group(8)),
                                    "datos": int(m2.group(9))
                                })
                    time.sleep(0.05)
                break
    time.sleep(0.05)

# Imprimir tabla aprendida
ser.write(b"L\n")
time.sleep(0.5)
print("\n  TABLA APRENDIDA:")
for line in leer_lineas(1.0):
    print(f"  {line}")

apagar()

# ============================================================
# RESUMEN Y ANALISIS
# ============================================================
print("\n" + "=" * 60)
print("  RESUMEN DE AUDITORIA")
print("=" * 60)

# Zona muerta
zona_muerta = [(p, d, a) for p, d, a in datos_pwm if a <= 1.0]
zona_activa = [(p, d, a) for p, d, a in datos_pwm if a > 1.0]

if zona_muerta:
    print(f"\n  ZONA MUERTA (sin movimiento): PWM 0 - {zona_muerta[-1][0]}")
if zona_activa:
    print(f"  ZONA ACTIVA (flotacion):      PWM {zona_activa[0][0]} - {zona_activa[-1][0]}")
    pwm_max_alt = max(zona_activa, key=lambda x: x[2])
    print(f"  ALTURA MAXIMA:                {pwm_max_alt[2]:.1f} cm @ PWM {pwm_max_alt[0]}")
    pwm_min_flot = zona_activa[0]
    print(f"  PRIMER MOVIMIENTO:            {pwm_min_flot[2]:.1f} cm @ PWM {pwm_min_flot[0]}")

# Datos adaptativo
if datos_adapt:
    print(f"\n  ADAPTATIVO:")
    print(f"    Pasos totales: {len(datos_adapt)}")
    print(f"    PWM inicial:   {datos_adapt[0]['pwm']}")
    print(f"    PWM final:     {datos_adapt[-1]['pwm']}")
    print(f"    Error final:   {datos_adapt[-1]['error']:.2f} cm")
    errores = [abs(d['error']) for d in datos_adapt]
    print(f"    Error promedio: {sum(errores)/len(errores):.2f} cm")
    print(f"    Error minimo:   {min(errores):.2f} cm")

# Datos aprendido
if datos_aprend:
    print(f"\n  MODO APRENDIDO:")
    print(f"    Ciclos totales: {len(datos_aprend)}")
    errores_a = [abs(d['err']) for d in datos_aprend]
    pwms_a = [d['pwm'] for d in datos_aprend]
    print(f"    PWM rango:      {min(pwms_a)} - {max(pwms_a)}")
    print(f"    Error promedio: {sum(errores_a)/len(errores_a):.2f} cm")
    print(f"    Error minimo:   {min(errores_a):.2f} cm")
    print(f"    Error maximo:   {max(errores_a):.2f} cm")
    estables = sum(1 for d in datos_aprend if abs(d['err']) <= 1.5)
    print(f"    Lecturas estables (<=1.5cm): {estables}/{len(datos_aprend)} ({100*estables/len(datos_aprend):.0f}%)")
    if datos_aprend[-1]['datos'] > 0:
        print(f"    Datos aprendidos: {datos_aprend[-1]['datos']}")

# Zona activa detallada
if datos_activa:
    activos = [(p, d, a) for p, d, a in datos_activa if a > 1.0]
    if activos:
        print(f"\n  ZONA ACTIVA DETALLADA:")
        print(f"    Primer PWM con flotacion: {activos[0][0]} ({activos[0][2]:.1f} cm)")
        print(f"    Altura maxima:            {max(activos, key=lambda x: x[2])[2]:.1f} cm @ PWM {max(activos, key=lambda x: x[2])[0]}")

        pwms = [p for p, d, a in activos]
        p_min = min(pwms)
        p_max = max(pwms)
        rango = p_max - p_min

        print(f"\n  CONJUNTOS DIFUSOS SUGERIDOS (salida PWM, 10-bit):")
        mb = (max(0, p_min - 40), p_min, p_min + int(rango * 0.1), p_min + int(rango * 0.25))
        b  = (p_min + int(rango * 0.1), p_min + int(rango * 0.25), p_min + int(rango * 0.35), p_min + int(rango * 0.5))
        me = (p_min + int(rango * 0.25), p_min + int(rango * 0.4), p_min + int(rango * 0.55), p_min + int(rango * 0.7))
        al = (p_min + int(rango * 0.5), p_min + int(rango * 0.6), p_min + int(rango * 0.75), p_min + int(rango * 0.85))
        ma = (p_min + int(rango * 0.7), p_min + int(rango * 0.85), p_max, min(PWM_MAX, p_max + 50))

        print(f"    MuyBajo:  {mb}")
        print(f"    Bajo:     {b}")
        print(f"    Medio:    {me}")
        print(f"    Alto:     {al}")
        print(f"    MuyAlto:  {ma}")

        print(f"\n  MAPEO ALTURA -> PWM (zona activa detallada):")
        for p, d, a in activos:
            bar = "#" * int(a)
            print(f"    PWM {p:>4} -> Dist {d:5.1f} cm -> Altura {a:5.1f} cm  {bar}")

# ============================================================
# GUARDAR CSV
# ============================================================
archivo = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "datos", "auditoria_resultado.csv")
with open(archivo, "w", newline="") as f:
    w = csv.writer(f)
    w.writerow(["Fase", "PWM", "Distancia", "Altura", "Error", "Step", "Correccion", "OK"])

    for p, d, a in datos_pwm:
        w.writerow(["barrido_general", p, f"{d:.2f}", f"{a:.2f}", "", "", "", ""])

    for p, d, a in datos_activa:
        w.writerow(["zona_activa", p, f"{d:.2f}", f"{a:.2f}", "", "", "", ""])

    for d in datos_adapt:
        w.writerow(["adaptativo", d["pwm"], "", f"{d['actual']:.2f}", f"{d['error']:.2f}", d["step"], "", ""])

    for d in datos_aprend:
        w.writerow(["aprendido", d["pwm"], "", f"{d['alt']:.2f}", f"{d['err']:.2f}", d["ciclo"], d["corr"], d["ok"]])

print(f"\n  Datos guardados en: {archivo}")

ser.close()
print("\n" + "=" * 60)
print("  AUDITORIA COMPLETA")
print("=" * 60)
