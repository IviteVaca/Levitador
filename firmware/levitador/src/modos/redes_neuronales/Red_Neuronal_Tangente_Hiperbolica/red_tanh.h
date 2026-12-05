// Red neuronal supervisada 3 -> 8 -> 8 -> 1 con activación TANGENTE HIPERBÓLICA en las capas ocultas.
#pragma once
#include "../../comun/comun.h"

namespace lev {
float inferir_red_tanh(const Observador& o);
}
