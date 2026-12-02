// Arduino mínimo para ejecutar levitador.ino en el PC. Solo lo que usa el sketch.
#pragma once
#include <math.h>
#include <stdarg.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string>

#define HIGH 1
#define LOW 0
#define INPUT 0
#define OUTPUT 1

class String {
public:
    std::string s;
    String() {}
    String(const char* c) : s(c) {}
    String(const std::string& c) : s(c) {}
    size_t length() const { return s.size(); }
    const char* c_str() const { return s.c_str(); }
    char operator[](size_t i) const { return s[i]; }
    void trim() {
        const size_t a = s.find_first_not_of(" \t\r\n"), b = s.find_last_not_of(" \t\r\n");
        s = a == std::string::npos ? "" : s.substr(a, b - a + 1);
    }
    bool startsWith(const char* p) const { return s.rfind(p, 0) == 0; }
    bool endsWith(const char* p) const {
        const std::string q(p);
        return s.size() >= q.size() && s.compare(s.size() - q.size(), q.size(), q) == 0;
    }
    String substring(size_t a) const { return a < s.size() ? String(s.substr(a)) : String(); }
    float toFloat() const { return static_cast<float>(atof(s.c_str())); }
    long toInt() const { return atol(s.c_str()); }
    String& operator+=(char c) { s += c; return *this; }
    String& operator=(const char* c) { s = c; return *this; }
    bool operator==(const char* c) const { return s == c; }
};
inline String operator+(const char* a, const String& b) { return String(std::string(a) + b.s); }

// Implementadas por el arnés (tiempo virtual y planta simulada).
uint32_t millis();
void delay(uint32_t ms);
void delayMicroseconds(uint32_t us);
unsigned long pulseIn(uint8_t pin, uint8_t nivel, unsigned long espera_us);
void ledcWrite(uint8_t pin, uint32_t valor);
void serie_salida(const char* texto);
int serie_disponible();
int serie_leer();

inline void pinMode(uint8_t, uint8_t) {}
inline void digitalWrite(uint8_t, uint8_t) {}
inline bool ledcAttach(uint8_t, uint32_t, uint8_t) { return true; }
inline bool ledcDetach(uint8_t) { return true; }
inline bool isDigit(char c) { return c >= '0' && c <= '9'; }

template <class T, class A, class B> T constrain(T x, A a, B b) { return x < a ? a : (x > b ? b : x); }
template <class T> T max(T a, T b) { return a > b ? a : b; }
template <class T> T min(T a, T b) { return a < b ? a : b; }

struct SerieFalsa {
    void begin(long) {}
    int available() { return serie_disponible(); }
    int read() { return serie_leer(); }
    void println(const char* t) { serie_salida(t); serie_salida("\n"); }
    void println(const String& t) { println(t.c_str()); }
    void printf(const char* f, ...) {
        char b[512];
        va_list ap;
        va_start(ap, f);
        vsnprintf(b, sizeof b, f, ap);
        va_end(ap);
        serie_salida(b);
    }
};
static SerieFalsa Serial;
