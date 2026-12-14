#include <LSM6DS3.h>
#include <Wire.h>

LSM6DS3 imu(I2C_MODE, 0x6A);

void setup() {
  Serial.begin(115200);
  if (imu.begin() != 0) {
    while (true) {
      Serial.println("IMU_ERROR");
      delay(1000);
    }
  }
}

void loop() {
  if (Serial) {
    Serial.print("IMU,");
    Serial.print(imu.readFloatAccelX(), 4);
    Serial.print(',');
    Serial.print(imu.readFloatAccelY(), 4);
    Serial.print(',');
    Serial.println(imu.readFloatAccelZ(), 4);
  }
  delay(40);
}
