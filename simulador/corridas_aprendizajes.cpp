// Corridas SIMULADAS de 260 s (levitador virtual, fisica.h) para las gráficas de los aprendizajes.
//   refuerzo        controla el actor PPO
//   supervisado     controlan las redes tanh, sigmoide y ReLU
//   no supervisado  controla el actor PPO y k-means agrupa los instantes (k-means no controla)
// Compilar y graficar: python simulador/graficar_aprendizajes.py
#include <algorithm>
#include <array>
#include <cstdio>
#include <string>
#include <vector>
#include "../firmware/levitador/src/modos/controlador.h"
#include "fisica.h"

constexpr float DURACION = 260.0f;

struct Corrida {
    Condiciones c;
    unsigned semilla;
    float sp[4];   // una referencia por cada 65 s
};

struct Muestra {
    float t, h, h_real, sp, e, de, corr;
    int pwm;
};

static std::vector<Muestra> simular(const Corrida& k, lev::Modo modo, lev::Activacion act) {
    Fisica f;
    f.c = k.c;
    f.rng.seed(k.semilla);
    const float escala = 34000.0f / Fisica::sonido(k.c.temp);   // el firmware supone 340 m/s
    auto medir = [&] { return lev::recortar(f.h * escala + 0.12f * f.normal(), 0, Fisica::D0 * escala - 3.5f); };
    auto avanzar = [&](int pwm, float s) {
        for (int i = 0; i < static_cast<int>(s / 0.002f + 0.5f); i++) f.paso(pwm, 0.002f);
    };
    int despegue = -1;   // misma rampa que el firmware
    for (int pwm = 100; pwm <= 1023 && despegue < 0; pwm += 5) {
        avanzar(pwm, 0.3f);
        if (medir() >= 2.5f && pwm >= 700) despegue = pwm;
    }
    std::vector<Muestra> m;
    if (despegue < 0) return m;
    lev::Controlador c;
    c.modo = modo;
    c.activacion = act;
    float h = medir();
    c.reiniciar(h);
    for (int n = 0; n < static_cast<int>(DURACION / 0.05f); n++) {
        const float t = n * 0.05f;
        const float sp = k.sp[std::min(3, static_cast<int>(t / (DURACION / 4)))];
        const lev::Salida s = c.paso(h, sp, despegue, 0.05f);
        avanzar(s.pwm, 0.05f);
        m.push_back({t, h, f.h, sp, c.obs.e, c.obs.de, static_cast<float>(s.pwm - despegue), s.pwm});
        h = medir();
    }
    return m;
}

static std::vector<int> kmeans(const std::vector<Muestra>& m, int K) {
    using P = std::array<float, 3>;
    std::vector<P> x;
    for (const Muestra& s : m) x.push_back({s.e / 10, s.de / 30, s.corr / 200});
    auto d2 = [](const P& a, const P& b) {
        float s = 0;
        for (int i = 0; i < 3; i++) s += (a[i] - b[i]) * (a[i] - b[i]);
        return s;
    };
    std::mt19937 rng(1);
    std::vector<P> centro{x[rng() % x.size()]};
    while (static_cast<int>(centro.size()) < K) {
        std::vector<float> d;
        for (const P& p : x) {
            float menor = d2(p, centro[0]);
            for (const P& c : centro) menor = std::min(menor, d2(p, c));
            d.push_back(menor);
        }
        std::discrete_distribution<size_t> elegir(d.begin(), d.end());
        centro.push_back(x[elegir(rng)]);
    }
    std::vector<int> grupo(x.size(), -1);
    bool cambio = true;
    for (int it = 0; it < 100 && cambio; it++) {
        cambio = false;
        for (size_t i = 0; i < x.size(); i++) {
            int mejor = 0;
            for (int k = 1; k < K; k++)
                if (d2(x[i], centro[k]) < d2(x[i], centro[mejor])) mejor = k;
            cambio = cambio || mejor != grupo[i];
            grupo[i] = mejor;
        }
        for (int k = 0; k < K; k++) {
            P suma{0, 0, 0};
            int n = 0;
            for (size_t i = 0; i < x.size(); i++)
                if (grupo[i] == k) {
                    for (int j = 0; j < 3; j++) suma[j] += x[i][j];
                    n++;
                }
            if (n)
                for (int j = 0; j < 3; j++) centro[k][j] = suma[j] / n;
        }
    }
    return grupo;
}

int main() {
    //            temp  d_pelota masa  d_tubo imperf roce capas
    const Corrida corridas[2] = {
        {{25.0f, 4.00f, 2.70f, 5.00f, 0.8f, 0.20f, 0.8f}, 11, {10, 10, 10, 10}},
        {{31.0f, 3.90f, 2.55f, 4.92f, 1.2f, 0.25f, 1.2f}, 47, {10, 15, 8, 12}},
    };
    struct { const char* nombre; lev::Modo modo; lev::Activacion act; } metodos[] = {
        {"refuerzo", lev::Modo::REFUERZO, lev::Activacion::TANH},
        {"tanh", lev::Modo::NEURONAL, lev::Activacion::TANH},
        {"sigmoide", lev::Modo::NEURONAL, lev::Activacion::SIGMOIDE},
        {"relu", lev::Modo::NEURONAL, lev::Activacion::RELU},
        {"nosupervisado", lev::Modo::REFUERZO, lev::Activacion::TANH},
    };
    std::printf("corrida,metodo,t,altura,altura_real,setpoint,error,derivada,pwm,grupo\n");
    for (int r = 0; r < 2; r++)
        for (const auto& x : metodos) {
            const std::vector<Muestra> m = simular(corridas[r], x.modo, x.act);
            if (m.empty()) {
                std::fprintf(stderr, "la pelota no despego en la corrida %d\n", r + 1);
                return 1;
            }
            const bool agrupar = std::string(x.nombre) == "nosupervisado";
            const std::vector<int> g = agrupar ? kmeans(m, 4) : std::vector<int>(m.size(), -1);
            for (size_t i = 0; i < m.size(); i++)
                std::printf("%d,%s,%.2f,%.3f,%.3f,%.1f,%.3f,%.3f,%d,%d\n", r + 1, x.nombre, m[i].t, m[i].h,
                            m[i].h_real, m[i].sp, m[i].e, m[i].de, m[i].pwm, g[i]);
        }
}
