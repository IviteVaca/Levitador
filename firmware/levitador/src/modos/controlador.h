// Selector de modos: es lo único que usan el sketch y el simulador.
#pragma once
#include "comun/comun.h"
#include "comun/difuso_base.h"
#include "comun/mlp.h"

namespace lev {

// El índice es el n del comando MET:n de la app.
enum class Modo { CENTROIDE, CENTRO_SUMAS, MEDIA_MAXIMOS, NEURONAL, REFUERZO, HIBRIDO };
constexpr int N_MODOS = 6;
const char* nombre_modo(Modo m);

struct Salida {
    float u;        // acción aplicada (normalizada)
    float pwm_eq;   // PWM base (el difuso le suma su término integral)
    float u_n;      // PWM por unidad de u
    int pwm;
    ResultadoDifuso difuso;
    float reparto[3];   // solo en HIBRIDO: peso de {difuso, neuronal, refuerzo}
};

// La red neuronal con la activación pedida.
float inferir_neuronal(const Observador& o, Activacion act);

// u de cada experto del híbrido, todos en las unidades de las redes.
void expertos(const Observador& o, const Ganancias& g, const ResultadoDifuso& d, Activacion act,
              float pwm_eq, float* u);

struct Controlador {
    Modo modo = Modo::CENTROIDE;
    Activacion activacion = Activacion::TANH;
    Ganancias gan;
    Observador obs;

    void reiniciar(float h) { obs.reiniciar(h); }
    Salida paso(float h, float sp, float pwm_eq, float dt);
};

}  // namespace lev
