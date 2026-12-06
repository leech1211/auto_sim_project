"""
unity_vehicle_client.py
========================
Unity SimBridgeHost(TCP 9090)용 Python 클라이언트 (AirSim 스타일 API).

프로토콜 v2
    요청 : [4바이트 LE 길이][UTF-8 JSON]
    응답 : [4바이트 LE 길이][UTF-8 JSON] (+ "payload_bytes": N 이면 뒤에 N바이트 원시 데이터)

두 가지 진행 방식
    realtime : Unity가 스스로 시간을 진행 (기존 방식). set_control()로 입력만 넣는다.
    lockstep : step(n)을 보낼 때만 n × dt(기본 10ms) 진행. 같은 입력 → 같은 결과.

사용 예시 (lockstep):
    from unity_vehicle_client import UnityVehicleClient
    with UnityVehicleClient() as c:
        c.reset_world()
        c.set_mode("lockstep")
        for _ in range(100):
            s = c.step(n=5, throttle=0.3, steering=0.0)   # 50ms 진행
            print(s.sim_time, s.speed_kmh)
"""

import json
import socket
import struct
import base64
from dataclasses import dataclass, field
from typing import List, Optional, Tuple

import numpy as np

PROTOCOL_VERSION = 2


# ─────────────────────────────────────────────
#  데이터 클래스
# ─────────────────────────────────────────────

@dataclass
class Vector3:
    x: float = 0.0
    y: float = 0.0
    z: float = 0.0

    def __repr__(self):
        return f"({self.x:.3f}, {self.y:.3f}, {self.z:.3f})"

    def to_numpy(self):
        return np.array([self.x, self.y, self.z], dtype=np.float64)

    @classmethod
    def from_prefix(cls, d: dict, p: str) -> "Vector3":
        return cls(d.get(p + "x", 0.0), d.get(p + "y", 0.0), d.get(p + "z", 0.0))


@dataclass
class VehicleState:
    """
    좌표계: Unity 월드 (왼손, Y-up). 차체 좌표계는 x=오른쪽, y=위, z=전방.
    """
    sim_time:         float   = 0.0      # s, 시뮬레이션 시간 (frame × dt)
    frame:            int     = 0        # 진행한 물리 스텝 수
    mode:             str     = ""
    position:         Vector3 = field(default_factory=Vector3)   # m
    rotation:         Vector3 = field(default_factory=Vector3)   # deg (Euler)
    velocity:         Vector3 = field(default_factory=Vector3)   # m/s, 월드
    local_velocity:   Vector3 = field(default_factory=Vector3)   # m/s, 차체
    local_accel:      Vector3 = field(default_factory=Vector3)   # m/s², 차체
    yaw_rate:         float   = 0.0      # deg/s (+: 우회전)
    steer_angle:      float   = 0.0      # deg, 실제 앞바퀴 조향각
    wheel_rpm:        List[float] = field(default_factory=lambda: [0.0] * 4)  # FL, FR, RL, RR
    speed_kmh:        float   = 0.0
    throttle:         float   = 0.0      # 실제로 적용된 입력
    steering:         float   = 0.0
    brake:            float   = 0.0
    is_colliding:     bool    = False
    collision_object: str     = ""

    @classmethod
    def from_dict(cls, d: dict) -> "VehicleState":
        return cls(
            sim_time       = d.get("sim_time", 0.0),
            frame          = d.get("frame", 0),
            mode           = d.get("mode", ""),
            position       = Vector3.from_prefix(d, "p"),
            rotation       = Vector3.from_prefix(d, "r"),
            velocity       = Vector3.from_prefix(d, "v"),
            local_velocity = Vector3.from_prefix(d, "lv"),
            local_accel    = Vector3.from_prefix(d, "a"),
            yaw_rate       = d.get("yaw_rate", 0.0),
            steer_angle    = d.get("steer_angle", 0.0),
            wheel_rpm      = list(d.get("wheel_rpm", [0.0] * 4)),
            speed_kmh      = d.get("speed", 0.0),
            throttle       = d.get("throttle", 0.0),
            steering       = d.get("steering", 0.0),
            brake          = d.get("brake", 0.0),
            is_colliding     = d.get("collision", False),
            collision_object = d.get("collision_object", ""),
        )


