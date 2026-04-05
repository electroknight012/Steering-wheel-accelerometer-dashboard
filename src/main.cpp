#include <Arduino.h>
#include <Wire.h>

const uint8_t MPU_ADDR = 0x68;

// Variables for movement detection
int16_t prev_ax = 0;
int16_t baseline_ax = 0;
bool baseline_set = false;
const int16_t MOVEMENT_THRESHOLD = 200; // Minimum change to detect movement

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

  Serial.println("Steering Wheel Fatigue Detection - Micro Movement Monitor");
  Serial.println("Calibrating baseline... Keep steering wheel still for 2 seconds");
  
  // Calibrate baseline
  delay(2000);
  int32_t sum_ax = 0;
  for(int i = 0; i < 10; i++) {
    sum_ax += read16(0x3B);
    delay(100);
  }
  baseline_ax = sum_ax / 10;
  prev_ax = baseline_ax;
  baseline_set = true;
  
  Serial.println("Calibration complete! Move steering wheel to see micro-movement detection.");
}

void loop() {
  int16_t ax = read16(0x3B);
  int16_t ay = read16(0x3D);
  int16_t az = read16(0x3F);

  // Calculate movement from baseline
  int16_t ax_deviation = ax - baseline_ax;
  int16_t ax_change = ax - prev_ax;
  
  // Calculate movement score (absolute deviation from baseline)
  int16_t movement_score = abs(ax_deviation);
  
  // Determine direction
  String direction = "CENTER";
  if (ax_deviation > MOVEMENT_THRESHOLD) {
    direction = "RIGHT";
  } else if (ax_deviation < -MOVEMENT_THRESHOLD) {
    direction = "LEFT";
  }
  
  // Send CSV for the Python GUI: ax,ay,az,deviation,score,direction
  Serial.print(ax);
  Serial.print(",");
  Serial.print(ay);
  Serial.print(",");
  Serial.print(az);
  Serial.print(",");
  Serial.print(ax_deviation);
  Serial.print(",");
  Serial.print(movement_score);
  Serial.print(",");
  Serial.println(direction);
  
  // Update previous value
  prev_ax = ax;

  delay(200); // Faster updates for responsive detection
}