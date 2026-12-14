// Seeed XIAO nRF52840 Sense. Select the Sense board in the Seeed
// nRF52 mbed-enabled Arduino package and install Seeed Arduino LSM6DS3.
// This sketch exposes only IMU samples over USB Serial (115200 baud).
#include <Arduino.h>
#include <LSM6DS3.h>
#include <Wire.h>

constexpr float METRES_PER_SECOND_SQUARED_PER_G = 9.80665f;
constexpr float RADIANS_PER_DEGREE = 0.01745329252f;
constexpr uint32_t SAMPLE_INTERVAL_MS = 20;

LSM6DS3 imu(I2C_MODE, 0x6A);
bool imuReady = false;
uint32_t lastSampleMs = 0;
uint32_t sequence = 0;

void setup() {
  Serial.begin(115200);
  imuReady = imu.begin() == 0;
}

void sendVector(float x, float y, float z) {
  Serial.print('[');
  Serial.print(x, 5);
  Serial.print(',');
  Serial.print(y, 5);
  Serial.print(',');
  Serial.print(z, 5);
  Serial.print(']');
}

void loop() {
  if (!Serial) {
    delay(5);
    return;
  }
  const uint32_t now = millis();
  if (now - lastSampleMs < SAMPLE_INTERVAL_MS) {
    delay(1);
    return;
  }
  lastSampleMs = now;

  if (!imuReady) {
    Serial.println(F("{\"protocol\":\"wakeframe-imu-v1\",\"error\":\"Onboard LSM6DS3 IMU initialization failed\"}"));
    delay(1000);
    return;
  }

  const float ax = imu.readFloatAccelX() * METRES_PER_SECOND_SQUARED_PER_G;
  const float ay = imu.readFloatAccelY() * METRES_PER_SECOND_SQUARED_PER_G;
  const float az = imu.readFloatAccelZ() * METRES_PER_SECOND_SQUARED_PER_G;
  const float gx = imu.readFloatGyroX() * RADIANS_PER_DEGREE;
  const float gy = imu.readFloatGyroY() * RADIANS_PER_DEGREE;
  const float gz = imu.readFloatGyroZ() * RADIANS_PER_DEGREE;

  Serial.print(F("{\"protocol\":\"wakeframe-imu-v1\",\"seq\":"));
  Serial.print(sequence++);
  Serial.print(F(",\"sample_ms\":"));
  Serial.print(now);
  Serial.print(F(",\"accel_mps2\":"));
  sendVector(ax, ay, az);
  Serial.print(F(",\"gyro_rad_s\":"));
  sendVector(gx, gy, gz);
  Serial.println('}');
}
