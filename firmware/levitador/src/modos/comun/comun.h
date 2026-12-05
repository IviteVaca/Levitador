// Definiciones compartidas por todos los modos. C++ puro (sin Arduino): lo compilan
// igual el ESP32 y los programas de entrenamiento del PC.
#pragma once
#include <math.h>

namespace lev {

constexpr float E_N = 10.0f;      // cm      (normalización de las redes)
constexpr float DE_N = 30.0f;     // cm/s
constexpr float I_N = 20.0f;      // cm*s
constexpr float U_FRAC = 0.20f;   // pwm = pwm_eq + u * U_FRAC * pwm_eq
constexpr float U_N_MIN = 60.0f;
constexpr float ZONA_I = 5.0f;    // cm: solo se integra cerca de la referencia
constexpr float I_DIF_MAX = 50.0f;
constexpr float ALFA_DE = 0.5f;   // filtro de la derivada
constexpr float DT_CONTROL = 0.05f;

inline float recortar(float x, float a, float b) { return x < a ? a : (x > b ? b : x); }

// Ganancias ajustables desde la app (solo afectan al modo difuso).
struct Ganancias {
    float e_n = E_N, de_n = DE_N, u_frac = U_FRAC, ki = 2.0f;
};

// Señales calculadas a partir de la altura medida.
struct Observador {
    float e = 0, de = 0, integral = 0, integral_dif = 0, h_prev = 0, a_prev = 0;

    void reiniciar(float h) {
        e = de = integral = integral_dif = a_prev = 0;
        h_prev = h;
    }
    void actualizar(float h, float sp, float dt) {
        e = sp - h;
        const float cruda = -(h - h_prev) / dt;   // d(error)/dt = -dh/dt
        de = ALFA_DE * cruda + (1.0f - ALFA_DE) * de;
        h_prev = h;
        if (fabsf(e) < ZONA_I) {
            integral = recortar(integral + e * dt, -I_N, I_N);
            integral_dif = recortar(integral_dif + e * dt, -I_DIF_MAX, I_DIF_MAX);
        }
    }
};

}  // namespace lev
