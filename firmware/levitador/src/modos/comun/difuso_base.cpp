#include "difuso_base.h"
#include <math.h>
#include "../difusos/Centro_Suma/fuzzy_centro_sumas.h"
#include "../difusos/Fuzzy_Derivada/fuzzy_derivada_centroide.h"
#include "../difusos/Resp_Media_Maximo/fuzzy_media_maximos.h"
#include "comun.h"

namespace lev {
namespace {
void pertenencias(float x, float* mu) {
    x = recortar(x, -1.0f, 1.0f);
    for (int i = 0; i < 5; i++) {
        const float v = 1.0f - fabsf(x - (-1.0f + 0.5f * i)) / 0.5f;
        mu[i] = v > 0 ? v : 0;
    }
}
}  // namespace

void agregar_reglas(float x_e, float x_de, Agregados& g) {
    pertenencias(x_e, g.mu_e);
    pertenencias(x_de, g.mu_de);

    // reglas activas: AND = mínimo
    float w[25];
    int sal[25], n = 0;
    for (int i = 0; i < 5; i++)
        for (int j = 0; j < 5; j++) {
            const float f = g.mu_e[i] < g.mu_de[j] ? g.mu_e[i] : g.mu_de[j];
            if (f <= 0) continue;
            int k = (i - 2) + (j - 2);
            k = k < -3 ? -3 : (k > 3 ? 3 : k);
            w[n] = f;
            sal[n++] = k + 3;
        }

    for (int p = 0; p < N_GRID; p++) {
        const float z = z_malla(p);
        float a = 0, s = 0;
        for (int m = 0; m < n; m++) {
            float mu = 1.0f - 3.0f * fabsf(z - (-1.0f + sal[m] / 3.0f));
            if (mu < 0) mu = 0;
            const float rec = w[m] < mu ? w[m] : mu;   // implicación por recorte
            if (rec > a) a = rec;
            s += rec;
        }
        g.maximo[p] = a;
        g.suma[p] = s;
    }
}

ResultadoDifuso inferir_difuso(float x_e, float x_de) {
    static Agregados g;   // 3 kB: fuera de la pila del ESP32 (se llama desde un solo hilo)
    agregar_reglas(x_e, x_de, g);
    ResultadoDifuso r;
    for (int i = 0; i < 5; i++) {
        r.mu_e[i] = g.mu_e[i];
        r.mu_de[i] = g.mu_de[i];
    }
    r.u_cog = desdifusificar_centroide(g);
    r.u_cos = desdifusificar_centro_sumas(g);
    r.u_mom = desdifusificar_media_maximos(g);
    return r;
}

}  // namespace lev
