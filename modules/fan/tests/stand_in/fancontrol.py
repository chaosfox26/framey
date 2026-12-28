#!/usr/bin/python3
"""A small stand-in for Valve's fan controller, written for these tests.

It has only the lines that fan-apply.py looks for and enough around them to run.
Valve's own file is not copied into this repository.
"""

import os  # noqa: F401 (the real one has it, and our changes use it)


class Fan:
    def __init__(self, fan_path, config) -> None:
        self.fan_path = fan_path
        self.min_speed = config["fan_min_speed"]
        self.max_speed = config["fan_max_speed"]
        self._reset_hysteresis()
        self.set_speed(self.min_speed)

    def _reset_hysteresis(self):
        self.held = 0

    def set_speed(self, speed) -> None:
        self.fc_speed = min(speed, self.max_speed)
        try:
            with open(self.fan_path + "pwm1", "w", encoding="utf8") as f:
                f.write(str(int(self.fc_speed)))
        except Exception as e:
            print('An exception occurred when attempting to set fan speed: {}'.format(e))

    def get_speed(self):
        return 0

    def get_charge_state(self):
        return False


class Curve:
    output = 0

    def update(self, temp_input, power_input):
        self.output = 20


class Device:
    def __init__(self, base_path, config, fan_max_speed, n_sample_avg) -> None:
        self.sensor_path_input = base_path + config["hwmon_name"] + "/" + config["sensor_name"] + "_input"
        self.nice_name = config["nice_name"]
        self.max_temp = config["max_temp"]
        self.fan_max_speed = fan_max_speed
        self.temp_hysteresis = config["temp_hysteresis"]
        self.n_poll_requests = 1
        self.measured_temp = self.get_temp()
        self.avg_temp = 0
        self.control_temp = 0
        self.prev_control_temp = 0
        self.control_output = 0
        self.controller = Curve()

    def get_temp(self) -> float:
        self.n_poll_requests += 1
        if self.n_poll_requests >= 1:
            try:
                with open(self.sensor_path_input, "r", encoding="utf8") as f:
                    temp = int(f.read().strip()) / 1000
                    self.n_poll_requests = 0
                    return temp
            except Exception as e:
                print('An exception occurred when attempting to read temp: {}'.format(e))
        return self.measured_temp

    def get_avg_temp(self) -> float:
        self.measured_temp = self.avg_temp = self.get_temp()
        return self.avg_temp

    # update this to include hysteresis
    def get_output(self, power_input) -> int:
        if (
            self.avg_temp > self.prev_control_temp
            or self.prev_control_temp - self.avg_temp > self.temp_hysteresis
        ):
            self.control_temp = self.avg_temp
            self.prev_control_temp = self.control_temp
        self.controller.update(self.control_temp, power_input)
        if self.control_temp < self.max_temp:
            self.control_output = max(self.controller.output, 0)
        elif self.control_output != self.fan_max_speed:
            print(
                f"Warning: {self.nice_name} temperature of {self.control_temp:.2f} greater than max {self.max_temp:.2f}! Setting fan to max speed."
            )
            self.control_output = self.fan_max_speed
        return self.control_output


class FanController:
    def loop_read_sensors(self):
        for device in self.devices:
            device.get_avg_temp()

    def loop_control(self):
        self.initialize_log_file()
        while True:
            self.fan.get_speed()
            for _ in range(self.control_loop_ratio):
                self.loop_read_sensors()
            self.fan.get_charge_state()
            for device in self.devices:
                device.get_output(self.power_rail_sensor_sum)
            max_output = max(device.control_output for device in self.devices)
            self.fan.set_speed(max_output)
