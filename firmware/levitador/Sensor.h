#pragma once
#include <Arduino.h>

class SensorHCSR04 {
public:
    SensorHCSR04(uint8_t pinTrig, uint8_t pinEcho);

    void     begin();
    float    leer_cm();        // -1 si sin eco
    float    leerFiltrado_cm(uint8_t muestras = 5);

private:
    uint8_t _trig, _echo;
    static constexpr float    CM_PER_US = 0.034f / 2.0f;
    static constexpr uint32_t TIMEOUT_US = 25000;
};
