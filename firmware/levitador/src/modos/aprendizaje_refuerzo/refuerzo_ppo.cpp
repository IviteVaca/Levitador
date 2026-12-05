#include "refuerzo_ppo.h"
#include "../comun/mlp.h"
#include "pesos_refuerzo.h"

namespace lev {

float inferir_refuerzo(const Observador& o) {
    const float x[4] = {recortar(o.e / E_N, -1, 1), recortar(o.de / DE_N, -1, 1), o.integral / I_N,
                        o.a_prev};
    float h0[16], h1[16], y[1];
    capa(RL_W0, RL_B0, x, 4, h0, 16, Activacion::TANH);
    capa(RL_W1, RL_B1, h0, 16, h1, 16, Activacion::TANH);
    capa(RL_W2, RL_B2, h1, 16, y, 1, Activacion::TANH);
    return y[0];
}

}  // namespace lev
