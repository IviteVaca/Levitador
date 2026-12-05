#include "red_sigmoide.h"
#include "../../comun/mlp.h"
#include "pesos_sigmoide.h"

namespace lev {

float inferir_red_sigmoide(const Observador& o) {
    const float x[3] = {recortar(o.e / E_N, -1, 1), recortar(o.de / DE_N, -1, 1), o.integral / I_N};
    float h0[8], h1[8], y[1];
    capa(SIGMOIDE_W0, SIGMOIDE_B0, x, 3, h0, 8, Activacion::SIGMOIDE);
    capa(SIGMOIDE_W1, SIGMOIDE_B1, h0, 8, h1, 8, Activacion::SIGMOIDE);
    capa(SIGMOIDE_W2, SIGMOIDE_B2, h1, 8, y, 1, Activacion::TANH);
    return y[0];
}

}  // namespace lev
