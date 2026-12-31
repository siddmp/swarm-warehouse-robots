#ifndef PIDCONTROLLER_H
#define PIDCONTROLLER_H

class PIDController {
  public:
    float Kp, Ki, Kd;
    float error, previousError, integral, derivative;

    PIDController(float p, float i, float d) {
      setConstants(p, i, d);
      reset();
    }

    void setConstants(float p, float i, float d) {
      Kp = p;
      Ki = i;
      Kd = d;
    }

    void reset() {
      error = previousError = integral = derivative = 0;
    }

    float compute(float input, float target = 0) {
      error = target - input;
      integral += error;
      derivative = error - previousError;
      previousError = error;
      return Kp * error + Ki * integral + Kd * derivative;
    }
};

#endif
