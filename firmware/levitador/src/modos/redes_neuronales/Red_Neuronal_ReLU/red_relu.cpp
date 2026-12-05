#include "red_relu.h"
#include "../../comun/mlp.h"
#include "pesos_relu.h"

namespace lev {

float inferir_red_relu(const Observador& o) {
    const float x[3] = {recortar(o.e / E_N, -1, 1), recortar(o.de / DE_N, -1, 1), o.integral / I_N};
    float h0[8], h1[8], y[1];
    capa(RELU_W0, RELU_B0, x, 3, h0, 8, Activacion::RELU);
    capa(RELU_W1, RELU_B1, h0, 8, h1, 8, Activacion::RELU);
    capa(RELU_W2, RELU_B2, h1, 8, y, 1, Activacion::TANH);
    return y[0];
}

}  // namespace lev
