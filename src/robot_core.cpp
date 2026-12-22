#include "robot_core.hpp"

namespace robot {

Controller::Controller()
    : state_(State::kIdle),
      fault_(Fault::kNone),
      left_target_(0),
      right_target_(0),
      left_measured_(0.0f),
      right_measured_(0.0f),
      left_duty_(0.0f),
      right_duty_(0.0f),
      left_integrator_(0.0f),
      right_integrator_(0.0f),
      last_tick_ms_(0),
      last_velocity_ms_(0) {}

uint16_t crc16Ccitt(const char* data, std::size_t length) {
  uint16_t crc = 0xFFFFu;
  for (std::size_t i = 0; i < length; ++i) {
    crc ^= static_cast<uint16_t>(static_cast<uint8_t>(data[i])) << 8;
    for (int bit = 0; bit < 8; ++bit) {
      crc = (crc & 0x8000u) ? static_cast<uint16_t>((crc << 1) ^ 0x1021u)
                            : static_cast<uint16_t>(crc << 1);
    }
  }
  return crc;
}

const char* stateName(State state) {
  switch (state) {
    case State::kIdle: return "IDLE";
    case State::kRunning: return "RUN";
    case State::kEstop: return "ESTOP";
    case State::kFault: return "FAULT";
  }
  return "UNKNOWN";
}

const char* faultName(Fault fault) {
  switch (fault) {
    case Fault::kNone: return "NONE";
    case Fault::kCommandTimeout: return "COMM_TIMEOUT";
  }
  return "UNKNOWN";
}

float Controller::clamp(float value, float low, float high) {
  return value < low ? low : (value > high ? high : value);
}

int16_t Controller::rounded(float value) {
  return static_cast<int16_t>(value >= 0.0f ? value + 0.5f : value - 0.5f);
}

bool Controller::arm(uint32_t now_ms) {
  if (state_ != State::kIdle || fault_ != Fault::kNone) return false;
  haltMotion();
  state_ = State::kRunning;
  last_velocity_ms_ = now_ms;
  last_tick_ms_ = now_ms;
  return true;
}

bool Controller::setVelocity(int16_t left_mm_s, int16_t right_mm_s,
                             uint32_t now_ms) {
  if (state_ != State::kRunning || fault_ != Fault::kNone) return false;
  if (left_mm_s < -kMaxSpeedMmS || left_mm_s > kMaxSpeedMmS ||
      right_mm_s < -kMaxSpeedMmS || right_mm_s > kMaxSpeedMmS) {
    return false;
  }
  left_target_ = left_mm_s;
  right_target_ = right_mm_s;
  last_velocity_ms_ = now_ms;
  return true;
}

void Controller::haltMotion() {
  left_target_ = 0;
  right_target_ = 0;
  left_measured_ = 0.0f;
  right_measured_ = 0.0f;
  left_duty_ = 0.0f;
  right_duty_ = 0.0f;
  left_integrator_ = 0.0f;
  right_integrator_ = 0.0f;
}

void Controller::stop() {
  if (state_ == State::kRunning || state_ == State::kIdle) {
    state_ = State::kIdle;
  }
  haltMotion();
}

void Controller::emergencyStop() {
  state_ = State::kEstop;
  haltMotion();
}

void Controller::clearFault() {
  fault_ = Fault::kNone;
  state_ = State::kIdle;
  haltMotion();
}

void Controller::updateWheel(float target, float& measured, float& duty,
                             float& integrator) {
  constexpr float kDt = 0.01f;
  constexpr float kKp = 0.90f;
  constexpr float kKi = 1.80f;
  constexpr float kAntiWindup = 2.0f;
  constexpr float kPlantAlpha = 0.18f;
  const float target_norm = target / static_cast<float>(kMaxSpeedMmS);
  const float measured_norm = measured / static_cast<float>(kMaxSpeedMmS);
  const float error = target_norm - measured_norm;
  const float unsaturated = kKp * error + integrator;
  const float output = clamp(unsaturated, -1.0f, 1.0f);
  integrator += (kKi * error + kAntiWindup * (output - unsaturated)) * kDt;
  integrator = clamp(integrator, -1.0f, 1.0f);
  duty = output;
  // Stage-1 simulated motor plant. Replace with measured encoder feedback and
  // a real motor-driver output only during a later, explicitly tested stage.
  measured += kPlantAlpha * (duty * static_cast<float>(kMaxSpeedMmS) - measured);
}

bool Controller::tick(uint32_t now_ms) {
  if (static_cast<uint32_t>(now_ms - last_tick_ms_) < kControlPeriodMs) {
    return false;
  }
  last_tick_ms_ = now_ms;

  if (state_ == State::kRunning &&
      static_cast<uint32_t>(now_ms - last_velocity_ms_) > kCommandTimeoutMs) {
    fault_ = Fault::kCommandTimeout;
    state_ = State::kFault;
    haltMotion();
    return true;
  }

  if (state_ != State::kRunning) return true;
  updateWheel(left_target_, left_measured_, left_duty_, left_integrator_);
  updateWheel(right_target_, right_measured_, right_duty_, right_integrator_);
  return true;
}

Snapshot Controller::snapshot() const {
  return Snapshot{state_, fault_, left_target_, right_target_,
                  rounded(left_measured_), rounded(right_measured_),
                  rounded(left_duty_ * 1000.0f),
                  rounded(right_duty_ * 1000.0f)};
}

}  // namespace robot
