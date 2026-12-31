#include <Wire.h>
#include <MPU6050.h>
#include <WiFi.h>
#include <WebSocketsClient.h>
#include <ArduinoJson.h>
#include "PIDController.h"
#include "MotorController.h"

// ---------- CONFIG ----------
const char* ssid = "WIFI_NAME";
const char* password = "WIFI_PASSWORD";
const char* SERVER_IP = "IP_ADD";   // local IP of the PC running the Python server (check with: hostname -I)
const int SERVER_PORT = 8765;

int robot_id = 1;  // different for each robot! Must match the last digit of its markers (101/111, 102/112, ...)

// With ESP32 core 3.x, ledcAttach() takes GPIO pins, so these are the ENA/ENB GPIOs
#define PWM_FREQ 5000
#define PWM_RESOLUTION 8
#define PWM_CH_ENA 5
#define PWM_CH_ENB 15

int turnspeed = 200;   // 150-255
int movespeed = 250;   // 150-255

const long  MOVE_STEP_MS      = 300;   // duration of one forward/backward step
const float TURN_TOLERANCE    = 3.0;   // degrees
const unsigned long TURN_BASE_TIMEOUT_MS = 400;
const unsigned long TURN_MS_PER_DEG      = 30;

// ---------- HARDWARE ----------
MPU6050 mpu;
PIDController pid(1.0, 0.1, 0.1);   // currently unused (see controlMotor)
MotorController motors(32, 33, 18, 19, PWM_CH_ENA, PWM_CH_ENB);

// Sensor state
float yawrate = 0, calibratedyawrate = 0, yawAngle = 0;
unsigned long previousTime = 0;
const int trigPin = 2, echoPin = 4;

WebSocketsClient webSocket;

// ---------- ULTRASONIC (not used by the swarm loop yet) ----------
float readUltrasonic() {
  long total = 0;
  int validCount = 0;
  for (int i = 0; i < 10; i++) {
    digitalWrite(trigPin, LOW);
    delayMicroseconds(2);
    digitalWrite(trigPin, HIGH);
    delayMicroseconds(10);
    digitalWrite(trigPin, LOW);

    long duration = pulseIn(echoPin, HIGH, 30000);
    if (duration > 0) {
      total += duration;
      validCount++;
    }
    delay(5);
  }
  if (validCount == 0) return 400;
  float avgDuration = total / validCount;
  float distance = avgDuration * 0.034 / 2;
  return constrain(distance, 0, 400);
}

// ---------- GYRO ----------
void readGyro() {
  int16_t gx, gy, gz;
  mpu.getRotation(&gx, &gy, &gz);
  yawrate = (float)gz / 65.5 - calibratedyawrate;   // 65.5 LSB per deg/s at +-500 deg/s
}

// ---------- MOVEMENT ----------
void controlMotor(char cmd, long duration) {
  unsigned long start = millis();
  while (millis() - start < duration) {
    readGyro();
    // Heading hold via PID is not enabled yet:
    // float correction = pid.compute(yawAngle);
    motors.setPWM(movespeed, movespeed);
    motors.move(cmd);
  }
  motors.stop();
}

void turnToAngle(float targetAngle) {
  yawAngle = 0;
  previousTime = millis();
  unsigned long start = millis();
  unsigned long timeout = TURN_BASE_TIMEOUT_MS + (unsigned long)(fabs(targetAngle) * TURN_MS_PER_DEG);

  while (fabs(targetAngle - yawAngle) > TURN_TOLERANCE && millis() - start < timeout) {
    unsigned long now = millis();
    float dt = (now - previousTime) / 1000.0;
    previousTime = now;
    readGyro();
    yawAngle -= yawrate * dt;

    motors.setPWM(turnspeed, turnspeed);
    // If your robot turns the wrong way for a positive angle, swap 'r' and 'l' here
    if (yawAngle < targetAngle) motors.move('r');
    else motors.move('l');
  }
  motors.stop();
  delay(150);   // let the robot settle before the camera looks again
}

