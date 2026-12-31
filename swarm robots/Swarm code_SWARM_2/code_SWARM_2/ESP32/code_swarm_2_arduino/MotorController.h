#ifndef MOTORCONTROLLER_H
#define MOTORCONTROLLER_H

#include <Arduino.h>

class MotorController {
  private:
    int m1a, m1b, m2a, m2b;
    int pwmA, pwmB;

  public:
    MotorController(int _m1a, int _m1b, int _m2a, int _m2b, int _pwmA, int _pwmB)
      : m1a(_m1a), m1b(_m1b), m2a(_m2a), m2b(_m2b), pwmA(_pwmA), pwmB(_pwmB) {}

    void init() {
      pinMode(m1a, OUTPUT);
      pinMode(m1b, OUTPUT);
      pinMode(m2a, OUTPUT);
      pinMode(m2b, OUTPUT);
    }

    void setPWM(int left, int right) {
      ledcWrite(pwmA, right);
      ledcWrite(pwmB, left);
    }

    void move(char cmd) {
      switch (cmd) {
        case 'f': forward(); break;
        case 'b': backward(); break;
        case 'l': left(); break;
        case 'r': right(); break;
        case 's': stop(); break;
      }
    }

    void forward() {
      digitalWrite(m1a, HIGH); digitalWrite(m1b, LOW);
      digitalWrite(m2a, HIGH); digitalWrite(m2b, LOW);
    }

    void backward() {
      digitalWrite(m1a, LOW); digitalWrite(m1b, HIGH);
      digitalWrite(m2a, LOW); digitalWrite(m2b, HIGH);
    }

    void left() {
      digitalWrite(m1a, HIGH); digitalWrite(m1b, LOW);
      digitalWrite(m2a, LOW);  digitalWrite(m2b, HIGH);
    }

    void right() {
      digitalWrite(m1a, LOW);  digitalWrite(m1b, HIGH);
      digitalWrite(m2a, HIGH); digitalWrite(m2b, LOW);
    }

    void stop() {
      digitalWrite(m1a, LOW); digitalWrite(m1b, LOW);
      digitalWrite(m2a, LOW); digitalWrite(m2b, LOW);
    }
};

#endif
