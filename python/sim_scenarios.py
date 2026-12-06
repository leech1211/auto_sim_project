"""
sim_scenarios.py
================
데모·테스트가 함께 쓰는 주행 시나리오.

zigzag 시나리오
  - 0 ~ 2 s : 직진 가속
  - 2 s ~   : 조향을 사인파(0.2 Hz)로 좌우 반복
  - 속도는 간단한 P 제어로 30 km/h 근처 유지
→ 입력이 차량 상태(속도)에 의존하는 폐루프라서, 타이밍이 조금만 어긋나도 결과가 달라진다.
  그래서 "같은 입력 → 같은 결과"를 확인하기에 좋은 시나리오다.
"""

import math
import time
from dataclasses import dataclass
from typing import Callable, List, Tuple

from unity_vehicle_client import UnityVehicleClient, VehicleState
from sim_logger import CsvLogger

DT = 0.01                 # Unity 물리 스텝 (100 Hz)
CONTROL_PERIOD_STEPS = 5  # 제어 주기 = 5 × 10ms = 50ms (20 Hz)


@dataclass
class ZigzagController:
    target_kmh: float = 30.0
    kp: float = 0.05
    steer_amp: float = 0.35
    steer_hz: float = 0.2
    straight_time: float = 2.0

    def __call__(self, t: float, s: VehicleState) -> Tuple[float, float, float]:
        throttle = min(max(self.kp * (self.target_kmh - s.speed_kmh), 0.0), 0.6)
        steering = 0.0
        if t >= self.straight_time:
            steering = self.steer_amp * math.sin(2 * math.pi * self.steer_hz * (t - self.straight_time))
        return throttle, steering, 0.0


@dataclass
class RunResult:
    states: List[VehicleState]
    wall_seconds: float

    @property
    def sim_seconds(self) -> float:
        return self.states[-1].sim_time - self.states[0].sim_time if self.states else 0.0

    @property
    def real_time_factor(self) -> float:
        """시뮬레이션 시간 / 실제 걸린 시간. 1보다 크면 실시간보다 빠름."""
        return self.sim_seconds / self.wall_seconds if self.wall_seconds > 0 else 0.0


def run_lockstep(client: UnityVehicleClient, controller: Callable, duration: float,
                 log_path=None, settle_steps: int = 50) -> RunResult:
    """
    reset_world → lockstep → (정지 상태로 settle) → duration 동안 50ms마다 제어.
    Unity는 step 요청이 올 때만 시간을 진행하므로 Python 계산 시간과 무관하게 결과가 같다.
    """
    client.reset_world()
    client.set_mode("lockstep")
    s = client.step(settle_steps, throttle=0.0, steering=0.0, brake=0.0)  # 서스펜션 안착
    t0 = s.sim_time

    states = []
    logger = CsvLogger(log_path) if log_path else None
    if logger: logger.__enter__()
    wall0 = time.perf_counter()
    try:
        while s.sim_time - t0 < duration - 1e-9:
            thr, steer, brk = controller(s.sim_time - t0, s)
            s = client.step(CONTROL_PERIOD_STEPS, throttle=thr, steering=steer, brake=brk)
            states.append(s)
            if logger: logger.write(s, thr, steer, brk)
    finally:
        if logger: logger.__exit__()
    return RunResult(states, time.perf_counter() - wall0)


def run_realtime(client: UnityVehicleClient, controller: Callable, duration: float,
                 log_path=None, settle_seconds: float = 0.5) -> RunResult:
    """
    (비교용) 예전 방식: Unity는 벽시계대로 계속 돌고, Python은 50ms마다 상태를 읽고 입력을 보낸다.
    Python·렌더링·OS 스케줄링 지연이 그대로 결과에 섞인다.
    """
    client.reset_world()
    client.set_mode("realtime")
    client.set_control(0.0, 0.0, 0.0)
    time.sleep(settle_seconds)
    s = client.get_state()
    t0 = s.sim_time

    states = []
    logger = CsvLogger(log_path) if log_path else None
    if logger: logger.__enter__()
    wall0 = time.perf_counter()
    next_tick = wall0
    try:
        while s.sim_time - t0 < duration:
            thr, steer, brk = controller(s.sim_time - t0, s)
            client.set_control(thr, steer, brk)
            next_tick += CONTROL_PERIOD_STEPS * DT
            time.sleep(max(0.0, next_tick - time.perf_counter()))
            s = client.get_state()
            states.append(s)
            if logger: logger.write(s, thr, steer, brk)
    finally:
        if logger: logger.__exit__()
    return RunResult(states, time.perf_counter() - wall0)