// ---------- WEBSOCKET ----------
void sendAck(const char* action, const char* value) {
  StaticJsonDocument<100> response;
  response["status"] = "done";
  response["action"] = action;
  response["value"] = value;
  String responseStr;
  serializeJson(response, responseStr);
  webSocket.sendTXT(responseStr);
  Serial.println(responseStr);
}

void webSocketEvent(WStype_t type, uint8_t* payload, size_t length) {
  if (type == WStype_CONNECTED) {
    Serial.println("[WebSocket] Connected!");

    StaticJsonDocument<200> doc;
    doc["type"] = "register";
    doc["robot_id"] = robot_id;
    doc["ip"] = WiFi.localIP().toString();
    String msg;
    serializeJson(doc, msg);
    webSocket.sendTXT(msg);

  } else if (type == WStype_DISCONNECTED) {
    Serial.println("[WebSocket] Disconnected");
    motors.stop();

  } else if (type == WStype_TEXT) {
    StaticJsonDocument<200> doc;
    DeserializationError error = deserializeJson(doc, payload, length);
    if (error) return;

    String key = doc["key"];
    const char* val = doc["value"];
    if (!val) return;

    if (key == "move") {
      Serial.println(String("move ") + val);
      controlMotor(val[0], MOVE_STEP_MS);
      sendAck("move", val);
    }
    else if (key == "turn") {
      float angle = atof(val);
      Serial.println(String("turn ") + angle);
      turnToAngle(angle);
      sendAck("turn", val);
    }
  }
}

// ---------- SETUP / LOOP ----------
void setup() {
  Wire.begin(21, 22);
  Serial.begin(115200);
  delay(100);

  motors.init();
  pinMode(trigPin, OUTPUT);
  pinMode(echoPin, INPUT);

  ledcAttach(PWM_CH_ENA, PWM_FREQ, PWM_RESOLUTION);
  ledcAttach(PWM_CH_ENB, PWM_FREQ, PWM_RESOLUTION);

  mpu.initialize();
  delay(100);   // give the sensor time to wake up
  mpu.setFullScaleGyroRange(MPU6050_GYRO_FS_500);

  Serial.print("MPU device ID: 0x");
  Serial.println(mpu.getDeviceID(), HEX);
  if (!mpu.testConnection()) {
    // Clone / MPU9250-type chips report a different ID but work fine
    Serial.println("MPU ID check failed, continuing anyway");
  }

  // Calibrate gyro bias (keep the robot still during this)
  Serial.println("Calibrating gyro, keep robot still...");
  float sum = 0;
  for (int i = 0; i < 2000; i++) {
    int16_t gx, gy, gz;
    mpu.getRotation(&gx, &gy, &gz);
    sum += (float)gz / 65.5;
    delay(1);
  }
  calibratedyawrate = sum / 2000.0;
  yawrate = 0;

  WiFi.mode(WIFI_STA);
  WiFi.begin(ssid, password);
  WiFi.setSleep(false);   // stops the ESP32 from napping and dropping packets
  Serial.println("Connecting to WiFi...");
  while (WiFi.status() != WL_CONNECTED) {
    delay(500);
    Serial.print(".");
  }
  Serial.println("\nWiFi connected!");
  Serial.print("IP Address: ");
  Serial.println(WiFi.localIP());

  webSocket.begin(SERVER_IP, SERVER_PORT, "/");
  webSocket.onEvent(webSocketEvent);
  webSocket.setReconnectInterval(2000);

  Serial.println("Robot Ready!");
}

unsigned long lastCheck = 0;

void loop() {
  webSocket.loop();

  // While not connected to the PC, print a status line every 5 seconds
  if (!webSocket.isConnected() && millis() - lastCheck > 5000) {
    lastCheck = millis();
    Serial.print("WiFi: ");
    Serial.print(WiFi.status() == WL_CONNECTED ? "connected" : "NOT connected");
    Serial.print(", signal: ");
    Serial.print(WiFi.RSSI());
    Serial.print(" dBm, server ");
    Serial.print(SERVER_IP);
    Serial.print(" -> TCP test: ");
    WiFiClient test;
    Serial.println(test.connect(SERVER_IP, SERVER_PORT, 2000) ? "OK" : "FAILED");
    test.stop();
  }
}
