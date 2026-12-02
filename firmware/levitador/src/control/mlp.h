// Inferencia de un perceptrón multicapa (pesos en arreglos planos [salida][entrada]).
#pragma once
#include <math.h>

namespace lev {

enum class Activacion { TANH, SIGMOIDE, RELU };

inline float activar(float z, Activacion a) {
    if (a == Activacion::TANH) return tanhf(z);
    if (a == Activacion::SIGMOIDE) return 1.0f / (1.0f + expf(-z));
    return z > 0.0f ? z : 0.0f;
}

// y = activar(W x + b)
inline void capa(const float* W, const float* b, const float* x, int n_in, float* y, int n_out,
                 Activacion a) {
    for (int j = 0; j < n_out; j++) {
        float z = b[j];
        for (int i = 0; i < n_in; i++) z += W[j * n_in + i] * x[i];
        y[j] = activar(z, a);
    }
}

}  // namespace lev
