/*
 * Levitador neumático — ESP32 + HC-SR04 + ventilador PWM (core ESP32 3.x)
 *
 * Este archivo solo tiene hardware y comandos serie. Cada modo de control está en
 * src/control/: modo_difuso, modo_neuronal, modo_refuerzo y modo_hibrido.
 *
 * Comandos: START STOP ESTADO SP:x MET:n(0..5) ACT:TANH|SIGMOIDE|RELU GAN GAN:e,de,u,ki
 *           TEST:e,de PWM:n MEDIR BARRIDO:SUBE|BAJA ESPERA:ms PINES:trig,echo,fan
 */
#include "Sensor.h"
#include "src/control/controlador.h"
#include "src/protocolo.h"

static constexpr uint32_t LEDC_FREQ = 20000;
static constexpr uint8_t LEDC_BITS = 10;
static constexpr float D_MIN = 3.5f;             // cm: distancia mínima al sensor
static constexpr uint32_t T_CICLO_MS = 50;       // debe coincidir con lev::DT_CONTROL
static constexpr int PWM_RAMPA_INI = 100, PWM_RAMPA_PASO = 5, PASO_BARRIDO = 5;
static constexpr uint32_t T_RAMPA_MS = 300;
static constexpr float UMBRAL_DESPEGUE = 2.5f;   // cm (el sensor oscila varios cm con la pelota quieta)
static constexpr int PWM_MIN_DESPEGUE = 700;     // por debajo, una "subida" es error del sensor
static constexpr int PASOS_CONFIRMAR = 3;        // lecturas seguidas: un salto del sensor no es despegue
static constexpr uint32_t T_MAXIMO_MS = 30000;   // espera a PWM 1023 antes de darse por vencido
static constexpr int MAX_SIN_ECO = 20;           // ~1 s

enum class Estado : uint8_t { IDLE, MANUAL, BARRIDO, CAL_REPOSO, CAL_RAMPA, CONTROL };
static const char* const NOMBRE_ESTADO[] = {"IDLE", "MANUAL", "BARRIDO", "CAL_REPOSO", "CAL_RAMPA", "CONTROL"};

static uint8_t pin_trig = 27, pin_echo = 26, pin_fan = 25;
static SensorHCSR04 sensor(pin_trig, pin_echo);
static lev::Controlador ctrl;
static Estado estado = Estado::IDLE;
static float d0 = -1, sp = 10, h_ultima = 0;
static int pwm_desp = -1, pwm_actual = 0, sin_eco = 0;
static uint32_t t_ciclo = 0, t_paso = 0, espera_ms = 300;
static int pwm_paso = 0, muestras = 0, validas = 0;
static float fondo[10];
static int seguidas = 0, pwm_candidato = 0;
static uint32_t t_maximo = 0;                    // instante en que la rampa llegó a 1023
static bool barrido_sube = true;
static String cmd_buf;

static void setFan(int pwm) {
    pwm_actual = constrain(pwm, 0, 1023);
    ledcWrite(pin_fan, pwm_actual);
}

static void detener() {
    setFan(0);
    estado = Estado::IDLE;
}

static float h_max() { return d0 > 0 ? d0 - D_MIN : 33.5f; }
static float altura(float d) { return (d > 0 && d0 > 0) ? constrain(d0 - d, 0.0f, h_max()) : -1.0f; }
static float u_n_actual() { return max(lev::U_N_MIN, roundf(ctrl.gan.u_frac * pwm_desp)); }

static void errorSensor() {
    detener();
    Serial.println("EV,ERROR,SENSOR_SIN_ECO");
}

// ── calibración (sin delay, para que STOP responda siempre) ──────────────────
static void iniciarCalibracion() {
    setFan(0);
    d0 = -1;
    pwm_desp = -1;
    muestras = validas = seguidas = 0;
    t_maximo = 0;
    estado = Estado::CAL_REPOSO;
    t_paso = millis() + 500;
    Serial.println("EV,CAL_INICIO");
}

