#include "fuzzy_media_maximos.h"

namespace lev {

float desdifusificar_media_maximos(const Agregados& g) {
    float maximo = 0, suma_z = 0;
    int cuenta = 0;
    for (int p = 0; p < N_GRID; p++) {
        const float a = g.maximo[p];
        if (a > maximo + 1e-6f) {
            maximo = a;
            suma_z = z_malla(p);
            cuenta = 1;
        } else if (a >= maximo - 1e-6f && a > 0) {
            suma_z += z_malla(p);
            cuenta++;
        }
    }
    return cuenta > 0 ? suma_z / cuenta : 0;
}

}  // namespace lev
