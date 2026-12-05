#include "controlador.h"
#include "hibrido/hibrido_atencion.h"
#include "redes_neuronales/Red_Neuronal_ReLU/red_relu.h"
#include "redes_neuronales/Red_Neuronal_Sigmoide/red_sigmoide.h"
#include "redes_neuronales/Red_Neuronal_Tangente_Hiperbolica/red_tanh.h"
#include "aprendizaje_refuerzo/refuerzo_ppo.h"

namespace lev {
namespace {
float u_n_redes(float pwm_eq) { return fmaxf(U_N_MIN, U_FRAC * pwm_eq); }
float u_n_difuso(const Ganancias& g, float pwm_eq) { return fmaxf(U_N_MIN, roundf(g.u_frac * pwm_eq)); }
}  // namespace

const char* nombre_modo(Modo m) {
    static const char* const N[N_MODOS] = {"CENTROIDE", "CENTRO_SUMAS", "MEDIA_MAXIMOS",
                                           "NEURONAL", "REFUERZO", "HIBRIDO"};
    return N[static_cast<int>(m)];
}

float inferir_neuronal(const Observador& o, Activacion act) {
    if (act == Activacion::SIGMOIDE) return inferir_red_sigmoide(o);
    if (act == Activacion::RELU) return inferir_red_relu(o);
    return inferir_red_tanh(o);
}

void expertos(const Observador& o, const Ganancias& g, const ResultadoDifuso& d, Activacion act,
              float pwm_eq, float* u) {
    const float pwm_dif = pwm_eq + g.ki * o.integral_dif + d.u_cog * u_n_difuso(g, pwm_eq);
    u[0] = recortar((pwm_dif - pwm_eq) / u_n_redes(pwm_eq), -1, 1);
    u[1] = inferir_neuronal(o, act);
    u[2] = inferir_refuerzo(o);
}

Salida Controlador::paso(float h, float sp, float pwm_eq, float dt) {
    obs.actualizar(h, sp, dt);
    Salida s{};
    s.difuso = inferir_difuso(obs.e / gan.e_n, obs.de / gan.de_n);
    s.pwm_eq = pwm_eq;
    s.u_n = u_n_redes(pwm_eq);

    const bool es_difuso = modo <= Modo::MEDIA_MAXIMOS;
    if (es_difuso) {
        s.u = modo == Modo::CENTROIDE ? s.difuso.u_cog
              : modo == Modo::CENTRO_SUMAS ? s.difuso.u_cos
                                           : s.difuso.u_mom;
        s.pwm_eq = pwm_eq + gan.ki * obs.integral_dif;
        s.u_n = u_n_difuso(gan, pwm_eq);
    } else if (modo == Modo::NEURONAL) {
        s.u = inferir_neuronal(obs, activacion);
    } else if (modo == Modo::REFUERZO) {
        s.u = inferir_refuerzo(obs);
    } else {
        float u[3];
        expertos(obs, gan, s.difuso, activacion, pwm_eq, u);
        s.u = inferir_hibrido(u, obs, s.reparto);
    }
    s.pwm = static_cast<int>(lroundf(recortar(s.pwm_eq + s.u * s.u_n, 0, 1023)));
    obs.a_prev = recortar((s.pwm - pwm_eq) / u_n_redes(pwm_eq), -1, 1);
    return s;
}

}  // namespace lev
