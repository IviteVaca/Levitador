// APRENDIZAJE POR REFUERZO (PPO) con redes neuronales.
//   Actor  : 4 -> 16 -> 16 -> 1   (la que va al ESP32)
//   Crítico: 12 -> 64 -> 64 -> 1  (solo para entrenar; ve el estado real de la planta)
#include <algorithm>
#include <numeric>
#include "../../../apoyo/comun/red.h"
#include "../../../apoyo/comun/simulador.h"

constexpr int N_ENV = 128, HOR = 128, ITER = 300, EPOCAS = 6, LOTE = 1024, PASOS_EP = 300;
constexpr float GAMMA = 0.98f, LAMBDA = 0.95f, RECORTE = 0.2f;

struct Entorno {
    Planta p;
    lev::Observador o;
    int t = 0;

    void reiniciar() {
        const float h = p.reiniciar();
        o.reiniciar(h);
        o.e = p.sp - h;
        t = 0;
    }
    void observar(float* x) const {
        x[0] = lev::recortar(o.e / lev::E_N, -1, 1);
        x[1] = lev::recortar(o.de / lev::DE_N, -1, 1);
        x[2] = o.integral / lev::I_N;
        x[3] = o.a_prev;
        // datos privilegiados del crítico
        x[4] = (p.sp - p.h) / lev::E_N;
        x[5] = p.v / lev::DE_N;
        x[6] = (p.f - p.hover) / 100;
        x[7] = (p.pwm_eq - p.hover) / 100;
        x[8] = p.K;
        x[9] = p.c / 3;
        x[10] = p.tau * 5;
        x[11] = p.pend / 3;
    }
    float paso(float a) {
        a = lev::recortar(a, -1, 1);
        const float cambio = a - o.a_prev;
        const float h = p.paso(lev::recortar(p.pwm_eq * (1 + lev::U_FRAC * a), 0, 1023));
        const float r = p.recompensa(cambio);
        if (p.uni(0, 1) < 1.0f / 200) p.sp = p.uni(6, 20);
        o.actualizar(h, p.sp, lev::DT_CONTROL);
        o.a_prev = a;
        t++;
        return r;
    }
};

int main() {
    std::mt19937 rng(1);
    std::normal_distribution<float> normal(0, 1);
    Red actor({4, 16, 16, 1}, Activacion::TANH, false, 1);
    Red critico({12, 64, 64, 1}, Activacion::TANH, true, 2);
    for (float& w : actor.capas.back().W) w *= 0.1f;   // empieza cerca de u = 0
    float log_std = -0.7f;

    std::vector<Entorno> env(N_ENV);
    for (int i = 0; i < N_ENV; i++) {
        env[i].p.rng.seed(1000 + i);
        env[i].reiniciar();
        env[i].t = (i * PASOS_EP) / N_ENV;
    }

    const int N = N_ENV * HOR;
    std::vector<float> S(N * 12), A(N), LP(N), V(N), R(N), VS(N), FIN(N), ADV(N), OBJ(N);
    std::vector<int> orden(N);
    std::iota(orden.begin(), orden.end(), 0);
    auto csv = abrir("resultados/entrenamiento/refuerzo_recompensa.csv");
    csv << "iteracion,recompensa_media,sigma\n";

    for (int it = 0; it < ITER; it++) {
        const float sigma = std::exp(log_std);
        float suma_r = 0;
        for (int t = 0; t < HOR; t++)
            for (int i = 0; i < N_ENV; i++) {
                const int k = t * N_ENV + i;
                float* s = &S[12 * k];
                env[i].observar(s);
                const float mu = actor.adelante(s)[0];
                const float z = normal(rng);
                A[k] = mu + sigma * z;
                LP[k] = -0.5f * z * z - log_std;
                V[k] = critico.adelante(s)[0];
                const float r = env[i].paso(A[k]);
                suma_r += r;
                R[k] = 0.1f * r;
                float sig[12];
                env[i].observar(sig);
                VS[k] = critico.adelante(sig)[0];   // antes de reiniciar (episodio truncado)
                FIN[k] = env[i].t >= PASOS_EP;
                if (FIN[k] > 0) env[i].reiniciar();
            }

        for (int i = 0; i < N_ENV; i++) {   // ventajas GAE
            float acum = 0;
            for (int t = HOR - 1; t >= 0; t--) {
                const int k = t * N_ENV + i;
                acum = R[k] + GAMMA * VS[k] - V[k] + GAMMA * LAMBDA * (1 - FIN[k]) * acum;
                ADV[k] = acum;
                OBJ[k] = acum + V[k];
            }
        }
        float media = 0, var = 0;
        for (float a : ADV) media += a / N;
        for (float a : ADV) var += (a - media) * (a - media) / N;
        for (float& a : ADV) a = (a - media) / (std::sqrt(var) + 1e-8f);

        const float lr = 3e-3f * (1 - 0.9f * it / ITER);
        for (int ep = 0; ep < EPOCAS; ep++) {
            std::shuffle(orden.begin(), orden.end(), rng);
            for (int ini = 0; ini < N; ini += LOTE) {
                float g_std = 0;
                for (int m = ini; m < ini + LOTE; m++) {
                    const int k = orden[m];
                    const float* s = &S[12 * k];
                    const float sd = std::exp(log_std);
                    const float mu = actor.adelante(s)[0];
                    const float z = (A[k] - mu) / sd;
                    const float razon = std::exp(-0.5f * z * z - log_std - LP[k]);
                    // pérdida = -min(razón*adv, recorte(razón)*adv)
                    const bool activo = !((razon > 1 + RECORTE && ADV[k] > 0) || (razon < 1 - RECORTE && ADV[k] < 0));
                    const float dL_dlogp = activo ? -razon * ADV[k] / LOTE : 0;
                    const float dmu = dL_dlogp * z / sd;   // dlogp/dmu = z / sd
                    actor.atras(&dmu);
                    g_std += dL_dlogp * (z * z - 1);
                    const float dv = (critico.adelante(s)[0] - OBJ[k]) / LOTE;
                    critico.atras(&dv);
                }
                actor.paso_adam(lr);
                critico.paso_adam(lr);
                // exploración: gradiente con bono de entropía, paso acotado
                log_std = lev::recortar(log_std - lr * lev::recortar(g_std - 0.003f, -1, 1), -2.3f, 0);
            }
        }
        csv << it << ',' << suma_r / N << ',' << sigma << '\n';
        if (it % 20 == 0 || it == ITER - 1) {
            std::printf("iter %4d  recompensa media %+.3f  sigma %.2f\n", it, suma_r / N, sigma);
            std::fflush(stdout);
        }
    }

    auto h = abrir("firmware/levitador/src/modos/aprendizaje_refuerzo/pesos_refuerzo.h");
    h << "// Generado por entrenamiento/entrenar_refuerzo.cpp (PPO).\n#pragma once\nnamespace lev {\n";
    for (int c = 0; c < 3; c++) {
        const Capa& k = actor.capas[c];
        h << "static const float RL_W" << c << "[" << k.W.size() << "] = " << lista_cpp(k.W.data(), k.W.size()) << ";\n";
        h << "static const float RL_B" << c << "[" << k.b.size() << "] = " << lista_cpp(k.b.data(), k.b.size()) << ";\n";
    }
    h << "}\n";
}
