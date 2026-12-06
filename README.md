# 🚗 Mini SDV Lab — Unity Vehicle Simulation

Unity로 만든 가벼운 주행 시뮬레이터 위에 **가상 ECU · 차량 네트워크(CAN/SOME-IP) · ADAS · 시나리오 검증 · OTA**를 단계적으로 쌓아 올리는 개인 SDV 프로젝트입니다.

AirSim이 PC에서 버벅여서 Unity로 옮긴 데서 시작했습니다. AirSim과 비슷한 Python API로 Unity의 WheelCollider 차량을 제어하고 상태와 카메라 이미지를 받아올 수 있습니다.

- 개발 블로그: https://blog.naver.com/cacu1211

---

## 🗺️ 로드맵

| Phase | 내용 | 상태 |
| --- | --- | --- |
| 0-A | 저장소 정리 (git 추적 대상 정리, 폴더 구조, README) | ✅ |
| 0-B | Bridge 고도화 (sim_time, 100Hz, Lockstep, 바이너리 이미지, CSV 로거) | ✅ |
| 0-C | **WFC(Wave Function Collapse) 자동 맵 생성** + 웨이포인트 추출 | 🔄 다음 |
| 1 | 경로 생성 + 제어(Pure Pursuit/Stanley) + 차량 캘리브레이션(System Identification) | 📋 |
| 2 | 가상 ECU & 차량 네트워크 (DBC, CAN, SOME/IP, UDS) | 📋 |
| 3 | 센서 & 데이터 파이프라인 (Camera, LiDAR, MCAP, OpenCV) | 📋 |
| 4 | ADAS (ACC/AEB/LKA) + Fault Injection | 📋 |
| 5 | 시나리오 기반 검증 자동화 | 📋 |
| 6 | SDV: Vehicle API(VSS) & OTA | 📋 |

### 지금까지 된 것
- [x] WheelCollider 차량 (후륜구동, 4륜 제동) + 키보드 ↔ Python 제어 전환
- [x] TCP 서버(9090) / WebSocket 서버(9091) + AirSim 스타일 Python 클라이언트
- [x] `control` · `get_state` · `reset` · `get_image` · `ping` 명령, 상태 읽기 확인
- [x] **Lockstep 모드**: Python이 `step(n)`으로 시간을 진행 → 같은 입력이면 비트 단위로 같은 결과, 실시간 대비 약 12배 속도
- [x] 100Hz 물리, `sim_time`/`frame` 타임스탬프, yaw rate·가속도·조향각·휠 rpm 상태, 바이너리 이미지 전송, CSV 로거
- [x] 차량 추적 카메라, Kenney 도로 타일 에셋
- [ ] WFC(Wave Function Collapse)로 Kenney 도로 타일 자동 배치 → 맵과 주행 경로 자동 생성 (진행 중)

---

## 🏗️ 프로젝트 구조

```
My project/
├── Assets/                         # Unity 원본 에셋 (git 추적)
│   ├── Scripts/
│   │   ├── Vehicle/VehicleController.cs        # WheelCollider 차량 물리 + 제어 (Plant)
│   │   ├── Sim/SimulationClock.cs              # sim_time · Realtime/Lockstep 진행
│   │   ├── Bridge/SimBridgeHost.cs             # 씬이 바뀌어도 살아 있는 브리지 본체 (명령 처리)
│   │   ├── Bridge/TcpBridgeServer.cs           # TCP 전송 계층 (포트 9090, 길이-접두 프레이밍)
│   │   ├── Bridge/BridgeProtocol.cs            # 요청/응답 형식, JSON 빌더
│   │   ├── Bridge/VehicleServer.cs             # 씬의 차량·카메라를 Host에 등록
│   │   ├── Bridge/VehicleWebSocketServer.cs    # WebSocket 서버 (포트 9091)
│   │   ├── Sensors/CameraCapture.cs            # 카메라 JPEG 캡처
│   │   ├── CameraRig/CarFollowCamera.cs        # 차량 추적 카메라
│   │   └── Editor/
│   │       ├── VehicleSetupEditor.cs           # Tools > Setup Free Racing Car
│   │       └── DocScreenshotTool.cs            # Tools > Docs > Capture … (개발 기록용)
│   ├── Scenes/SampleScene.unity
│   ├── Kenny/                      # Kenney City/Racing kit (FBX만 유지)
│   └── ARCADE - FREE Racing Car/   # 차량 에셋
├── Packages/                       # 패키지 목록 (manifest.json, packages-lock.json)
├── ProjectSettings/                # 프로젝트 설정 (물리, 입력, 품질 …)
├── python/                         # Python 클라이언트 (Unity가 임포트하지 않도록 Assets 밖)
│   ├── unity_vehicle_client.py     # 클라이언트 (step, set_mode, reset_world, get_image_bytes …)
│   ├── sim_logger.py               # CSV 로거
│   ├── sim_scenarios.py            # 지그재그 시나리오, lockstep/realtime 실행기
│   ├── test_ping.py                # 연결 확인
│   ├── demo_zigzag.py              # Lockstep 지그재그 주행 + 그래프
│   ├── check_determinism.py        # 같은 입력 2회 실행 → 결과 비교 (결정성 검증)
│   ├── bench_image.py              # base64 vs 바이너리 이미지 전송 비교
│   ├── tests/                      # Unity 없이 도는 프로토콜 단위 테스트 (pytest)
│   └── requirements.txt
└── Docs/screenshots/               # 개발 기록용 스크린샷
```

