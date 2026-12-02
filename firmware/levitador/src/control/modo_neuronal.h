// MODO 2: red neuronal supervisada 3 -> 8 -> 8 -> 1 (aprende de un PID experto).
#pragma once
#include "comun.h"
#include "mlp.h"

namespace lev {
float inferir_neuronal(const Observador& o, Activacion act);
}
