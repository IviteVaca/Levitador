// APRENDIZAJE SUPERVISADO: un PID ajustado hace de maestro y la red aprende a imitarlo
// (retropropagación + Adam). Cada activación tiene su carpeta en entrenamiento/supervisado/.
#pragma once
#include <algorithm>
#include <numeric>
#include <string>
#include "red.h"
#include "simulador.h"

static float pid(const float* g, const lev::Observador& o) {
    return lev::recortar(g[0] * o.e / lev::E_N + g[1] * o.de / lev::DE_N + g[2] * o.integral / lev::I_N, -1, 1);
}

static float error_pid(const float* g) {
    float total = 0;
    for (int n = 0; n < 60; n++) {
        Planta p;
        p.rng.seed(777 + n);
        float h = p.reiniciar(true);
        p.sp = 10;
        lev::Observador o;
        o.reiniciar(h);
        for (int t = 0; t < 600; t++) {
            o.actualizar(h, p.sp, lev::DT_CONTROL);
            h = p.paso(lev::recortar(p.pwm_eq * (1 + lev::U_FRAC * pid(g, o)), 0, 1023));
            total += std::fabs(p.sp - p.h);
        }
    }
    return total / (60 * 600);
}


// k: 0 tanh, 1 sigmoide, 2 relu
inline void entrenar_supervisado(int k, const std::string& nombre, const std::string& prefijo) {
    std::mt19937 rng(0);
    auto uni = [&](float a, float b) { return std::uniform_real_distribution<float>(a, b)(rng); };

    float mejor[3] = {0.6f, 1.2f, 0.8f}, nota = error_pid(mejor);
    for (int i = 0; i < 300; i++) {
        const float g[3] = {uni(0, 4), uni(0, 6), uni(0, 2)};
        const float n = error_pid(g);
        if (n < nota) {
            nota = n;
            std::copy(g, g + 3, mejor);
        }
    }
    std::printf("PID experto: kp=%.2f kd=%.2f ki=%.2f  |e| medio=%.2f cm\n", mejor[0], mejor[1], mejor[2], nota);

    const int N = 8000, EPOCAS = 300, LOTE = 64;
    std::vector<float> X(N * 3), Y(N);
    for (int i = 0; i < N; i++) {
        // mitad uniforme, mitad concentrada cerca de la referencia
        const float s = (i % 2) ? 0.25f : 1.0f;
        X[3 * i] = uni(-1, 1) * s;
        X[3 * i + 1] = uni(-1, 1) * s;
        X[3 * i + 2] = uni(-1, 1);
        lev::Observador o;
        o.e = X[3 * i] * lev::E_N;
        o.de = X[3 * i + 1] * lev::DE_N;
        o.integral = X[3 * i + 2] * lev::I_N;
        Y[i] = pid(mejor, o);
    }

    std::vector<int> orden(N);
    std::iota(orden.begin(), orden.end(), 0);
    // mismos sorteos que cuando las tres redes se entrenaban seguidas: reproduce sus pesos
    for (int previo = 0; previo < k * EPOCAS; previo++) std::shuffle(orden.begin(), orden.end(), rng);

    Red red({3, 8, 8, 1}, static_cast<Activacion>(k), false, 42);
    auto csv = abrir("resultados/entrenamiento/supervisado_" + nombre + "_mse.csv");
    csv << "epoca,mse\n";
    float mse = 0;
    for (int ep = 0; ep < EPOCAS; ep++) {
        std::shuffle(orden.begin(), orden.end(), rng);
        mse = 0;
        for (int ini = 0; ini < N; ini += LOTE) {
            const int fin = std::min(ini + LOTE, N);
            for (int m = ini; m < fin; m++) {
                const int i = orden[m];
                const float err = red.adelante(&X[3 * i])[0] - Y[i];
                mse += err * err;
                const float d = 2 * err / (fin - ini);
                red.atras(&d);
            }
            red.paso_adam(0.01f * (1 - 0.9f * ep / EPOCAS));
        }
        mse /= N;
        csv << ep << ',' << mse << '\n';
    }
    std::printf("  %-8s MSE final: %.6f\n", nombre.c_str(), mse);

    const std::string carpeta = nombre == "tanh" ? "Red_Neuronal_Tangente_Hiperbolica"
                                : nombre == "sigmoide" ? "Red_Neuronal_Sigmoide" : "Red_Neuronal_ReLU";
    auto h = abrir("firmware/levitador/src/modos/redes_neuronales/" + carpeta + "/pesos_" + nombre + ".h");
    h << "// Generado por entrenamiento/supervisado/" << carpeta << "/.\n#pragma once\nnamespace lev {\n";
    for (int c = 0; c < 3; c++) {
        const Capa& x = red.capas[c];
        h << "static const float " << prefijo << "_W" << c << "[" << x.W.size() << "] = "
          << lista_cpp(x.W.data(), x.W.size()) << ";\n";
        h << "static const float " << prefijo << "_B" << c << "[" << x.b.size() << "] = "
          << lista_cpp(x.b.data(), x.b.size()) << ";\n";
    }
    h << "}\n";
}
