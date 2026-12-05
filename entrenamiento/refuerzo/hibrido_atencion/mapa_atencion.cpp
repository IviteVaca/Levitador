// El híbrido paso a paso, como el ejemplo de Transformer visto en clase: Q, K, V -> softmax ->
// mapa de atención -> promedio -> clasificación (qué experto pesa más). Usa los pesos entrenados.
#include <cstdio>
#include "../../../firmware/levitador/src/modos/controlador.h"
#include "../../../firmware/levitador/src/modos/hibrido/hibrido_atencion.h"
#include "../../../firmware/levitador/src/modos/hibrido/pesos_hibrido.h"

using namespace lev;

int main() {
    const char* nombres[HIB_EXPERTOS] = {"difuso", "red neuronal", "refuerzo"};
    const struct { const char* caso; float e, de; } casos[] = {
        {"pelota muy abajo", 8, 0}, {"en la referencia", 0, 0}, {"muy arriba y subiendo", -8, -20}};
    const Ganancias g;
    for (const auto& c : casos) {
        Observador o;
        o.e = c.e;
        o.de = c.de;
        float u[HIB_EXPERTOS], reparto[HIB_EXPERTOS], mapa[HIB_EXPERTOS][HIB_EXPERTOS];
        expertos(o, g, inferir_difuso(o.e / g.e_n, o.de / g.de_n), Activacion::TANH, 890, u);
        const float salida = mezclar_atencion(HIB_PESOS, u, o, reparto, mapa);

        std::printf("\n=== %s (error %.0f cm, derivada %.0f cm/s) ===\n", c.caso, c.e, c.de);
        std::printf("--- mapa de atencion ---\n");
        for (int i = 0; i < HIB_EXPERTOS; i++) {
            std::printf("El experto '%s' (u = %+.3f) esta mirando a:\n", nombres[i], u[i]);
            for (int j = 0; j < HIB_EXPERTOS; j++) std::printf("   -> %-13s %5.1f %%\n", nombres[j], 100 * mapa[i][j]);
        }
        std::printf("--- clasificacion final ---\n");
        for (int k = 0; k < HIB_EXPERTOS; k++) std::printf("Peso de %-13s %5.1f %%\n", nombres[k], 100 * reparto[k]);
        std::printf("Salida mezclada u = %+.3f\n", salida);
    }
}