static void pasoReposo() {
    if ((int32_t)(millis() - t_paso) < 0) return;
    t_paso += 50;
    const float d = sensor.leer_cm();
    if (d > 0) {   // se guardan ordenadas para sacar la mediana
        int i = validas++;
        for (; i > 0 && fondo[i - 1] > d; i--) fondo[i] = fondo[i - 1];
        fondo[i] = d;
    }
    if (++muestras < 10) return;
    if (validas < 5) {
        detener();
        Serial.println("EV,ERROR,CAL_SENSOR,fondo");
        return;
    }
    d0 = fondo[validas / 2];
    Serial.printf("EV,CAL_D0,%.2f\n", d0);
    estado = Estado::CAL_RAMPA;
    pwm_paso = PWM_RAMPA_INI;
    setFan(pwm_paso);
    t_paso = millis() + T_RAMPA_MS;
}

static void pasoRampa() {
    if ((int32_t)(millis() - t_paso) < 0) return;
    t_paso = millis() + T_RAMPA_MS;
    const float d = sensor.leerFiltrado_cm();
    const float h = altura(d);
    Serial.printf("C,%lu,RAMPA,%.2f,%.2f,%d\n", millis(), d > 0 ? d : 0.0f, h > 0 ? h : 0.0f, pwm_actual);
    if (h >= UMBRAL_DESPEGUE && pwm_actual >= PWM_MIN_DESPEGUE) {
        if (seguidas++ == 0) pwm_candidato = pwm_actual;
    } else {
        seguidas = 0;
    }
    if (seguidas >= PASOS_CONFIRMAR) {
        pwm_desp = pwm_candidato;
        h_ultima = h;
        sin_eco = 0;
        ctrl.reiniciar(h);
        estado = Estado::CONTROL;
        t_ciclo = millis();
        Serial.printf("EV,CAL_OK,%.2f,%d,%d,%d\n", d0, pwm_desp, pwm_desp, (int)u_n_actual());
        Serial.printf("EV,CONTROL_INICIO,%.2f,%s\n", sp, lev::nombre_modo(ctrl.modo));
        return;
    }
    if (pwm_paso >= 1023) {   // se mantiene al máximo y se sigue mirando
        if (t_maximo == 0) t_maximo = millis();
        if (millis() - t_maximo >= T_MAXIMO_MS && seguidas == 0) {
            detener();
            Serial.printf("EV,ERROR,NO_DESPEGA,%.2f\n", d0);
        }
        return;
    }
    pwm_paso = min(1023, pwm_paso + PWM_RAMPA_PASO);
    setFan(pwm_paso);
}

// ── control ──────────────────────────────────────────────────────────────────
static void pasoControl() {
    const uint32_t ahora = millis();
    if (ahora - t_ciclo < T_CICLO_MS) return;
    const float dt = (ahora - t_ciclo) / 1000.0f;
    t_ciclo = ahora;

    float h = altura(sensor.leer_cm());
    const char* flag = "OK";
    if (h < 0) {
        if (++sin_eco >= MAX_SIN_ECO) { errorSensor(); return; }
        h = h_ultima;
        flag = "FALLO";
    } else {
        sin_eco = 0;
        h_ultima = h;
        if (h >= h_max()) flag = "TOPE";
    }

    const lev::Salida s = ctrl.paso(h, sp, pwm_desp, dt);
    setFan(s.pwm);
    char linea[256];
    lev::linea_d(linea, sizeof linea, ahora, h, sp, ctrl.obs, s, flag, ctrl.modo);
    Serial.println(linea);
}

// ── barrido y lecturas sueltas ───────────────────────────────────────────────
static void pasoBarrido() {
    if ((int32_t)(millis() - t_paso) < 0) return;
    t_paso = millis() + espera_ms;
    const float d = sensor.leerFiltrado_cm();
    Serial.printf("B,%lu,%d,%.2f,%.2f\n", millis(), pwm_actual, d > 0 ? d : 0.0f, altura(d));
    const int fin = barrido_sube ? 1023 : 0;
    if (pwm_paso == fin) {
        detener();
        Serial.println("EV,BARRIDO_FIN");
        return;
    }
    pwm_paso = constrain(pwm_paso + (barrido_sube ? PASO_BARRIDO : -PASO_BARRIDO), 0, 1023);
    setFan(pwm_paso);
}