class BridgeError(RuntimeError):
    """Unity가 {"ok": false, "error": ...}를 돌려준 경우"""


# ─────────────────────────────────────────────
#  클라이언트
# ─────────────────────────────────────────────

class UnityVehicleClient:

    def __init__(self, host: str = "127.0.0.1", port: int = 9090, timeout: float = 5.0):
        self.host    = host
        self.port    = port
        self.timeout = timeout
        self._sock: Optional[socket.socket] = None

    # ── 연결 관리 ──────────────────────────────

    def connect(self) -> bool:
        """Unity에 연결. 성공 시 True."""
        try:
            self._sock = socket.create_connection((self.host, self.port), timeout=self.timeout)
            self._sock.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)  # 작은 메시지 지연 제거
            resp = self._call({"type": "ping"})
            if resp.get("protocol", 1) != PROTOCOL_VERSION:
                print(f"[UnityVehicleClient] ⚠ 프로토콜 버전 불일치: Unity={resp.get('protocol', 1)}, "
                      f"Python={PROTOCOL_VERSION}")
            return True
        except Exception as e:
            print(f"[UnityVehicleClient] 연결 실패: {e}")
            self._sock = None
            return False

    def disconnect(self):
        if self._sock:
            try:
                self._sock.close()
            finally:
                self._sock = None

    def __enter__(self):
        if not self.connect():
            raise ConnectionError(f"Unity({self.host}:{self.port})에 연결할 수 없습니다. Play 중인지 확인하세요.")
        return self

    def __exit__(self, *_):
        self.disconnect()

    # ── 시뮬레이션 진행 (v2) ─────────────────────

    def get_info(self) -> dict:
        """모드, dt, sim_time, 씬 이름 등"""
        return self._call({"type": "get_info"})

    def set_mode(self, mode: str) -> dict:
        """'lockstep' 또는 'realtime'"""
        return self._call({"type": "set_mode", "mode": mode})

    def step(self, n: int = 1,
             throttle: Optional[float] = None,
             steering: Optional[float] = None,
             brake: Optional[float] = None) -> VehicleState:
        """
        (lockstep 전용) 제어 입력을 넣고 물리를 n 스텝 진행한 뒤의 상태를 반환.
        입력을 하나도 주지 않으면 직전 입력을 유지한다.
        """
        payload = {"type": "step", "n": int(n)}
        if throttle is not None or steering is not None or brake is not None:
            payload.update(
                apply_control=True,
                throttle=_clip(throttle or 0.0, -1, 1),
                steering=_clip(steering or 0.0, -1, 1),
                brake=_clip(brake or 0.0, 0, 1),
            )
        return VehicleState.from_dict(self._call(payload))

    def reset_world(self, timeout: float = 20.0) -> VehicleState:
        """씬을 다시 로드해 완전히 같은 초기 상태로 되돌린다 (sim_time = 0)."""
        return VehicleState.from_dict(self._call({"type": "reset_world"}, timeout=timeout))

    # ── 차량 제어 API (realtime) ─────────────────

    def set_control(self, throttle: float = 0.0, steering: float = 0.0, brake: float = 0.0) -> bool:
        """
        - throttle : -1.0(후진) ~ 1.0(전진)
        - steering : -1.0(왼쪽) ~ 1.0(오른쪽)
        - brake    :  0.0 ~ 1.0
        """
        self._call({
            "type": "control",
            "throttle": _clip(throttle, -1, 1),
            "steering": _clip(steering, -1, 1),
            "brake":    _clip(brake, 0, 1),
        })
        return True

    def set_throttle(self, value: float) -> bool:
        return self.set_control(throttle=value)

    def set_steering(self, value: float) -> bool:
        return self.set_control(steering=value)

    def brake(self, value: float = 1.0) -> bool:
        return self.set_control(brake=value)

    def stop(self) -> bool:
        return self.set_control(throttle=0.0, steering=0.0, brake=1.0)

    def enable_keyboard_mode(self) -> bool:
        self._call({"type": "keyboard_mode"})
        return True

    # ── 상태 읽기 ───────────────────────────────

    def get_state(self) -> VehicleState:
        return VehicleState.from_dict(self._call({"type": "get_state"}))

    def get_position(self) -> Vector3:
        return self.get_state().position

    def get_speed_kmh(self) -> float:
        return self.get_state().speed_kmh

    def is_colliding(self) -> bool:
        return self.get_state().is_colliding

    # ── 카메라 ──────────────────────────────────

    def get_image_bytes(self) -> Tuple[dict, bytes]:
        """JPEG 원시 바이트를 바이너리 프레임으로 받는다 (base64 없음). (헤더, jpeg) 반환."""
        header, payload = self._request({"type": "get_image", "binary": True})
        _raise_if_error(header)
        return header, payload or b""

    def get_image(self) -> Optional[np.ndarray]:
        """카메라 이미지를 (H, W, 3) BGR 배열로. OpenCV 필요: pip install opencv-python"""
        _, jpg = self.get_image_bytes()
        try:
            import cv2
        except ImportError:
            print("[get_image] OpenCV 없음: pip install opencv-python")
            return None
        return cv2.imdecode(np.frombuffer(jpg, dtype=np.uint8), cv2.IMREAD_COLOR)

    def get_image_base64(self) -> bytes:
        """(하위 호환) 예전 방식: JSON 안의 base64 문자열로 받기"""
        resp = self._call({"type": "get_image"})
        return base64.b64decode(resp["data"])

    # ── 리셋 ────────────────────────────────────

    def reset_vehicle(self, position: tuple = (0, 0.5, 0), rotation: tuple = (0, 0, 0)) -> bool:
        """위치만 옮기는 가벼운 리셋 (바퀴 내부 상태는 남음 → 재현성 필요하면 reset_world)."""
        self._call({
            "type": "reset",
            "px": position[0], "py": position[1], "pz": position[2],
            "rx": rotation[0], "ry": rotation[1], "rz": rotation[2],
        })
        return True

    # ── 저수준 통신 ─────────────────────────────

    def _call(self, payload: dict, timeout: Optional[float] = None) -> dict:
        header, _ = self._request(payload, timeout)
        _raise_if_error(header)
        return header

    def _request(self, payload: dict, timeout: Optional[float] = None) -> Tuple[dict, Optional[bytes]]:
        if self._sock is None:
            raise ConnectionError("연결되지 않음. connect()를 먼저 호출하세요.")
        self._sock.settimeout(timeout or self.timeout)
        try:
            body = json.dumps(payload).encode("utf-8")
            self._sock.sendall(struct.pack("<I", len(body)) + body)
            header = json.loads(self._recv_frame().decode("utf-8"))
            extra = header.get("payload_bytes", 0)
            payload_bytes = self._recv_exact(extra) if extra else None
            return header, payload_bytes
        finally:
            self._sock.settimeout(self.timeout)

    def _recv_frame(self) -> bytes:
        (n,) = struct.unpack("<I", self._recv_exact(4))
        return self._recv_exact(n)

    def _recv_exact(self, n: int) -> bytes:
        buf = bytearray()
        while len(buf) < n:
            chunk = self._sock.recv(n - len(buf))
            if not chunk:
                raise ConnectionError("서버 연결이 끊겼습니다.")
            buf.extend(chunk)
        return bytes(buf)


def _clip(v: float, lo: float, hi: float) -> float:
    return float(min(max(v, lo), hi))


def _raise_if_error(resp: dict):
    if not resp.get("ok", False):
        raise BridgeError(resp.get("error", "unknown error"))
