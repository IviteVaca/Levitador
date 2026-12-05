// Simulador del levitador. NO está identificado con el equipo real: solo el rango de PWM de
// flotación (780-980) sale de las corridas grabadas; el resto se sortea en cada episodio.
#pragma once
#include <random>
#include "../../firmware/levitador/src/modos/comun/comun.h"

struct Planta {
    float K, c, tau, pend, hover, pwm_eq, ruido, h_max;
    float h, v, f, sp;
    float cola[3];
    int retardo;
    std::mt19937 rng;

    float uni(float a, float b) { return std::uniform_real_distribution<float>(a, b)(rng); }
    float normal() { return std::normal_distribution<float>(0, 1)(rng); }

    // Devuelve la altura inicial medida.
    float reiniciar(bool desde_cero = false) {
        K = std::exp(uni(std::log(0.3f), std::log(1.5f)));
        c = uni(1, 5);
        tau = uni(0.05f, 0.30f);
        pend = uni(0.5f, 6);
        hover = uni(780, 980);
        pwm_eq = hover + uni(-60, 60);   // error de calibración
        ruido = uni(0.05f, 0.35f);
        retardo = static_cast<int>(uni(0, 2.999f));
        h_max = uni(26, 31);
        sp = uni(6, 20);
        h = (desde_cero || uni(0, 1) < 0.5f) ? 0 : uni(0, 22);
        v = 0;
        f = pwm_eq;
        cola[0] = cola[1] = cola[2] = pwm_eq;
        return h;
    }

    // Aplica un PWM durante un ciclo de control y devuelve la altura medida.
    float paso(float pwm) {
        cola[2] = cola[1];
        cola[1] = cola[0];
        cola[0] = pwm;
        const float u = cola[retardo];
        const float dt = lev::DT_CONTROL / 5;
        const float pert = 3.0f * normal();
        for (int i = 0; i < 5; i++) {
            f += (u - f) * std::fmin(1.0f, dt / tau);
            v += (K * (f - (hover + pend * (h - 10))) - c * v + pert) * dt;
            h += v * dt;
            if ((h <= 0 && v < 0) || (h >= h_max && v > 0)) v = 0;
            h = lev::recortar(h, 0, h_max);
        }
        return lev::recortar(h + ruido * normal(), 0, h_max);
    }

    float recompensa(float cambio_u) const {
        const float e = sp - h;
        return std::exp(-(e / 2) * (e / 2)) - 0.08f * std::fmin(std::fabs(e), 15.0f)
               - 0.02f * (v / 10) * (v / 10) - 0.05f * cambio_u * cambio_u;
    }
};
