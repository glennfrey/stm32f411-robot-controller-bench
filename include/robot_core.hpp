#pragma once

#include <cstddef>
#include <cstdint>

namespace robot {

enum class State : uint8_t { kIdle, kRunning, kEstop, kFault };
enum class Fault : uint8_t { kNone, kCommandTimeout };

struct Snapshot {
  State state;
  Fault fault;
  int16_t left_target_mm_s;
  int16_t right_target_mm_s;
  int16_t left_measured_mm_s;
  int16_t right_measured_mm_s;
  int16_t left_duty_permille;
  int16_t right_duty_permille;
};

uint16_t crc16Ccitt(const char* data, std::size_t length);
const char* stateName(State state);
const char* faultName(Fault fault);

class Controller {
 public:
  static constexpr int16_t kMaxSpeedMmS = 2000;
  static constexpr uint32_t kCommandTimeoutMs = 500;
  static constexpr uint32_t kControlPeriodMs = 10;

  Controller();

  bool arm(uint32_t now_ms);
  bool setVelocity(int16_t left_mm_s, int16_t right_mm_s, uint32_t now_ms);
  void stop();
  void emergencyStop();
  void clearFault();

  // Advances one 10 ms control/simulation step when the period has elapsed.
  // Returns true when a step ran and false when called before the next period.
  bool tick(uint32_t now_ms);
  Snapshot snapshot() const;

 private:
  static float clamp(float value, float low, float high);
  static int16_t rounded(float value);
  void haltMotion();
  void updateWheel(float target, float& measured, float& duty,
                   float& integrator);

  State state_;
  Fault fault_;
  int16_t left_target_;
  int16_t right_target_;
  float left_measured_;
  float right_measured_;
  float left_duty_;
  float right_duty_;
  float left_integrator_;
  float right_integrator_;
  uint32_t last_tick_ms_;
  uint32_t last_velocity_ms_;
};

}  // namespace robot