static void enviarMedida() {
    const float d = sensor.leerFiltrado_cm();
    Serial.printf("M,%lu,%.2f,%.2f,%d,%s\n", millis(), d > 0 ? d : 0.0f, altura(d), pwm_actual,
                  d > 0 ? "OK" : "FALLO");
}

// ── comandos ─────────────────────────────────────────────────────────────────
static void enviarGanancias() {
    Serial.printf("EV,GAN,%.2f,%.2f,%.2f,%.2f\n", ctrl.gan.e_n, ctrl.gan.de_n, ctrl.gan.u_frac, ctrl.gan.ki);
}

static void enviarEstado() {
    Serial.printf("ST,%s,%s,%.2f,%.2f,%d,%.2f,%d,%d,%.2f,%.2f,%.2f,%.2f,%d,%d,%d\n",
                  NOMBRE_ESTADO[(int)estado], lev::nombre_modo(ctrl.modo), sp, d0, pwm_desp,
                  pwm_desp > 0 ? (float)pwm_desp : 0.0f, pwm_desp > 0 ? (int)u_n_actual() : 0, pwm_actual,
                  ctrl.gan.e_n, ctrl.gan.de_n, ctrl.gan.u_frac, ctrl.gan.ki, pin_trig, pin_echo, pin_fan);
}

static void parametroInvalido(const String& cmd) { Serial.println("EV,ERROR,PARAMETRO," + cmd); }

