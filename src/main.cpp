#include <Arduino.h>

#define AO_PIN 34
#define DO_PIN 32

// FSR402 module wiring (typical Chinese breakout board):
//   3.3V ── 10kΩ(pull-up) ── AO ── FSR402 ── GND
//
// Physics:  RFSR(Ω) = 10000 × raw / (4095 − raw)
// Datasheet log-log curve: F(g) ≈ 1,000,000 / RFSR
//   → raw = 4095 : RFSR = ∞  → 0 g   (no contact)
//   → raw ≈ 2047 : RFSR ≈ 10kΩ → ~100 g
//   → raw ≈  372 : RFSR ≈  1kΩ → ~1000 g
// FSR402 rated range: 20 g – 2000 g
static float rawToGrams(int raw) {
    if (raw > 4075) return 0.0f;       // open circuit – no contact
    if (raw < 15)   return 5000.0f;    // saturated – clamp to max
    float r_fsr = 10000.0f * raw / (4095.0f - raw);
    float g     = 1000000.0f / r_fsr;
    return g < 5000.0f ? g : 5000.0f;
}

void setup() {
    Serial.begin(115200);
    analogReadResolution(12);
    analogSetAttenuation(ADC_11db);
    pinMode(DO_PIN, INPUT);
}

void loop() {
    int raw = analogRead(AO_PIN);
    float grams = rawToGrams(raw);
    int triggered = digitalRead(DO_PIN);
    // LM393 comparator on module: DO is active-LOW
    // DO=HIGH(1) → below threshold → no pressure
    // DO=LOW (0) → above threshold → has pressure
    const char *state = triggered ? "无压力" : "有压力";

    Serial.printf("原始值: %4d | 压力: %6.1fg | 状态: %s\n", raw, grams, state);
    delay(200);
}
