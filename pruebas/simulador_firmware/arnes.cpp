// Ejecuta el levitador.ino REAL contra la planta de entrenamiento/simulador.h.
// Uso: arnes <semilla> <hover|0=aleatorio> [factor de sensibilidad]  < guion
// Guion, una orden por línea:
//   CMD <comando serie>     ESPERA <segundos virtuales>
//   SENSOR 0|1 (sin eco)    PEGADA 0|1 (la pelota no sube)
// Salida: lo que imprime el firmware, más "#REAL,t_ms,h_real" cada 50 ms.
#include <deque>
#include <iostream>
#include "Arduino.h"
#include "../../entrenamiento/simulador.h"

static Planta planta;
static uint64_t t_us = 0, t_planta_us = 50000;
static float pwm = 0, h_medida = 0;
static bool sensor_ok = true, pegada = false;
static constexpr float D0 = 33.0f;
static std::deque<char> entrada;

static void avanzar(uint64_t us) {
    t_us += us;
    while (t_us >= t_planta_us) {
        h_medida = planta.paso(pwm);
        if (pegada) planta.h = planta.v = h_medida = 0;
        ::printf("#REAL,%llu,%.3f\n", (unsigned long long)(t_planta_us / 1000), planta.h);
        t_planta_us += 50000;
    }
}

uint32_t millis() { return static_cast<uint32_t>(t_us / 1000); }
void delay(uint32_t ms) { avanzar(ms * 1000ull); }
void delayMicroseconds(uint32_t us) { avanzar(us); }
void ledcWrite(uint8_t, uint32_t v) { pwm = static_cast<float>(v); }
unsigned long pulseIn(uint8_t, uint8_t, unsigned long espera_us) {
    if (!sensor_ok) {
        avanzar(espera_us);
        return 0;
    }
    const float d = D0 - h_medida;
    const unsigned long us = static_cast<unsigned long>(d / 0.017f);
    avanzar(us);
    return us;
}
void serie_salida(const char* t) { fputs(t, stdout); }
int serie_disponible() { return static_cast<int>(entrada.size()); }
int serie_leer() {
    const char c = entrada.front();
    entrada.pop_front();
    return c;
}

#include "../../firmware/levitador/levitador.ino"

int main(int argc, char** argv) {
    planta.rng.seed(argc > 1 ? atoi(argv[1]) : 1);
    planta.reiniciar(true);
    const float hover = argc > 2 ? static_cast<float>(atof(argv[2])) : 0;
    if (hover > 0) planta.hover = hover;
    if (argc > 3) planta.K *= static_cast<float>(atof(argv[3]));
    planta.f = 0;
    planta.cola[0] = planta.cola[1] = planta.cola[2] = 0;
    planta.h_max = 29.5f;
    ::printf("#PLANTA,%.1f,%.3f,%.2f,%.3f,%.2f\n", planta.hover, planta.K, planta.c, planta.tau, planta.pend);

    setup();
    std::string linea;
    while (std::getline(std::cin, linea)) {
        const size_t esp = linea.find(' ');
        const std::string orden = linea.substr(0, esp), arg = linea.substr(esp + 1);
        if (orden == "CMD") {
            ::printf("#CMD,%s\n", arg.c_str());
            for (char c : arg + "\n") entrada.push_back(c);
            loop();
            avanzar(1000);
        } else if (orden == "ESPERA") {
            const uint64_t fin = t_us + static_cast<uint64_t>(atof(arg.c_str()) * 1e6);
            while (t_us < fin) {
                loop();
                avanzar(1000);
            }
        } else if (orden == "SENSOR") {
            sensor_ok = arg == "1";
        } else if (orden == "PEGADA") {
            pegada = arg == "1";
        }
    }
}