static void procesarComando(const String& cmd) {
    if (cmd == "START" || cmd == "INICIAR") {
        iniciarCalibracion();
    } else if (cmd == "STOP") {
        detener();
        Serial.println("EV,STOP");
    } else if (cmd == "ESTADO") {
        enviarEstado();
    } else if (cmd.startsWith("SP:")) {
        const float v = cmd.substring(3).toFloat();
        if (v >= D_MIN && v <= h_max()) {
            sp = v;
            Serial.printf("EV,SP,%.2f\n", sp);
        } else {
            Serial.printf("EV,ERROR,SP_FUERA_RANGO,%.1f,%.1f\n", D_MIN, h_max());
        }
    } else if (cmd.startsWith("MET:")) {
        const String arg = cmd.substring(4);
        if (arg.length() == 1 && isDigit(arg[0]) && arg.toInt() < lev::N_MODOS) {
            ctrl.modo = (lev::Modo)arg.toInt();
            Serial.printf("EV,METODO,%s\n", lev::nombre_modo(ctrl.modo));
        } else {
            parametroInvalido(cmd);
        }
    } else if (cmd == "ACT:TANH" || cmd == "ACT:SIGMOIDE" || cmd == "ACT:RELU") {
        ctrl.activacion = cmd.endsWith("TANH") ? lev::Activacion::TANH
                          : cmd.endsWith("RELU") ? lev::Activacion::RELU
                                                 : lev::Activacion::SIGMOIDE;
        Serial.println("EV,ACT," + cmd.substring(4));
    } else if (cmd == "GAN") {
        enviarGanancias();
    } else if (cmd.startsWith("GAN:")) {
        lev::Ganancias g;
        if (sscanf(cmd.c_str() + 4, "%f,%f,%f,%f", &g.e_n, &g.de_n, &g.u_frac, &g.ki) == 4 &&
            g.e_n >= 1 && g.e_n <= 40 && g.de_n >= 2 && g.de_n <= 200 && g.u_frac >= 0.02f &&
            g.u_frac <= 1 && g.ki >= 0 && g.ki <= 50) {
            ctrl.gan = g;
            enviarGanancias();
        } else {
            parametroInvalido(cmd);
        }
    } else if (cmd.startsWith("TEST:")) {
        float e, de;
        if (sscanf(cmd.c_str() + 5, "%f,%f", &e, &de) == 2) {
            const lev::ResultadoDifuso r = lev::inferir_difuso(e / ctrl.gan.e_n, de / ctrl.gan.de_n);
            Serial.printf("T,%.2f,%.2f,%.4f,%.4f,%.4f\n", e, de, r.u_cog, r.u_cos, r.u_mom);
        } else {
            parametroInvalido(cmd);
        }
    } else if (cmd.startsWith("PWM:")) {
        const int p = cmd.substring(4).toInt();
        if (p < 0 || p > 1023) { parametroInvalido(cmd); return; }
        setFan(p);
        estado = p > 0 ? Estado::MANUAL : Estado::IDLE;
        Serial.printf("EV,MANUAL,%d\n", p);
    } else if (cmd == "MEDIR") {
        enviarMedida();
    } else if (cmd == "BARRIDO:SUBE" || cmd == "BARRIDO:BAJA") {
        if (estado != Estado::IDLE) { Serial.println("EV,ERROR,OCUPADO,BARRIDO"); return; }
        barrido_sube = cmd.endsWith("SUBE");
        pwm_paso = barrido_sube ? 0 : 1023;
        setFan(pwm_paso);
        estado = Estado::BARRIDO;
        t_paso = millis() + espera_ms;
        Serial.printf("EV,BARRIDO_INICIO,%s,%d,%lu\n", barrido_sube ? "SUBE" : "BAJA", PASO_BARRIDO, espera_ms);
    } else if (cmd.startsWith("ESPERA:")) {
        const int ms = cmd.substring(7).toInt();
        if (ms < 120 || ms > 5000) { parametroInvalido(cmd); return; }
        espera_ms = ms;
        Serial.printf("EV,ESPERA,%lu\n", espera_ms);
    } else if (cmd.startsWith("PINES:")) {
        int t, e, f;
        if (estado != Estado::IDLE) { Serial.println("EV,ERROR,OCUPADO,PINES"); return; }
        if (sscanf(cmd.c_str() + 6, "%d,%d,%d", &t, &e, &f) != 3 || t < 0 || t > 39 || e < 0 || e > 39 ||
            f < 0 || f > 39) {
            parametroInvalido(cmd);
            return;
        }
        ledcDetach(pin_fan);
        pin_trig = t;
        pin_echo = e;
        pin_fan = f;
        sensor = SensorHCSR04(pin_trig, pin_echo);
        sensor.begin();
        ledcAttach(pin_fan, LEDC_FREQ, LEDC_BITS);
        setFan(0);
        Serial.printf("EV,PINES,%d,%d,%d\n", pin_trig, pin_echo, pin_fan);
    } else {
        Serial.println("EV,ERROR,COMANDO_DESCONOCIDO," + cmd);
    }
}

void setup() {
    Serial.begin(115200);
    sensor.begin();
    ledcAttach(pin_fan, LEDC_FREQ, LEDC_BITS);
    setFan(0);
    Serial.println("EV,LISTO");
}

void loop() {
    while (Serial.available()) {
        const char c = (char)Serial.read();
        if (c == '\n') {
            cmd_buf.trim();
            if (cmd_buf.length()) procesarComando(cmd_buf);
            cmd_buf = "";
        } else if (cmd_buf.length() < 64) {
            cmd_buf += c;
        }
    }

    switch (estado) {
        case Estado::CAL_REPOSO: pasoReposo(); break;
        case Estado::CAL_RAMPA: pasoRampa(); break;
        case Estado::CONTROL: pasoControl(); break;
        case Estado::BARRIDO: pasoBarrido(); break;
        case Estado::IDLE:
        case Estado::MANUAL: {
            static uint32_t t_medida = 0;
            if (millis() - t_medida >= 200) {
                t_medida = millis();
                enviarMedida();
            }
            break;
        }
    }
}
