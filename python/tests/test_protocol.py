"""
Unity 없이 도는 프로토콜 단위 테스트.
가짜 서버(FakeUnity)가 Unity와 같은 프레이밍으로 응답하게 해서 클라이언트를 검증한다.

    cd python
    .venv\\Scripts\\python -m pytest -q
"""

import json
import socket
import struct
import sys
import threading
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from unity_vehicle_client import BridgeError, UnityVehicleClient  # noqa: E402


def _recv_exact(conn, n):
    buf = b""
    while len(buf) < n:
        chunk = conn.recv(n - len(buf))
        if not chunk:
            raise ConnectionError
        buf += chunk
    return buf


class FakeUnity:
    """요청 type별로 정해 둔 (헤더, payload)를 돌려주는 최소 서버"""

    def __init__(self, replies):
        self.replies = replies
        self.received = []
        self.sock = socket.socket()
        self.sock.bind(("127.0.0.1", 0))
        self.sock.listen(1)
        self.port = self.sock.getsockname()[1]
        threading.Thread(target=self._serve, daemon=True).start()

    def _serve(self):
        conn, _ = self.sock.accept()
        try:
            while True:
                (n,) = struct.unpack("<I", _recv_exact(conn, 4))
                req = json.loads(_recv_exact(conn, n))
                self.received.append(req)
                header, payload = self.replies.get(req["type"], ({"ok": False, "error": "unknown"}, None))
                if payload:
                    header = dict(header, payload_bytes=len(payload))
                body = json.dumps(header).encode()
                conn.sendall(struct.pack("<I", len(body)) + body + (payload or b""))
        except (ConnectionError, OSError):
            pass


STATE = {"ok": True, "type": "state", "sim_time": 0.05, "frame": 5, "mode": "lockstep",
         "px": 1.0, "py": 0.5, "pz": 2.0, "speed": 12.5, "yaw_rate": 3.0,
         "wheel_rpm": [10, 10, 11, 11], "throttle": 0.3, "steering": -0.1, "brake": 0.0}


@pytest.fixture
def client_and_server():
    jpeg = b"\xff\xd8" + bytes(range(256)) * 4 + b"\xff\xd9"
    server = FakeUnity({
        "ping": ({"ok": True, "msg": "pong", "protocol": 2}, None),
        "step": (STATE, None),
        "get_image": ({"ok": True, "type": "image", "width": 4, "height": 4}, jpeg),
        "set_mode": ({"ok": False, "error": "unknown mode: warp"}, None),
    })
    c = UnityVehicleClient(port=server.port, timeout=2)
    assert c.connect()
    yield c, server, jpeg
    c.disconnect()


def test_step_sends_control_and_parses_state(client_and_server):
    c, server, _ = client_and_server
    s = c.step(5, throttle=0.3, steering=-0.1)
    req = server.received[-1]
    assert req == {"type": "step", "n": 5, "apply_control": True,
                   "throttle": 0.3, "steering": -0.1, "brake": 0.0}
    assert s.frame == 5 and s.sim_time == pytest.approx(0.05)
    assert s.position.x == 1.0 and s.speed_kmh == 12.5
    assert s.wheel_rpm == [10, 10, 11, 11]


def test_step_without_inputs_keeps_previous_control(client_and_server):
    c, server, _ = client_and_server
    c.step(3)
    assert server.received[-1] == {"type": "step", "n": 3}


def test_inputs_are_clipped(client_and_server):
    c, server, _ = client_and_server
    c.step(1, throttle=5.0, steering=-9.0, brake=-1.0)
    req = server.received[-1]
    assert (req["throttle"], req["steering"], req["brake"]) == (1.0, -1.0, 0.0)


def test_binary_image_payload_follows_header(client_and_server):
    c, _, jpeg = client_and_server
    header, data = c.get_image_bytes()
    assert header["payload_bytes"] == len(jpeg)
    assert data == jpeg
    # payload를 정확히 다 읽었는지: 다음 요청이 정상 동작해야 프레임이 어긋나지 않은 것
    assert c.step(1).frame == 5


def test_error_response_raises(client_and_server):
    c, _, _ = client_and_server
    with pytest.raises(BridgeError, match="unknown mode"):
        c.set_mode("warp")
