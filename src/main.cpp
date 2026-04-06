#include <Arduino.h>
#include <Wire.h>

const uint8_t MPU_ADDR = 0x68;

void writeRegister(uint8_t reg, uint8_t value) {
  Wire.beginTransmission(MPU_ADDR);
  Wire.write(reg);
  Wire.write(value);
  Wire.endTransmission();
}

int16_t read16(uint8_t reg) {
  Wire.beginTransmission(MPU_ADDR);
  Wire.write(reg);
  Wire.endTransmission(false);   // repeated start
  Wire.requestFrom(MPU_ADDR, (uint8_t)2);

  if (Wire.available() < 2) return 0;
  int16_t hi = Wire.read();
  int16_t lo = Wire.read();
  return (hi << 8) | lo;
}

void setup() {
  Serial.begin(115200);
  Wire.begin();
  delay(100);

  // Wake up MPU6050: PWR_MGMT_1 register = 0
  writeRegister(0x6B, 0x00);
  delay(100);

  Serial.println("READY");
}

void loop() {
  int16_t ax = read16(0x3B);
  int16_t ay = read16(0x3D);
  int16_t az = read16(0x3F);

  // Send CSV: ax,ay,az
  Serial.print(ax);
  Serial.print(",");
  Serial.print(ay);
  Serial.print(",");
  Serial.println(az);

  delay(100); // 10 samples per second for better std dev resolution
}