// Evalúa los seis modos sobre la física de fisica.h con temperaturas, pelotas, tubos y
// posiciones aleatorias. La PWM de despegue se obtiene con la misma rampa del firmware.
//   g++ -std=c++17 -O2 -static simulador/evaluar_fisico.cpp $(find firmware/levitador/src/modos -name '*.cpp')
#include <stdio.h>
#include "../firmware/levitador/src/modos/controlador.h"
#include "fisica.h"

int main() {
    constexpr int N = 200;
    for (int ideal = 1; ideal >= 0; ideal--) {
    printf("\n%s\n", ideal ? "== esfera perfecta, sin roce ni capas ==" : "== con imperfeccion, roce y capas de aire ==");
    printf("%-14s %9s %8s %7s %12s %7s\n", "modo", "despegan", "+-1.5cm", "+-3cm", "|e| medio cm", "malas");
    for (int m = 0; m < lev::N_MODOS; m++) {
        int despegan = 0, malas = 0;
        double a = 0, b = 0, med = 0;
        for (int n = 0; n < N; n++) {
            Fisica f;
            f.rng.seed(100 + n);
            f.aleatorizar();
            if (ideal) f.c.imperfeccion = f.c.roce = f.c.capas = 0;
            const float h0 = f.h, escala = 34000.0f / Fisica::sonido(f.c.temp);
            auto medir = [&] {   // altura tal como la calcula el firmware (d0 medido - d)
                float x = f.h * escala + 0.12f * f.normal();
                return lev::recortar(x, 0, Fisica::D0 * escala - 3.5f);
            };
            auto avanzar = [&](int pwm, float s) {
                for (int i = 0; i < static_cast<int>(s / 0.002f + 0.5f); i++) f.paso(pwm, 0.002f);
            };
            f.h = 0;
            int despegue = -1;
            for (int pwm = 100; pwm <= 1023 && despegue < 0; pwm += 5) {
                avanzar(pwm, 0.3f);
                if (medir() >= 1.0f) despegue = pwm;
            }
            if (despegue < 0) continue;
            despegan++;
            if (n % 2) { f.h = h0; f.v = 0; }   // la mitad arranca desde una posición cualquiera
            lev::Controlador c;
            c.modo = static_cast<lev::Modo>(m);
            float h = medir();
            c.reiniciar(h);
            int dentro = 0, total = 0;
            for (int t = 0; t < 800; t++) {
                const lev::Salida s = c.paso(h, 10, despegue, 0.05f);
                avanzar(s.pwm, 0.05f);
                h = medir();
                if (t < 200) continue;
                const float e = fabsf(10 - f.h);
                a += e <= 1.5f;
                b += e <= 3;
                med += e;
                dentro += e <= 1.5f;
                total++;
            }
            malas += dentro < total / 2;
        }
        const double k = despegan * 600.0;
        printf("%-14s %6d/%d %8.1f %7.1f %12.2f %7d\n", lev::nombre_modo(static_cast<lev::Modo>(m)), despegan, N,
               100 * a / k, 100 * b / k, med / k, malas);
    }
    }
}
