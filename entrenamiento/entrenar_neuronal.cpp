// RED NEURONAL supervisada: primero ajusta un PID experto en el simulador y luego entrena
// tres redes (tanh, sigmoide, ReLU) para imitarlo.
#include <algorithm>
#include <numeric>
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

int main() {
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

    const char* nombres[3] = {"tanh", "sigmoide", "relu"};
    std::vector<Red> redes;
    std::vector<std::vector<float>> curvas(3);
    std::vector<int> orden(N);
    std::iota(orden.begin(), orden.end(), 0);
    for (int k = 0; k < 3; k++) {
        Red red({3, 8, 8, 1}, static_cast<Activacion>(k), false, 42);
        for (int ep = 0; ep < EPOCAS; ep++) {
            std::shuffle(orden.begin(), orden.end(), rng);
            float mse = 0;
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
            curvas[k].push_back(mse / N);
        }
        std::printf("  %-8s MSE final: %.6f\n", nombres[k], curvas[k].back());
        redes.push_back(red);
    }

    auto csv = abrir("resultados/entrenamiento/neuronal_mse.csv");
    csv << "epoca,tanh,sigmoide,relu\n";
    for (int ep = 0; ep < EPOCAS; ep++)
        csv << ep << ',' << curvas[0][ep] << ',' << curvas[1][ep] << ',' << curvas[2][ep] << '\n';

    auto h = abrir("firmware/levitador/src/control/pesos_neuronal.h");
    h << "// Generado por entrenamiento/entrenar_neuronal.cpp. Orden: tanh, sigmoide, relu.\n"
      << "#pragma once\nnamespace lev {\n";
    for (int c = 0; c < 3; c++)
        for (int sesgo = 0; sesgo < 2; sesgo++) {
            const size_t n = sesgo ? redes[0].capas[c].b.size() : redes[0].capas[c].W.size();
            h << "static const float NN_" << (sesgo ? "B" : "W") << c << "[3][" << n << "] = {\n";
            for (const Red& r : redes) {
                const auto& v = sesgo ? r.capas[c].b : r.capas[c].W;
                h << "  " << lista_cpp(v.data(), v.size()) << ",\n";
            }
            h << "};\n";
        }
    h << "}\n";
}
