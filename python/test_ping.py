"""Unity 연결 확인 + 현재 상태 출력 (Unity Play 중이어야 함)"""

import sys

from unity_vehicle_client import UnityVehicleClient


def main():
    client = UnityVehicleClient(host="127.0.0.1", port=9090)

    print("Unity에 연결 시도 중...")
    if not client.connect():
        print("❌ 연결 실패 — Unity가 Play 상태인지 확인하세요")
        sys.exit(1)
    print("연결 성공!")

    info = client.get_info()
    print(f"[브리지]   protocol={info['protocol']} mode={info['mode']} dt={info['dt']} "
          f"scene={info['scene']} camera={info['has_camera']}")

    s = client.get_state()
    print(f"[시간]     sim_time={s.sim_time:.3f}s  frame={s.frame}")
    print(f"[위치]     {s.position}   [회전] {s.rotation}")
    print(f"[속도]     {s.speed_kmh:.2f} km/h   차체속도={s.local_velocity}   가속도={s.local_accel}")
    print(f"[거동]     yaw_rate={s.yaw_rate:.2f} deg/s  조향각={s.steer_angle:.2f}°  wheel_rpm={s.wheel_rpm}")
    print(f"[제어]     throttle={s.throttle:.2f}  steering={s.steering:.2f}  brake={s.brake:.2f}")
    print(f"[충돌]     {s.is_colliding}  (대상: {s.collision_object or '없음'})")

    client.disconnect()


if __name__ == "__main__":
    main()
