// APRENDIZAJE NO SUPERVISADO: k-means sobre las corridas REALES de datos/sesiones/.
// Nadie le dice cuál es la respuesta correcta: agrupa solo los instantes parecidos según
// (error, derivada, corrección de PWM). Sirve para descubrir situaciones; NO controla la pelota.
#include <algorithm>
#include <array>
#include <cmath>
#include <filesystem>
#include <random>
#include <sstream>
#include "../../../apoyo/comun/red.h"

using Punto = std::array<float, 3>;

static float distancia2(const Punto& a, const Punto& b) {
    float s = 0;
    for (int i = 0; i < 3; i++) s += (a[i] - b[i]) * (a[i] - b[i]);
    return s;
}

int main() {
    std::vector<std::filesystem::path> archivos;
    for (const auto& f : std::filesystem::directory_iterator("datos/sesiones")) archivos.push_back(f.path());
    std::sort(archivos.begin(), archivos.end());

    std::vector<Punto> x;
    for (const auto& ruta : archivos) {
        std::ifstream f(ruta);
        std::string linea;
        while (std::getline(f, linea)) {
            const size_t ini = linea.find("\"D,");
            if (ini == std::string::npos) continue;
            std::stringstream campos(linea.substr(ini + 1));
            std::vector<std::string> p;
            for (std::string c; std::getline(campos, c, ',');) p.push_back(c);
            if (p.size() != 24) continue;
            const float pwm_eq = std::stof(p[20]), pwm = std::stof(p[21]);
            if (pwm_eq < 700) continue;   // calibraciones con falso despegue
            x.push_back({std::stof(p[4]) / 10, std::stof(p[5]) / 30, (pwm - pwm_eq) / 200});
        }
    }
    const int K = 4;
    if (x.size() < K) {
        std::printf("No hay suficientes datos reales en datos/sesiones\n");
        return 1;
    }

    // k-means++ para los centros iniciales
    std::mt19937 rng(1);
    std::vector<Punto> centro{x[rng() % x.size()]};
    while (static_cast<int>(centro.size()) < K) {
        std::vector<float> d(x.size());
        for (size_t i = 0; i < x.size(); i++) {
            d[i] = distancia2(x[i], centro[0]);
            for (const Punto& c : centro) d[i] = std::min(d[i], distancia2(x[i], c));
        }
        std::discrete_distribution<size_t> elegir(d.begin(), d.end());
        centro.push_back(x[elegir(rng)]);
    }

    std::vector<int> grupo(x.size(), -1);
    int iteraciones = 0;
    auto inercia = abrir("resultados/entrenamiento/no_supervisado_inercia.csv");
    inercia << "iteracion,distancia_media\n";
    for (bool cambio = true; cambio && iteraciones < 100; iteraciones++) {
        cambio = false;
        double total = 0;
        for (size_t i = 0; i < x.size(); i++) {
            int mejor = 0;
            for (int k = 1; k < K; k++)
                if (distancia2(x[i], centro[k]) < distancia2(x[i], centro[mejor])) mejor = k;
            cambio = cambio || mejor != grupo[i];
            grupo[i] = mejor;
            total += distancia2(x[i], centro[mejor]);
        }
        inercia << iteraciones << ',' << total / x.size() << '\n';
        for (int k = 0; k < K; k++) {
            Punto s{0, 0, 0};
            int n = 0;
            for (size_t i = 0; i < x.size(); i++)
                if (grupo[i] == k) {
                    for (int j = 0; j < 3; j++) s[j] += x[i][j];
                    n++;
                }
            if (n)
                for (int j = 0; j < 3; j++) centro[k][j] = s[j] / n;
        }
    }

    auto puntos = abrir("resultados/entrenamiento/no_supervisado_grupos.csv");
    puntos << "error_cm,derivada_cm_s,correccion_pwm,grupo\n";
    for (size_t i = 0; i < x.size(); i++)
        puntos << x[i][0] * 10 << ',' << x[i][1] * 30 << ',' << x[i][2] * 200 << ',' << grupo[i] << '\n';

    std::printf("%zu muestras reales, %d grupos, %d iteraciones\n", x.size(), K, iteraciones);
    for (int k = 0; k < K; k++)
        std::printf("  grupo %d: %5zu muestras | error %+6.2f cm | derivada %+7.2f cm/s | PWM %+7.1f\n", k,
                    static_cast<size_t>(std::count(grupo.begin(), grupo.end(), k)), centro[k][0] * 10,
                    centro[k][1] * 30, centro[k][2] * 200);
}
