// MODO 1: lógica difusa Mamdani 5x5 -> 7 conjuntos. Mismas fórmulas que levitador_app/difuso.py.
#pragma once

namespace lev {

struct ResultadoDifuso {
    float mu_e[5], mu_de[5];
    float u_cog, u_cos, u_mom;   // centroide, centro de sumas, media de máximos
};

// Entradas ya normalizadas.
ResultadoDifuso inferir_difuso(float x_e, float x_de);

}  // namespace lev
