// Compara los seis modos EN SIMULACIÓN sobre las mismas 500 plantas (referencia 10 cm).
#include <algorithm>
#include "../../firmware/levitador/src/modos/controlador.h"
#include "../comun/red.h"
#include "../comun/simulador.h"

int main() {
    constexpr int N = 500, PASOS = 800;
    auto met = abrir("resultados/entrenamiento/comparacion.csv");
    auto serie = abrir("resultados/entrenamiento/series.csv");
    met << "modo,pct_1_5cm,pct_3cm,error_medio_cm\n";
    serie << "modo,t,error_mediano,altura_ejemplo,w_difuso,w_neuronal,w_refuerzo\n";
    std::printf("%-14s %10s %9s %12s\n", "modo", "% +-1.5cm", "% +-3cm", "|e| medio cm");

    for (int m = 0; m < lev::N_MODOS; m++) {
        std::vector<float> error(N * PASOS), ejemplo(PASOS), reparto(3 * PASOS, 0);
        for (int n = 0; n < N; n++) {
            Planta p;
            p.rng.seed(900000 + n);
            float h = p.reiniciar(true);
            p.sp = 10;
            lev::Controlador c;
            c.modo = static_cast<lev::Modo>(m);
            c.reiniciar(h);
            for (int t = 0; t < PASOS; t++) {
                const lev::Salida s = c.paso(h, p.sp, p.pwm_eq, lev::DT_CONTROL);
                h = p.paso(s.pwm);
                error[t * N + n] = std::fabs(p.sp - p.h);
                if (n == 0) ejemplo[t] = p.h;
                for (int k = 0; k < 3; k++) reparto[3 * t + k] += s.reparto[k] / N;
            }
        }
        double a = 0, b = 0, medio = 0;
        int cuenta = 0;
        for (int t = 200; t < PASOS; t++)   // desde los 10 s
            for (int n = 0; n < N; n++, cuenta++) {
                const float e = error[t * N + n];
                a += e <= 1.5f;
                b += e <= 3.0f;
                medio += e;
            }
        const char* nombre = lev::nombre_modo(static_cast<lev::Modo>(m));
        std::printf("%-14s %10.1f %9.1f %12.2f\n", nombre, 100 * a / cuenta, 100 * b / cuenta, medio / cuenta);
        met << nombre << ',' << 100 * a / cuenta << ',' << 100 * b / cuenta << ',' << medio / cuenta << '\n';
        for (int t = 0; t < PASOS; t++) {
            std::vector<float> fila(error.begin() + t * N, error.begin() + (t + 1) * N);
            std::nth_element(fila.begin(), fila.begin() + N / 2, fila.end());
            serie << nombre << ',' << t * lev::DT_CONTROL << ',' << fila[N / 2] << ',' << ejemplo[t] << ','
                  << reparto[3 * t] << ',' << reparto[3 * t + 1] << ',' << reparto[3 * t + 2] << '\n';
        }
    }
}
