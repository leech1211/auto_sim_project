"""
demo_zigzag.py — Lockstep 모드로 지그재그 주행 + CSV 로그 + 그래프

    python demo_zigzag.py              # 15초 주행
    python demo_zigzag.py --duration 30

출력
    python/output/zigzag_<시각>.csv
    Docs/screenshots/<날짜>_phase0b_zigzag.png
"""

import argparse
from datetime import datetime

import numpy as np

import plot_style
from plot_style import plt
from sim_scenarios import ZigzagController, run_lockstep
from unity_vehicle_client import UnityVehicleClient


def plot(states, title_suffix=""):
    t   = np.array([s.sim_time for s in states]); t -= t[0]
    x   = np.array([s.position.x for s in states])
    z   = np.array([s.position.z for s in states])
    v   = np.array([s.speed_kmh for s in states])
    cmd = np.array([s.steering for s in states])
    ang = np.array([s.steer_angle for s in states])
    yaw = np.array([s.yaw_rate for s in states])
    ay  = np.array([s.local_accel.x for s in states])   # 차체 x축 = 횡방향

    fig, ax = plt.subplots(2, 2, figsize=(12, 7.5))
    fig.suptitle("Phase 0-B · Lockstep 지그재그 주행" + title_suffix, fontsize=14, fontweight="bold")

    a = ax[0, 0]
    sc = a.scatter(x, z, c=v, s=6, cmap="viridis")
    a.set_aspect("equal", adjustable="datalim")
    a.set_title("주행 궤적 (위에서 본 모습, 색 = 속도 km/h)")
    a.set_xlabel("x [m]"); a.set_ylabel("z [m]")
    fig.colorbar(sc, ax=a, shrink=0.8)

    a = ax[0, 1]
    a.plot(t, v, color=plot_style.COLOR_A)
    a.axhline(30, ls="--", color="gray", lw=1, label="목표 30 km/h")
    a.set_title("속도"); a.set_xlabel("sim_time [s]"); a.set_ylabel("km/h"); a.legend()

    a = ax[1, 0]
    a.plot(t, cmd * 35, label="조향 명령 × 최대조향각(35°)", color=plot_style.COLOR_A)
    a.plot(t, ang, "--", label="실제 앞바퀴 조향각", color=plot_style.COLOR_B)
    a.set_title("조향: 명령 vs 실제"); a.set_xlabel("sim_time [s]"); a.set_ylabel("deg"); a.legend()

    a = ax[1, 1]
    a.plot(t, yaw, label="yaw rate [deg/s]", color=plot_style.COLOR_A)
    a2 = a.twinx()
    a2.plot(t, ay, label="횡가속도 [m/s²]", color=plot_style.COLOR_B, alpha=0.8)
    a.set_title("차량 반응: yaw rate · 횡가속도"); a.set_xlabel("sim_time [s]")
    a.set_ylabel("deg/s"); a2.set_ylabel("m/s²")
    lines = a.get_legend_handles_labels(); lines2 = a2.get_legend_handles_labels()
    a.legend(lines[0] + lines2[0], lines[1] + lines2[1], loc="upper right")

    fig.tight_layout()
    return plot_style.save(fig, "phase0b_zigzag")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--duration", type=float, default=15.0)
    args = ap.parse_args()
    plot_style.setup()

    csv_path = plot_style.OUTPUT_DIR / f"zigzag_{datetime.now():%Y%m%d_%H%M%S}.csv"
    with UnityVehicleClient() as client:
        info = client.get_info()
        print(f"[연결] scene={info['scene']} dt={info['dt']} mode={info['mode']}")
        res = run_lockstep(client, ZigzagController(), args.duration, log_path=csv_path)

        # 주행이 끝난 순간의 카메라 화면 (바이너리 프레임으로 수신 → 그대로 JPEG 저장)
        header, jpg = client.get_image_bytes()
        cam_path = plot_style.SCREENSHOT_DIR / f"{datetime.now():%Y%m%d}_phase0b_zigzag_camera.jpg"
        cam_path.write_bytes(jpg)
        print(f"[카메라] {header['width']}x{header['height']} sim_time={header['sim_time']:.2f}s → {cam_path}")
        client.set_mode("realtime")

    print(f"[완료] sim {res.sim_seconds:.2f}s / wall {res.wall_seconds:.2f}s "
          f"→ 실시간 대비 {res.real_time_factor:.2f}배, step 요청 {len(res.states)}회")
    print(f"[로그] {csv_path}")
    print(f"[그래프] {plot(res.states, f'  (실시간 대비 {res.real_time_factor:.1f}배)')}")


if __name__ == "__main__":
    main()
