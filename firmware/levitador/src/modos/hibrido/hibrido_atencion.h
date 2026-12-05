// MODO 4 (híbrido): autoatención, como en un Transformer, sobre los tres expertos.
//   X (3 fichas x 7) -> Q, K, V -> softmax(Q K^T / sqrt(d)) V -> promedio -> capa final
//   -> softmax = peso de {difuso, neuronal, refuerzo} -> u = suma de peso * u del experto
#pragma once
#include "../comun/comun.h"

namespace lev {

constexpr int HIB_EXPERTOS = 3;
constexpr int HIB_IN = 7;
constexpr int HIB_D = 4;
constexpr int HIB_N_PARAM = 3 * HIB_IN * HIB_D + HIB_D * HIB_EXPERTOS + HIB_EXPERTOS;

// `p` son los HIB_N_PARAM pesos; `reparto` recibe el peso dado a cada experto.
// `mapa` (opcional) recibe cuánto mira cada experto a los demás: softmax(Q K^T / sqrt(d)).
float mezclar_atencion(const float* p, const float* u_expertos, const Observador& o, float* reparto,
                       float (*mapa)[HIB_EXPERTOS] = nullptr);
float inferir_hibrido(const float* u_expertos, const Observador& o, float* reparto);

}  // namespace lev
