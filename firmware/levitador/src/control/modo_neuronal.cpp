#include "modo_neuronal.h"
#include "pesos_neuronal.h"

namespace lev {

float inferir_neuronal(const Observador& o, Activacion act) {
    const float x[3] = {recortar(o.e / E_N, -1, 1), recortar(o.de / DE_N, -1, 1), o.integral / I_N};
    const int k = static_cast<int>(act);
    float h0[8], h1[8], y[1];
    capa(NN_W0[k], NN_B0[k], x, 3, h0, 8, act);
    capa(NN_W1[k], NN_B1[k], h0, 8, h1, 8, act);
    capa(NN_W2[k], NN_B2[k], h1, 8, y, 1, Activacion::TANH);
    return y[0];
}

}  // namespace lev
