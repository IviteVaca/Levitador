// Red neuronal entrenable (retropropagación + Adam), sin bibliotecas externas.
#pragma once
#include <cmath>
#include <cstdio>
#include <cstdlib>
#include <fstream>
#include <random>
#include <string>
#include <vector>
#include "../../firmware/levitador/src/modos/comun/mlp.h"

using lev::Activacion;

struct Capa {
    int n_in, n_out;
    std::vector<float> W, b, gW, gb, mW, vW, mb, vb;
};

struct Red {
    std::vector<Capa> capas;
    Activacion oculta;
    bool salida_lineal;   // si no, la salida es tanh
    std::vector<std::vector<float>> act;   // activaciones del último adelante()
    int t = 0;

    Red(const std::vector<int>& n, Activacion oc, bool lineal, unsigned semilla)
        : oculta(oc), salida_lineal(lineal) {
        std::mt19937 rng(semilla);
        for (size_t l = 0; l + 1 < n.size(); l++) {
            Capa c;
            c.n_in = n[l];
            c.n_out = n[l + 1];
            const float lim = std::sqrt(6.0f / (c.n_in + c.n_out));
            std::uniform_real_distribution<float> d(-lim, lim);
            c.W.resize(c.n_in * c.n_out);
            for (float& w : c.W) w = d(rng);
            c.b.assign(c.n_out, 0);
            c.gW = c.mW = c.vW = std::vector<float>(c.W.size(), 0);
            c.gb = c.mb = c.vb = std::vector<float>(c.n_out, 0);
            capas.push_back(c);
        }
        for (int s : n) act.emplace_back(s, 0.0f);
    }

    const float* adelante(const float* x) {
        act[0].assign(x, x + capas[0].n_in);
        for (size_t l = 0; l < capas.size(); l++) {
            const Capa& c = capas[l];
            const bool ultima = l + 1 == capas.size();
            for (int j = 0; j < c.n_out; j++) {
                float z = c.b[j];
                const float* w = &c.W[j * c.n_in];
                for (int i = 0; i < c.n_in; i++) z += w[i] * act[l][i];
                act[l + 1][j] = !ultima ? lev::activar(z, oculta)
                                        : (salida_lineal ? z : lev::activar(z, Activacion::TANH));
            }
        }
        return act.back().data();
    }

    static float derivada(float y, Activacion a) {
        if (a == Activacion::TANH) return 1 - y * y;
        if (a == Activacion::SIGMOIDE) return y * (1 - y);
        return y > 0 ? 1.0f : 0.0f;
    }

    // Acumula el gradiente dada dL/d(salida) del último adelante().
    void atras(const float* dsalida) {
        std::vector<float> delta(dsalida, dsalida + capas.back().n_out), previo;
        for (int l = static_cast<int>(capas.size()) - 1; l >= 0; l--) {
            Capa& c = capas[l];
            const bool ultima = l + 1 == static_cast<int>(capas.size());
            if (!(ultima && salida_lineal))
                for (int j = 0; j < c.n_out; j++)
                    delta[j] *= derivada(act[l + 1][j], ultima ? Activacion::TANH : oculta);
            previo.assign(c.n_in, 0);
            for (int j = 0; j < c.n_out; j++) {
                const float d = delta[j];
                for (int i = 0; i < c.n_in; i++) {
                    c.gW[j * c.n_in + i] += d * act[l][i];
                    previo[i] += d * c.W[j * c.n_in + i];
                }
                c.gb[j] += d;
            }
            delta.swap(previo);
        }
    }

    void paso_adam(float lr) {
        t++;
        const float b1 = 0.9f, b2 = 0.999f;
        const float k = lr * std::sqrt(1 - std::pow(b2, t)) / (1 - std::pow(b1, t));
        auto upd = [&](std::vector<float>& p, std::vector<float>& g, std::vector<float>& m,
                       std::vector<float>& v) {
            for (size_t i = 0; i < p.size(); i++) {
                m[i] = b1 * m[i] + (1 - b1) * g[i];
                v[i] = b2 * v[i] + (1 - b2) * g[i] * g[i];
                p[i] -= k * m[i] / (std::sqrt(v[i]) + 1e-8f);
                g[i] = 0;
            }
        };
        for (Capa& c : capas) {
            upd(c.W, c.gW, c.mW, c.vW);
            upd(c.b, c.gb, c.mb, c.vb);
        }
    }
};

// "{a, b, c}" con precisión suficiente para recuperar el mismo float.
inline std::string lista_cpp(const float* v, size_t n) {
    std::string s = "{";
    char buf[32];
    for (size_t i = 0; i < n; i++) {
        std::snprintf(buf, sizeof buf, "%.9ef", v[i]);
        s += (i ? ", " : "") + std::string(buf);
    }
    return s + "}";
}

inline std::ofstream abrir(const std::string& ruta) {
    std::ofstream f(ruta);
    if (!f) {
        std::fprintf(stderr, "No se pudo escribir %s (ejecute desde la raíz del proyecto)\n", ruta.c_str());
        std::exit(1);
    }
    return f;
}
