#include <Arduino.h>

#include <cstdio>
#include <cstdlib>
#include <cstring>

#include "robot_core.hpp"

namespace {

robot::Controller controller;
char line_buffer[128];
std::size_t line_length = 0;
bool line_overflow = false;
robot::State previous_state = robot::State::kIdle;
uint32_t last_status_ms = 0;
uint32_t last_heartbeat_ms = 0;
bool heartbeat_on = false;

void sendBody(const char* body) {
  const uint16_t crc = robot::crc16Ccitt(body, std::strlen(body));
  Serial.print('$');
  Serial.print(body);
  Serial.print('*');
  char crc_text[5];
  std::snprintf(crc_text, sizeof(crc_text), "%04X", crc);
  Serial.println(crc_text);
}

void sendAck(uint32_t sequence, const char* command, const char* result) {
  char body[96];
  std::snprintf(body, sizeof(body), "ACK,%lu,%s,%s",
                static_cast<unsigned long>(sequence), command, result);
  sendBody(body);
}

bool parseLong(const char* text, long& value) {
  if (text == nullptr || *text == '\0') return false;
  char* end = nullptr;
  value = std::strtol(text, &end, 10);
  return end != text && end != nullptr && *end == '\0';
}

bool parseSequence(char* token, uint32_t& sequence) {
  long value = 0;
  if (!parseLong(token, value) || value < 0) return false;
  sequence = static_cast<uint32_t>(value);
  return true;
}

bool validHexCrc(const char* text) {
  if (std::strlen(text) != 4) return false;
  for (int i = 0; i < 4; ++i) {
    const char c = text[i];
    if (!((c >= '0' && c <= '9') || (c >= 'A' && c <= 'F') ||
          (c >= 'a' && c <= 'f'))) {
      return false;
    }
  }
  return true;
}

bool validCrc(const char* line) {
  if (line[0] != '$') return false;
  const char* star = std::strchr(line, '*');
  if (star == nullptr || star == line + 1 || !validHexCrc(star + 1)) {
    return false;
  }
  const uint16_t actual = robot::crc16Ccitt(
      line + 1, static_cast<std::size_t>(star - (line + 1)));
  const uint16_t expected = static_cast<uint16_t>(std::strtoul(star + 1, nullptr, 16));
  return actual == expected;
}

void processLine(char* line) {
  if (!validCrc(line)) {
    sendAck(0, "FRAME", "CRC_ERROR");
    return;
  }

  char* star = std::strchr(line, '*');
  *star = '\0';
  char* body = line + 1;
  char* save = nullptr;
  char* command = ::strtok_r(body, ",", &save);
  if (command == nullptr) {
    sendAck(0, "FRAME", "EMPTY");
    return;
  }

  uint32_t sequence = 0;
  if (!parseSequence(::strtok_r(nullptr, ",", &save), sequence)) {
    sendAck(0, command, "BAD_SEQUENCE");
    return;
  }

  if (std::strcmp(command, "PING") == 0) {
    char body_out[64];
    std::snprintf(body_out, sizeof(body_out), "PONG,%lu",
                  static_cast<unsigned long>(sequence));
    sendBody(body_out);
    return;
  }
  if (std::strcmp(command, "ARM") == 0) {
    sendAck(sequence, command, controller.arm(millis()) ? "OK" : "REJECTED");
    return;
  }
  if (std::strcmp(command, "VEL") == 0) {
    long left = 0;
    long right = 0;
    if (!parseLong(::strtok_r(nullptr, ",", &save), left) ||
        !parseLong(::strtok_r(nullptr, ",", &save), right) ||
        left < -32768 || left > 32767 || right < -32768 || right > 32767) {
      sendAck(sequence, command, "BAD_VALUE");
      return;
    }
    const bool accepted = controller.setVelocity(static_cast<int16_t>(left),
                                                 static_cast<int16_t>(right), millis());
    sendAck(sequence, command, accepted ? "OK" : "REJECTED");
    return;
  }
  if (std::strcmp(command, "STOP") == 0) {
    controller.stop();
    sendAck(sequence, command, "OK");
    return;
  }
  if (std::strcmp(command, "ESTOP") == 0) {
    controller.emergencyStop();
    sendAck(sequence, command, "OK");
    return;
  }
  if (std::strcmp(command, "CLEAR") == 0) {
    controller.clearFault();
    sendAck(sequence, command, "OK");
    return;
  }
  sendAck(sequence, command, "UNKNOWN_COMMAND");
}

void sendStatus() {
  const robot::Snapshot s = controller.snapshot();
  char body[160];
  std::snprintf(body, sizeof(body),
                "STATUS,%lu,%s,%s,%d,%d,%d,%d,%d,%d",
                static_cast<unsigned long>(millis()), robot::stateName(s.state),
                robot::faultName(s.fault), s.left_target_mm_s,
                s.right_target_mm_s, s.left_measured_mm_s,
                s.right_measured_mm_s, s.left_duty_permille,
                s.right_duty_permille);
  sendBody(body);
}

void consumeSerial() {
  while (Serial.available() > 0) {
    const char c = static_cast<char>(Serial.read());
    if (c == '\r') continue;
    if (c == '\n') {
      if (line_overflow) {
        sendAck(0, "FRAME", "TOO_LONG");
      } else if (line_length > 0) {
        line_buffer[line_length] = '\0';
        processLine(line_buffer);
      }
      line_length = 0;
      line_overflow = false;
      continue;
    }
    if (line_length < sizeof(line_buffer) - 1) {
      line_buffer[line_length++] = c;
    } else {
      line_overflow = true;
    }
  }
}

}  // namespace

void setup() {
  pinMode(PC13, OUTPUT);
  digitalWrite(PC13, HIGH);  // Onboard LED is active-low on this board style.
  Serial.begin(115200);      // USB CDC when built with the supplied settings.
  sendBody("READY,STM32F411,BENCH_SIMULATION,ACTUATORS_DISABLED");
}

void loop() {
  const uint32_t now = millis();
  consumeSerial();
  controller.tick(now);

  const robot::State current_state = controller.snapshot().state;
  if (current_state != previous_state) {
    if (current_state == robot::State::kFault) sendBody("EVENT,COMM_TIMEOUT");
    previous_state = current_state;
  }
  if (now - last_status_ms >= 100) {
    last_status_ms = now;
    sendStatus();
  }
  if (now - last_heartbeat_ms >= 250) {
    last_heartbeat_ms = now;
    heartbeat_on = !heartbeat_on;
    digitalWrite(PC13, heartbeat_on ? LOW : HIGH);
  }
}
