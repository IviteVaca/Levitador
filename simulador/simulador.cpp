// Levitador virtual: ejecuta el levitador.ino REAL en tiempo (casi) real sobre fisica.h.
// Habla por stdin/stdout igual que el ESP32 por el puerto serie. Además:
//   entrada  SIM:TEMP=x  SIM:PELOTA=x  SIM:MASA=x  SIM:TUBO=x  SIM:ESFERA=%  SIM:ROCE=mu  SIM:CAPAS=%  SIM:ALTURA=x  SIM:VEL=x
//            SIM:ALEATORIO  SIM:POSICION  SIM:EMPUJON  SIM:SALIR
//   salida   #EST,h,v,pwm,temp,d_pelota,masa,d_tubo,pwm_flotacion,velocidad,
//            x,angulo,tocando,imperfeccion,roce,capas
#include <atomic>
#include <chrono>
#include <deque>
#include <iostream>
#include <mutex>
#include <string>
#include <thread>
#include "Arduino.h"
#include "fisica.h"

static Fisica mundo;
static uint64_t t_us = 0, t_fisica_us = 0;
static float pwm = 0;
static std::deque<char> entrada;

static void avanzar(uint64_t us) {
    t_us += us;
    while (t_fisica_us + 2000 <= t_us) {
        mundo.paso(pwm, 0.002f);
        t_fisica_us += 2000;
    }
}

uint32_t millis() { return static_cast<uint32_t>(t_us / 1000); }
void delay(uint32_t ms) { avanzar(ms * 1000ull); }
void delayMicroseconds(uint32_t us) { avanzar(us); }
void ledcWrite(uint8_t, uint32_t v) { pwm = static_cast<float>(v); }
unsigned long pulseIn(uint8_t, uint8_t, unsigned long espera_us) {
    const unsigned long us = mundo.eco_us();
    avanzar(us ? us : espera_us);
    return us;
}
void serie_salida(const char* t) { fputs(t, stdout); }
int serie_disponible() { return static_cast<int>(entrada.size()); }
int serie_leer() {
    const char c = entrada.front();
    entrada.pop_front();
    return c;
}

#include "../firmware/levitador/levitador.ino"

static float velocidad = 1;
static bool salir = false;

static void orden_sim(const std::string& s) {
    const size_t igual = s.find('=');
    const std::string clave = s.substr(0, igual);
    const float x = igual == std::string::npos ? 0 : static_cast<float>(atof(s.c_str() + igual + 1));
    Condiciones& c = mundo.c;
    if (clave == "TEMP") c.temp = constrain(x, -10, 60);
    else if (clave == "PELOTA") c.d_pelota = constrain(x, 2.0f, c.d_tubo - 0.3f);
    else if (clave == "TUBO") c.d_tubo = constrain(x, c.d_pelota + 0.3f, 8.0f);
    else if (clave == "MASA") c.masa = constrain(x, 0.5f, 10.0f);
    else if (clave == "ESFERA") c.imperfeccion = constrain(x, 0.0f, 10.0f);
    else if (clave == "ROCE") c.roce = constrain(x, 0.0f, 1.0f);
    else if (clave == "CAPAS") c.capas = constrain(x, 0.0f, 15.0f);
    else if (clave == "ALTURA") { mundo.h = constrain(x, 0.0f, Fisica::H_MAX); mundo.v = 0; }
    else if (clave == "VEL") velocidad = constrain(x, 0.2f, 20.0f);
    else if (clave == "ALEATORIO") mundo.aleatorizar();
    else if (clave == "POSICION") { mundo.h = mundo.uni(0, 25); mundo.v = 0; }
    else if (clave == "EMPUJON") mundo.v += mundo.uni(0, 1) < 0.5f ? -40 : 40;
    else if (clave == "SALIR") salir = true;
}

int main() {
    using reloj = std::chrono::steady_clock;
    mundo.rng.seed(static_cast<unsigned>(reloj::now().time_since_epoch().count()));

    std::mutex cerrojo;
    std::deque<std::string> pendientes;
    std::atomic<bool> fin_entrada{false};
    std::thread lector([&] {
        std::string l;
        while (std::getline(std::cin, l)) {
            std::lock_guard<std::mutex> g(cerrojo);
            pendientes.push_back(l);
        }
        fin_entrada = true;
    });
    lector.detach();

    setup();
    auto antes = reloj::now();
    double deuda_us = 0;
    while (!salir && !fin_entrada) {
        std::this_thread::sleep_for(std::chrono::milliseconds(33));
        {
            std::lock_guard<std::mutex> g(cerrojo);
            for (const std::string& l : pendientes) {
                if (l.rfind("SIM:", 0) == 0) orden_sim(l.substr(4));
                else for (char ch : l + "\n") entrada.push_back(ch);
            }
            pendientes.clear();
        }
        const auto ahora = reloj::now();
        deuda_us += std::chrono::duration<double, std::micro>(ahora - antes).count() * velocidad;
        antes = ahora;
        deuda_us = deuda_us > 2e6 ? 2e6 : deuda_us;   // si el PC se atrasa, no acumular
        const uint64_t meta = t_us + static_cast<uint64_t>(deuda_us), inicio = t_us;
        while (t_us < meta) {
            loop();
            avanzar(1000);
        }
        deuda_us -= static_cast<double>(t_us - inicio);
        printf("#EST,%.3f,%.2f,%d,%.1f,%.2f,%.2f,%.2f,%.0f,%.1f,%.3f,%.2f,%d,%.2f,%.2f,%.2f\n", mundo.h, mundo.v, (int)pwm, mundo.c.temp,
               mundo.c.d_pelota, mundo.c.masa, mundo.c.d_tubo, mundo.pwm_flotacion(10), velocidad,
               mundo.x, mundo.angulo, mundo.tocando ? 1 : 0, mundo.c.imperfeccion, mundo.c.roce, mundo.c.capas);
        fflush(stdout);
    }
}
