// Formato de las líneas serie que lee la app. C++ puro para poder probarlo en el PC.
#pragma once
#include <stdio.h>
#include "control/controlador.h"

namespace lev {

// D,t,h,sp,e,de,mu_e[5],mu_de[5],u_cog,u_cos,u_mom,u_apl,pwm_eq,pwm,flag,metodo  (24 campos)
inline void linea_d(char* b, size_t n, unsigned long t, float h, float sp, const Observador& o,
                    const Salida& s, const char* flag, Modo modo) {
    const ResultadoDifuso& d = s.difuso;
    snprintf(b, n,
             "D,%lu,%.2f,%.2f,%.2f,%.2f,%.3f,%.3f,%.3f,%.3f,%.3f,%.3f,%.3f,%.3f,%.3f,%.3f,"
             "%.4f,%.4f,%.4f,%.4f,%d,%d,%s,%s",
             t, h, sp, o.e, o.de, d.mu_e[0], d.mu_e[1], d.mu_e[2], d.mu_e[3], d.mu_e[4], d.mu_de[0],
             d.mu_de[1], d.mu_de[2], d.mu_de[3], d.mu_de[4], d.u_cog, d.u_cos, d.u_mom, s.u,
             static_cast<int>(recortar(roundf(s.pwm_eq), 0, 1023)), s.pwm, flag, nombre_modo(modo));
}

}  // namespace lev
