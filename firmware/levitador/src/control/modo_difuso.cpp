#include "modo_difuso.h"
#include <math.h>
#include "comun.h"

namespace lev {
namespace {
constexpr int N_GRID = 401;

void pertenencias(float x, float* mu) {
    x = recortar(x, -1.0f, 1.0f);
    for (int i = 0; i < 5; i++) {
        const float v = 1.0f - fabsf(x - (-1.0f + 0.5f * i)) / 0.5f;
        mu[i] = v > 0 ? v : 0;
    }
}
}  // namespace

ResultadoDifuso inferir_difuso(float x_e, float x_de) {
    ResultadoDifuso r;
    pertenencias(x_e, r.mu_e);
    pertenencias(x_de, r.mu_de);

    // reglas activas
    float w[25];
    int sal[25], n = 0;
    for (int i = 0; i < 5; i++)
        for (int j = 0; j < 5; j++) {
            const float f = r.mu_e[i] < r.mu_de[j] ? r.mu_e[i] : r.mu_de[j];
            if (f <= 0) continue;
            int k = (i - 2) + (j - 2);
            k = k < -3 ? -3 : (k > 3 ? 3 : k);
            w[n] = f;
            sal[n++] = k + 3;
        }

    float num_max = 0, den_max = 0, num_sum = 0, den_sum = 0;
    float maximo = 0, suma_z = 0;
    int cuenta = 0;
    for (int p = 0; p < N_GRID; p++) {
        const float z = -1.0f + 2.0f * p / (N_GRID - 1);
        const float peso = (p == 0 || p == N_GRID - 1) ? 0.5f : 1.0f;
        float a = 0, s = 0;
        for (int m = 0; m < n; m++) {
            float mu = 1.0f - 3.0f * fabsf(z - (-1.0f + sal[m] / 3.0f));
            if (mu < 0) mu = 0;
            const float rec = w[m] < mu ? w[m] : mu;
            if (rec > a) a = rec;
            s += rec;
        }
        num_max += peso * z * a;
        den_max += peso * a;
        num_sum += peso * z * s;
        den_sum += peso * s;
        if (a > maximo + 1e-6f) {
            maximo = a;
            suma_z = z;
            cuenta = 1;
        } else if (a >= maximo - 1e-6f && a > 0) {
            suma_z += z;
            cuenta++;
        }
    }
    r.u_cog = den_max > 0 ? num_max / den_max : 0;
    r.u_cos = den_sum > 0 ? num_sum / den_sum : 0;
    r.u_mom = cuenta > 0 ? suma_z / cuenta : 0;
    return r;
}

}  // namespace lev
