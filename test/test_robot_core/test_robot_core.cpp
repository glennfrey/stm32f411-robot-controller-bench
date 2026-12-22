#include <unity.h>

#include <cstring>

#include "robot_core.hpp"

using robot::Controller;
using robot::Fault;
using robot::State;

void setUp() {}
void tearDown() {}

void runRefreshed(Controller& controller, int steps, int16_t left,
                  int16_t right) {
  for (int i = 1; i <= steps; ++i) {
    const uint32_t now = static_cast<uint32_t>(i * 10);
    controller.tick(now);
    if (now % 100 == 0) controller.setVelocity(left, right, now);
  }
}

void test_crc_standard_vector() {
  const char* text = "123456789";
  TEST_ASSERT_EQUAL_HEX16(0x29B1, robot::crc16Ccitt(text, std::strlen(text)));
}

void test_crc_detects_change() {
  const char* original = "VEL,7,100,100";
  const char* changed = "VEL,7,100,101";
  TEST_ASSERT_NOT_EQUAL(robot::crc16Ccitt(original, std::strlen(original)),
                        robot::crc16Ccitt(changed, std::strlen(changed)));
}

void test_boot_state_is_safe() {
  Controller controller;
  const auto s = controller.snapshot();
  TEST_ASSERT_EQUAL(State::kIdle, s.state);
  TEST_ASSERT_EQUAL(Fault::kNone, s.fault);
  TEST_ASSERT_EQUAL(0, s.left_duty_permille);
  TEST_ASSERT_EQUAL(0, s.right_duty_permille);
}

void test_velocity_rejected_while_idle() {
  Controller controller;
  TEST_ASSERT_FALSE(controller.setVelocity(100, 100, 0));
  TEST_ASSERT_EQUAL(State::kIdle, controller.snapshot().state);
}

void test_forward_tracking_with_refreshed_commands() {
  Controller controller;
  TEST_ASSERT_TRUE(controller.arm(0));
  TEST_ASSERT_TRUE(controller.setVelocity(400, 400, 0));
  runRefreshed(controller, 400, 400, 400);
  const auto s = controller.snapshot();
  TEST_ASSERT_EQUAL(State::kRunning, s.state);
  TEST_ASSERT_INT_WITHIN(25, 400, s.left_measured_mm_s);
  TEST_ASSERT_INT_WITHIN(25, 400, s.right_measured_mm_s);
}

void test_differential_tracking() {
  Controller controller;
  controller.arm(0);
  controller.setVelocity(250, 450, 0);
  runRefreshed(controller, 400, 250, 450);
  const auto s = controller.snapshot();
  TEST_ASSERT_INT_WITHIN(30, 250, s.left_measured_mm_s);
  TEST_ASSERT_INT_WITHIN(30, 450, s.right_measured_mm_s);
}

void test_reverse_tracking() {
  Controller controller;
  controller.arm(0);
  controller.setVelocity(-300, -300, 0);
  runRefreshed(controller, 400, -300, -300);
  const auto s = controller.snapshot();
  TEST_ASSERT_INT_WITHIN(30, -300, s.left_measured_mm_s);
  TEST_ASSERT_LESS_THAN(0, s.left_duty_permille);
}

void test_out_of_range_command_does_not_replace_target() {
  Controller controller;
  controller.arm(0);
  TEST_ASSERT_TRUE(controller.setVelocity(100, 100, 0));
  TEST_ASSERT_FALSE(controller.setVelocity(2001, 100, 10));
  TEST_ASSERT_EQUAL(100, controller.snapshot().left_target_mm_s);
}

void test_zero_command_decelerates() {
  Controller controller;
  controller.arm(0);
  controller.setVelocity(400, 400, 0);
  runRefreshed(controller, 200, 400, 400);
  controller.setVelocity(0, 0, 2010);
  runRefreshed(controller, 250, 0, 0);
  TEST_ASSERT_INT_WITHIN(5, 0, controller.snapshot().left_measured_mm_s);
}

void test_command_timeout_enters_fault_and_zeroes_output() {
  Controller controller;
  controller.arm(0);
  controller.setVelocity(300, 300, 0);
  controller.tick(500);
  TEST_ASSERT_EQUAL(State::kRunning, controller.snapshot().state);
  controller.tick(510);
  const auto s = controller.snapshot();
  TEST_ASSERT_EQUAL(State::kFault, s.state);
  TEST_ASSERT_EQUAL(Fault::kCommandTimeout, s.fault);
  TEST_ASSERT_EQUAL(0, s.left_duty_permille);
  TEST_ASSERT_EQUAL(0, s.left_measured_mm_s);
}

void test_estop_is_immediate_and_stop_does_not_clear_it() {
  Controller controller;
  controller.arm(0);
  controller.setVelocity(500, 500, 0);
  controller.tick(10);
  controller.emergencyStop();
  auto s = controller.snapshot();
  TEST_ASSERT_EQUAL(State::kEstop, s.state);
  TEST_ASSERT_EQUAL(0, s.left_duty_permille);
  controller.stop();
  TEST_ASSERT_EQUAL(State::kEstop, controller.snapshot().state);
}

void test_clear_recovers_to_idle_and_allows_rearm() {
  Controller controller;
  controller.arm(0);
  controller.setVelocity(100, 100, 0);
  controller.tick(510);
  TEST_ASSERT_FALSE(controller.setVelocity(100, 100, 520));
  controller.clearFault();
  TEST_ASSERT_EQUAL(State::kIdle, controller.snapshot().state);
  TEST_ASSERT_EQUAL(Fault::kNone, controller.snapshot().fault);
  TEST_ASSERT_TRUE(controller.arm(530));
}

void test_control_period_is_enforced() {
  Controller controller;
  controller.arm(0);
  TEST_ASSERT_FALSE(controller.tick(9));
  TEST_ASSERT_TRUE(controller.tick(10));
}

void test_max_command_is_bounded_and_tracked() {
  Controller controller;
  controller.arm(0);
  TEST_ASSERT_TRUE(controller.setVelocity(2000, -2000, 0));
  runRefreshed(controller, 500, 2000, -2000);
  const auto s = controller.snapshot();
  TEST_ASSERT_LESS_OR_EQUAL(1000, s.left_duty_permille);
  TEST_ASSERT_GREATER_OR_EQUAL(-1000, s.right_duty_permille);
  TEST_ASSERT_INT_WITHIN(40, 2000, s.left_measured_mm_s);
  TEST_ASSERT_INT_WITHIN(40, -2000, s.right_measured_mm_s);
}

int main(int argc, char** argv) {
  (void)argc;
  (void)argv;
  UNITY_BEGIN();
  RUN_TEST(test_crc_standard_vector);
  RUN_TEST(test_crc_detects_change);
  RUN_TEST(test_boot_state_is_safe);
  RUN_TEST(test_velocity_rejected_while_idle);
  RUN_TEST(test_forward_tracking_with_refreshed_commands);
  RUN_TEST(test_differential_tracking);
  RUN_TEST(test_reverse_tracking);
  RUN_TEST(test_out_of_range_command_does_not_replace_target);
  RUN_TEST(test_zero_command_decelerates);
  RUN_TEST(test_command_timeout_enters_fault_and_zeroes_output);
  RUN_TEST(test_estop_is_immediate_and_stop_does_not_clear_it);
  RUN_TEST(test_clear_recovers_to_idle_and_allows_rearm);
  RUN_TEST(test_control_period_is_enforced);
  RUN_TEST(test_max_command_is_bounded_and_tracked);
  return UNITY_END();
}
