#include "hibrido_atencion.h"
#include <math.h>
#include "pesos_hibrido.h"

namespace lev {
namespace {
void softmax(float* v, int n) {
    float m = v[0], s = 0;
    for (int i = 1; i < n; i++) m = v[i] > m ? v[i] : m;
    for (int i = 0; i < n; i++) s += (v[i] = expf(v[i] - m));
    for (int i = 0; i < n; i++) v[i] /= s;
}
}  // namespace

float mezclar_atencion(const float* p, const float* u, const Observador& o, float* reparto,
                       float (*mapa)[HIB_EXPERTOS]) {
    float X[HIB_EXPERTOS][HIB_IN];
    for (int i = 0; i < HIB_EXPERTOS; i++) {
        X[i][0] = u[i];
        X[i][1] = recortar(o.e / E_N, -1, 1);
        X[i][2] = recortar(o.de / DE_N, -1, 1);
        X[i][3] = o.integral / I_N;
        for (int k = 0; k < HIB_EXPERTOS; k++) X[i][4 + k] = (i == k) ? 1.0f : 0.0f;
    }

    // Q, K, V
    float M[3][HIB_EXPERTOS][HIB_D];
    for (int m = 0; m < 3; m++, p += HIB_IN * HIB_D)
        for (int i = 0; i < HIB_EXPERTOS; i++)
            for (int d = 0; d < HIB_D; d++) {
                float z = 0;
                for (int k = 0; k < HIB_IN; k++) z += X[i][k] * p[k * HIB_D + d];
                M[m][i][d] = z;
            }

    // atención + promedio de las fichas
    float resumen[HIB_D] = {0};
    for (int i = 0; i < HIB_EXPERTOS; i++) {
        float a[HIB_EXPERTOS];
        for (int j = 0; j < HIB_EXPERTOS; j++) {
            float z = 0;
            for (int d = 0; d < HIB_D; d++) z += M[0][i][d] * M[1][j][d];
            a[j] = z / sqrtf(static_cast<float>(HIB_D));
        }
        softmax(a, HIB_EXPERTOS);
        if (mapa)
            for (int j = 0; j < HIB_EXPERTOS; j++) mapa[i][j] = a[j];
        for (int j = 0; j < HIB_EXPERTOS; j++)
            for (int d = 0; d < HIB_D; d++) resumen[d] += a[j] * M[2][j][d] / HIB_EXPERTOS;
    }

    // capa final: clasifica en qué experto confiar
    const float* b = p + HIB_D * HIB_EXPERTOS;
    for (int k = 0; k < HIB_EXPERTOS; k++) {
        reparto[k] = b[k];
        for (int d = 0; d < HIB_D; d++) reparto[k] += resumen[d] * p[d * HIB_EXPERTOS + k];
    }
    softmax(reparto, HIB_EXPERTOS);

    float salida = 0;
    for (int k = 0; k < HIB_EXPERTOS; k++) salida += reparto[k] * u[k];
    return salida;
}

float inferir_hibrido(const float* u, const Observador& o, float* reparto) {
    return mezclar_atencion(HIB_PESOS, u, o, reparto);
}

}  // namespace lev
