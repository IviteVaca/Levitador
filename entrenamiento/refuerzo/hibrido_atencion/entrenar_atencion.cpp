// HÍBRIDO: aprende los pesos de atención maximizando la recompensa en el simulador
// (método de entropía cruzada, una búsqueda de política sin gradiente).
// Se compila y ejecuta DESPUÉS de entrenar la red neuronal y la de refuerzo.
#include <algorithm>
#include <numeric>
#include "../../../firmware/levitador/src/modos/controlador.h"
#include "../../../firmware/levitador/src/modos/hibrido/hibrido_atencion.h"
#include "../../../apoyo/comun/red.h"
#include "../../../apoyo/comun/simulador.h"

using namespace lev;

static float evaluar(const float* pesos, unsigned semilla) {
    float total = 0;
    const int PLANTAS = 24, PASOS = 400;
    const Ganancias g;
    for (int n = 0; n < PLANTAS; n++) {
        Planta p;
        p.rng.seed(semilla + n);
        float h = p.reiniciar();
        Observador o;
        o.reiniciar(h);
        for (int t = 0; t < PASOS; t++) {
            o.actualizar(h, p.sp, DT_CONTROL);
            const float u_n = fmaxf(U_N_MIN, U_FRAC * p.pwm_eq);
            float u[3], reparto[3];
            expertos(o, g, inferir_difuso(o.e / g.e_n, o.de / g.de_n), Activacion::TANH, p.pwm_eq, u);
            const float a = mezclar_atencion(pesos, u, o, reparto);
            const float cambio = a - o.a_prev;
            h = p.paso(recortar(p.pwm_eq + a * u_n, 0, 1023));
            o.a_prev = a;
            total += p.recompensa(cambio);
        }
    }
    return total / (PLANTAS * PASOS);
}

int main() {
    constexpr int POB = 64, ELITE = 12, GEN = 30;
    std::mt19937 rng(3);
    std::normal_distribution<float> normal(0, 1);
    std::vector<float> media(HIB_N_PARAM, 0), desv(HIB_N_PARAM, 1);
    auto csv = abrir("resultados/entrenamiento/hibrido_recompensa.csv");
    csv << "generacion,mejor,media_elite\n";

    for (int gen = 0; gen < GEN; gen++) {
        std::vector<std::vector<float>> pob(POB, media);
        std::vector<float> nota(POB);
        for (int i = 0; i < POB; i++) {
            if (i)
                for (int k = 0; k < HIB_N_PARAM; k++) pob[i][k] += desv[k] * normal(rng);
            nota[i] = evaluar(pob[i].data(), 5000 + 100 * gen);
        }
        std::vector<int> orden(POB);
        std::iota(orden.begin(), orden.end(), 0);
        std::sort(orden.begin(), orden.end(), [&](int a, int b) { return nota[a] > nota[b]; });
        float elite = 0;
        for (int k = 0; k < HIB_N_PARAM; k++) {
            float m = 0, v = 0;
            for (int e = 0; e < ELITE; e++) m += pob[orden[e]][k] / ELITE;
            for (int e = 0; e < ELITE; e++) v += std::pow(pob[orden[e]][k] - m, 2.0f) / ELITE;
            media[k] = m;
            desv[k] = std::sqrt(v) + 0.05f;
        }
        for (int e = 0; e < ELITE; e++) elite += nota[orden[e]] / ELITE;
        csv << gen << ',' << nota[orden[0]] << ',' << elite << '\n';
        if (gen % 5 == 0 || gen == GEN - 1) {
            std::printf("gen %3d  mejor %+.3f  elite %+.3f\n", gen, nota[orden[0]], elite);
            std::fflush(stdout);
        }
    }

    auto h = abrir("firmware/levitador/src/modos/hibrido/pesos_hibrido.h");
    h << "// Generado por entrenamiento/entrenar_hibrido.cpp.\n#pragma once\nnamespace lev {\n"
      << "static const float HIB_PESOS[" << HIB_N_PARAM << "] = " << lista_cpp(media.data(), media.size())
      << ";\n}\n";
}
