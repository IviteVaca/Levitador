#include "Sensor.h"
#include <algorithm>

SensorHCSR04::SensorHCSR04(uint8_t pinTrig, uint8_t pinEcho)
    : _trig(pinTrig), _echo(pinEcho) {}

void SensorHCSR04::begin() {
    pinMode(_trig, OUTPUT);
    pinMode(_echo, INPUT);
    digitalWrite(_trig, LOW);
}

float SensorHCSR04::leer_cm() {
    digitalWrite(_trig, LOW);
    delayMicroseconds(2);
    digitalWrite(_trig, HIGH);
    delayMicroseconds(10);
    digitalWrite(_trig, LOW);

    uint32_t dur = pulseIn(_echo, HIGH, TIMEOUT_US);
    return (dur == 0) ? -1.0f : dur * CM_PER_US;
}

float SensorHCSR04::leerFiltrado_cm(uint8_t muestras) {
    float buf[8];
    uint8_t ok = 0;
    for (uint8_t i = 0; i < muestras && i < 8; i++) {
        float d = leer_cm();
        if (d > 0) buf[ok++] = d;
        delay(10);
    }
    if (ok == 0) return -1.0f;
    std::sort(buf, buf + ok);
    return buf[ok / 2];  // mediana
}
