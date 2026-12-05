// Parte común de los tres difusos: fuzzificación, reglas 5x5 (mínimo) y agregados.
// Cada desdifusificación está en su propia carpeta (fuzzy_*).
#pragma once

namespace lev {

constexpr int N_GRID = 401;

struct Agregados {
    float mu_e[5], mu_de[5];
    float maximo[N_GRID];   // agregado por máximo (máx-mín)
    float suma[N_GRID];     // agregado por suma
};

inline float z_malla(int p) { return -1.0f + 2.0f * p / (N_GRID - 1); }

// Centro de área de un agregado muestreado en la malla (regla del trapecio).
inline float centro_ponderado(const float* a) {
    float num = 0, den = 0;
    for (int p = 0; p < N_GRID; p++) {
        const float peso = (p == 0 || p == N_GRID - 1) ? 0.5f : 1.0f;
        num += peso * z_malla(p) * a[p];
        den += peso * a[p];
    }
    return den > 0 ? num / den : 0;
}

struct ResultadoDifuso {
    float mu_e[5], mu_de[5];
    float u_cog, u_cos, u_mom;   // centroide, centro de sumas, media de máximos
};

// Entradas ya normalizadas: error y DERIVADA del error.
void agregar_reglas(float x_e, float x_de, Agregados& g);
ResultadoDifuso inferir_difuso(float x_e, float x_de);

}  // namespace lev