### git에 올리는 것 / 올리지 않는 것

| 올림 | 올리지 않음 (자동 생성·개인 설정) |
| --- | --- |
| `Assets/` (에셋 + `.meta`) | `Library/` (임포트 캐시, 수 GB까지 커짐) |
| `Packages/manifest.json`, `packages-lock.json` | `Temp/`, `Logs/`, `obj/`, `Build/` |
| `ProjectSettings/` | `UserSettings/` (내 에디터 레이아웃 등) |
| `python/*.py`, `requirements.txt` | `*.csproj`, `*.sln`, `.vs/`, `.idea/`, `.vscode/` |
| `Docs/` | `python/.venv/`, `__pycache__/`, 수집 데이터(`python/data/`, `*.mcap`) |

> `.meta` 파일은 꼭 함께 올려야 합니다. 에셋의 GUID가 들어 있어서, 빠지면 씬과 프리팹의 참조가 깨집니다.

---

## 🚀 시작하기

### Unity
1. Unity **2022.3.16f1**로 프로젝트 폴더를 엽니다. (첫 실행 시 `Library/`를 새로 만드느라 몇 분 걸립니다.)
2. `Assets/Scenes/SampleScene.unity`를 열고 ▶ Play
3. Console에서 서버 시작 메시지를 확인합니다.

```
[VehicleServer] TCP 서버 시작 — 포트 9090
```

### Python
```powershell
cd python
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
python test_ping.py
```

---

## ⌨️ 키보드 제어

| 키 | 동작 |
|----|------|
| ↑ / W | 전진 |
| ↓ / S | 후진 |
| ← / A | 좌회전 |
| → / D | 우회전 |
| Space | 브레이크 |

> Python이 `set_control()`을 호출하면 외부 제어 모드로 바뀝니다. `enable_keyboard_mode()`로 키보드 제어로 돌아갈 수 있습니다.

---

## 🔌 통신 프로토콜

**TCP (기본)** — 포트 9090, 프로토콜 v2
```
요청: [4바이트 Little-Endian 길이][UTF-8 JSON]
응답: [4바이트 Little-Endian 길이][UTF-8 JSON] (+ "payload_bytes": N 이면 뒤에 N바이트 원시 데이터)
```

**WebSocket** — 포트 9091 (`ws://localhost:9091`, Python WS 클라이언트는 아직 없음)

### 명령 예시
```json
{"type": "control", "throttle": 0.5, "steering": -0.3, "brake": 0.0}
{"type": "get_state"}
{"type": "get_image"}
{"type": "reset", "px": 0, "py": 0.5, "pz": 0, "rx": 0, "ry": 0, "rz": 0}
{"type": "ping"}
{"type": "get_info"}
{"type": "set_mode", "mode": "lockstep"}
{"type": "step", "n": 5, "apply_control": true, "throttle": 0.3, "steering": 0.1, "brake": 0.0}
{"type": "reset_world"}
{"type": "get_image", "binary": true}
```

| 명령 | 설명 |
| --- | --- |
| `set_mode` | `realtime`(Unity가 스스로 진행, 키보드 주행) / `lockstep`(step 요청 때만 진행) |
| `step` | (lockstep) 입력 반영 → 물리 n × 10ms 진행 → 상태 응답 |
| `reset_world` | 씬을 다시 로드해 완전히 같은 초기 상태로 (sim_time = 0) |
| `get_image` | `binary: true`면 JPEG을 base64 없이 바로 전송 |

### Python 예시
```python
from unity_vehicle_client import UnityVehicleClient

with UnityVehicleClient() as c:
    c.reset_world()
    c.set_mode("lockstep")
    for _ in range(200):                                  # 200 × 50ms = 10초
        s = c.step(5, throttle=0.3, steering=0.0)
        print(f"{s.sim_time:.2f}s  {s.speed_kmh:.1f} km/h  yaw={s.yaw_rate:.1f}°/s")
    c.set_mode("realtime")
```

---

## 🛠️ 개발 환경
- **Unity** 2022.3.16f1 (Built-in Render Pipeline)
- **Python** 3.12
- **에셋** ARCADE - FREE Racing Car, Kenney City Kit (Roads), Kenney Racing Kit
- **IDE** VS Code / Rider
