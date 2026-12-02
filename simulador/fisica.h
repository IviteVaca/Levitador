// Física del levitador virtual. Unidades: cm, g, s, °C.
//
//   arrastre   F = 1/2 · rho(T) · Cd · A_pelota · v_rel²
//   aire       v = Q(PWM) / (A_tubo − A_pelota) · (1 − fuga·h)     (la fuga da estabilidad)
//   capas      v varía con la altura (colchones que se desplazan) + colchón junto al ventilador
//   imperfecta la pelota gira: cambia su arrastre según el ángulo y el aire la empuja de lado
//   roce       movimiento lateral en la holgura; al tocar la pared hay fricción y pérdida en el golpe
//   sensor     el eco viaja a c(T), pero el firmware supone 340 m/s -> error con la temperatura
//
// Calibrado para que la pelota nominal (4 cm, 2.7 g, tubo 5 cm, 25 °C) flote a 10 cm con
// PWM 890, como en las corridas grabadas. Lo demás son supuestos: no está medido en tu equipo.
#pragma once
#include <math.h>
#include <random>

struct Condiciones {
    float temp = 25.0f;      // °C
    float d_pelota = 4.0f;   // cm
    float masa = 2.7f;       // g
    float d_tubo = 5.0f;     // cm
    float imperfeccion = 1.5f;  // % de desviación respecto a una esfera
    float roce = 0.3f;          // coeficiente de fricción pelota-tubo
    float capas = 3.0f;         // % de variación de la velocidad del aire entre capas
};

struct Fisica {
    static constexpr float G = 981.0f, CD = 0.47f, PI_F = 3.14159265f;
    static constexpr float D0 = 33.0f;        // cm: del sensor al fondo
    static constexpr float H_MAX = 29.5f;
    static constexpr float FUGA = 0.003f;     // por cm de altura
    static constexpr float TAU_VENT = 0.12f;  // s
    static constexpr float PWM_NOMINAL = 890.0f, H_NOMINAL = 10.0f;

    Condiciones c;
    float h = 0, v = 0, pwm_vent = 0, turbulencia = 0;
    float k_q = 0;
    float x = 0, vx = 0;               // posición lateral respecto al eje (cm)
    float angulo = 0, giro = 0;        // rotación de la pelota (rad, rad/s)
    float turb_x = 0, fase_capas = 0;
    bool tocando = false;
    std::mt19937 rng{1};

    Fisica() {
        const Condiciones n;
        k_q = velocidad_flotacion(n) * (area(n.d_tubo) - area(n.d_pelota)) /
              (PWM_NOMINAL * (1 - FUGA * H_NOMINAL));
    }

    static float area(float d) { return PI_F * d * d / 4; }
    static float densidad(float temp) { return 101325.0f / (287.05f * (temp + 273.15f)) * 1e-3f; }  // g/cm³
    static float sonido(float temp) { return 33130.0f * sqrtf(1 + temp / 273.15f); }               // cm/s
    static float velocidad_flotacion(const Condiciones& c) {
        return sqrtf(2 * c.masa * G / (densidad(c.temp) * CD * area(c.d_pelota)));
    }

    // PWM teórico que sostiene la pelota a la altura dada (puede pasar de 1023: no la levanta).
    float pwm_flotacion(float altura) const {
        return velocidad_flotacion(c) * (area(c.d_tubo) - area(c.d_pelota)) / (k_q * (1 - FUGA * altura));
    }

    float uni(float a, float b) { return std::uniform_real_distribution<float>(a, b)(rng); }
    float normal() { return std::normal_distribution<float>(0, 1)(rng); }

    void paso(float pwm, float dt) {
        pwm_vent += (pwm - pwm_vent) * fminf(1.0f, dt / TAU_VENT);
        const bool soplando = pwm_vent > 100;
        // turbulencia correlada (≈0.2 s), vertical y lateral
        const float ruido = sqrtf(dt / 0.2f);
        turbulencia += -turbulencia * dt / 0.2f + 25.0f * ruido * normal();
        turb_x += -turb_x * dt / 0.2f + 45.0f * ruido * normal();
        giro += -giro * dt + (soplando ? 12.0f * sqrtf(dt) * normal() : 0);
        angulo = fmodf(angulo + giro * dt, 2 * PI_F);
        fase_capas += 0.7f * dt;

        const float e = c.imperfeccion / 100;
        float capa = 1 + c.capas / 100 * sinf(2 * PI_F * h / 7.0f + fase_capas);
        if (h < 3) capa += c.capas / 100 * (1 - h / 3);   // colchón junto al ventilador
        const float aire = k_q * pwm_vent / (area(c.d_tubo) - area(c.d_pelota)) * (1 - FUGA * h) * capa;
        const float rel = aire - v;
        const float arrastre = 0.5f * densidad(c.temp) * CD * area(c.d_pelota) * (1 + e * sinf(2 * angulo)) *
                               rel * fabsf(rel) / c.masa;
        const float a = arrastre - G + (soplando ? turbulencia : 0);

        // lateral: el aire la centra; la turbulencia y la forma la desvían
        const float holgura = fmaxf(0.05f, (c.d_tubo - c.d_pelota) / 2);
        const float empuje = soplando ? turb_x + e * G * 2 * cosf(angulo) : 0;
        const float ax = (soplando ? -225.0f * x : 0) - 6.0f * vx + empuje;
        vx += ax * dt;
        x += vx * dt;
        tocando = false;
        float normal_pared = 0;
        if (fabsf(x) >= holgura) {
            tocando = true;
            x = copysignf(holgura, x);
            if (vx * x > 0) {   // golpe contra la pared
                v *= 1 - 0.2f * c.roce * fminf(1.0f, fabsf(vx) / 10);
                giro += v * 0.05f;
                vx = -0.4f * vx;
            }
            normal_pared = fmaxf(0.0f, x > 0 ? ax : -ax);
        }

        v += a * dt;
        if (tocando) {   // fricción: frena, nunca invierte el sentido
            const float freno = c.roce * normal_pared * dt;
            v = fabsf(v) <= freno ? 0 : v - copysignf(freno, v);
        }
        h += v * dt;
        if (h <= 0) { h = 0; if (v < 0) v = 0; }
        if (h >= H_MAX) { h = H_MAX; if (v > 0) v = 0; }
    }

    // Duración del eco que vería pulseIn (µs); 0 = eco perdido.
    unsigned long eco_us() {
        if (uni(0, 1) < 0.003f) return 0;
        const float d = D0 - h + 0.12f * normal();
        return static_cast<unsigned long>(2 * d / sonido(c.temp) * 1e6f);
    }

    void aleatorizar() {
        c.temp = uni(10, 40);
        c.d_pelota = uni(3.6f, 4.2f);
        c.d_tubo = c.d_pelota + uni(0.8f, 1.2f);
        c.masa = uni(2.3f, 3.0f);
        c.imperfeccion = uni(0, 4);
        c.roce = uni(0.05f, 0.6f);
        c.capas = uni(0, 6);
        h = uni(0, 22);
        v = x = vx = 0;
    }
};
