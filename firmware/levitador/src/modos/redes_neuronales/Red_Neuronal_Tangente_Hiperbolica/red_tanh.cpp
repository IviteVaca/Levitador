#include "red_tanh.h"
#include "../../comun/mlp.h"
#include "pesos_tanh.h"

namespace lev {

float inferir_red_tanh(const Observador& o) {
    const float x[3] = {recortar(o.e / E_N, -1, 1), recortar(o.de / DE_N, -1, 1), o.integral / I_N};
    float h0[8], h1[8], y[1];
    capa(TANH_W0, TANH_B0, x, 3, h0, 8, Activacion::TANH);
    capa(TANH_W1, TANH_B1, h0, 8, h1, 8, Activacion::TANH);
    capa(TANH_W2, TANH_B2, h1, 8, y, 1, Activacion::TANH);
    return y[0];
}

}  // namespace lev
