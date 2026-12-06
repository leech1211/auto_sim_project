"""
sim_logger.py
=============
매 step의 (sim_time, 입력, 상태)를 CSV 한 줄로 기록한다.
그래프·튜닝·회귀 비교가 모두 이 로그에서 출발한다. (Phase 3에서 MCAP으로 확장 예정)

    with CsvLogger("output/run.csv") as log:
        s = client.step(5, throttle=0.3)
        log.write(s, cmd_throttle=0.3, cmd_steering=0.0, cmd_brake=0.0)
"""

import csv
from pathlib import Path
from typing import Optional

from unity_vehicle_client import VehicleState

COLUMNS = [
    "sim_time", "frame",
    "cmd_throttle", "cmd_steering", "cmd_brake",          # Python이 보낸 명령
    "px", "py", "pz", "rx", "ry", "rz",                    # 자세
    "vx", "vy", "vz", "lvx", "lvy", "lvz",                 # 속도 (월드 / 차체)
    "ax", "ay", "az",                                      # 가속도 (차체)
    "yaw_rate", "steer_angle", "speed_kmh",
    "rpm_fl", "rpm_fr", "rpm_rl", "rpm_rr",
    "throttle", "steering", "brake",                       # 실제 적용된 입력
    "collision",
]


def state_to_row(s: VehicleState, cmd_throttle=0.0, cmd_steering=0.0, cmd_brake=0.0) -> dict:
    return {
        "sim_time": s.sim_time, "frame": s.frame,
        "cmd_throttle": cmd_throttle, "cmd_steering": cmd_steering, "cmd_brake": cmd_brake,
        "px": s.position.x, "py": s.position.y, "pz": s.position.z,
        "rx": s.rotation.x, "ry": s.rotation.y, "rz": s.rotation.z,
        "vx": s.velocity.x, "vy": s.velocity.y, "vz": s.velocity.z,
        "lvx": s.local_velocity.x, "lvy": s.local_velocity.y, "lvz": s.local_velocity.z,
        "ax": s.local_accel.x, "ay": s.local_accel.y, "az": s.local_accel.z,
        "yaw_rate": s.yaw_rate, "steer_angle": s.steer_angle, "speed_kmh": s.speed_kmh,
        "rpm_fl": s.wheel_rpm[0], "rpm_fr": s.wheel_rpm[1],
        "rpm_rl": s.wheel_rpm[2], "rpm_rr": s.wheel_rpm[3],
        "throttle": s.throttle, "steering": s.steering, "brake": s.brake,
        "collision": int(s.is_colliding),
    }


class CsvLogger:
    def __init__(self, path):
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self._f = None
        self._w: Optional[csv.DictWriter] = None
        self.rows = 0

    def __enter__(self):
        self._f = open(self.path, "w", newline="", encoding="utf-8")
        self._w = csv.DictWriter(self._f, fieldnames=COLUMNS)
        self._w.writeheader()
        return self

    def write(self, s: VehicleState, cmd_throttle=0.0, cmd_steering=0.0, cmd_brake=0.0):
        # repr 수준 정밀도로 기록 → 두 실행의 값을 "완전히 같은지" 비교할 수 있다
        self._w.writerow(state_to_row(s, cmd_throttle, cmd_steering, cmd_brake))
        self.rows += 1

    def __exit__(self, *_):
        if self._f:
            self._f.close()
