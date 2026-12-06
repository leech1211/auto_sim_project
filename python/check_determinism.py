"""
check_determinism.py — "같은 입력을 두 번 넣으면 같은 결과가 나오는가?"

같은 지그재그 시나리오를
  ① Lockstep 모드로 2회
  ② Realtime 모드(예전 방식)로 2회
실행하고, 회차 간 위치 차이를 비교한다.

    python check_determinism.py
    python check_determinism.py --duration 10 --skip-realtime

출력
    Docs/screenshots/<날짜>_phase0b_determinism.png
    python/output/determinism_<모드>_<회차>.csv
종료 코드: Lockstep 두 회차가 비트 단위로 같으면 0, 다르면 1 (CI에서 회귀 테스트로 쓸 수 있게)
"""

import argparse
import sys

import numpy as np
from matplotlib.ticker import FuncFormatter

import plot_style
from plot_style import plt
from sim_scenarios import ZigzagController, run_lockstep, run_realtime
from unity_vehicle_client import UnityVehicleClient


def xyz(res):
    return np.array([[s.position.x, s.position.y, s.position.z] for s in res.states])


def sim_t(res):
    t = np.array([s.sim_time for s in res.states])
    return t - t[0]


def compare(a, b):
    """두 회차의 위치 차이. 길이가 다르면(realtime) sim_time 기준으로 보간해서 비교."""
    ta, tb = sim_t(a), sim_t(b)
    pa, pb = xyz(a), xyz(b)
    if len(ta) == len(tb) and np.array_equal(ta, tb):
        diff = np.linalg.norm(pa - pb, axis=1)
        return ta, diff, bool(np.array_equal(pa, pb))
    t = ta[(ta >= max(ta[0], tb[0])) & (ta <= min(ta[-1], tb[-1]))]
    pb_i = np.column_stack([np.interp(t, tb, pb[:, k]) for k in range(3)])
    pa_i = np.column_stack([np.interp(t, ta, pa[:, k]) for k in range(3)])
    return t, np.linalg.norm(pa_i - pb_i, axis=1), False


def plot(ls, rt, duration):
    fig, ax = plt.subplots(2, 2, figsize=(12, 8))
    fig.suptitle(f"Phase 0-B · 결정성 검증 — 같은 시나리오 {duration:.0f}초를 두 번씩 실행",
                 fontsize=14, fontweight="bold")

    def traj(a, runs, title):
        for res, c, lbl, st in zip(runs, (plot_style.COLOR_A, plot_style.COLOR_B), ("1회차", "2회차"), ("-", "--")):
            p = xyz(res)
            a.plot(p[:, 0], p[:, 2], st, color=c, lw=2 if st == "-" else 1.5, label=lbl)
        a.set_aspect("equal", adjustable="datalim")
        a.set_title(title); a.set_xlabel("x [m]"); a.set_ylabel("z [m]"); a.legend()

    traj(ax[0, 0], ls, "Lockstep: 궤적 (두 선이 완전히 겹침)")
    if rt:
        traj(ax[0, 1], rt, "Realtime(예전 방식): 궤적")
    else:
        ax[0, 1].set_axis_off()

    # 회차 간 위치 차이
    a = ax[1, 0]
    t, d, same = compare(*ls)
    a.plot(t, np.maximum(d, 1e-9), color=plot_style.COLOR_A, lw=2,
           label=f"Lockstep (최대 {d.max():.2e} m{', 비트 단위 동일' if same else ''})")
    if rt:
        t2, d2, _ = compare(*rt)
        a.plot(t2, np.maximum(d2, 1e-9), color=plot_style.COLOR_B, lw=2, label=f"Realtime (최대 {d2.max():.3f} m)")
    a.set_yscale("log"); a.set_ylim(5e-10, 50)
    # 한글 폰트에는 위첨자 마이너스가 없어 10^-3 표기가 깨진다 → 1e-3 형식으로 표시
    a.yaxis.set_major_formatter(FuncFormatter(lambda v, _: f"1e{int(round(np.log10(v)))}"))
    a.set_title("1회차 vs 2회차 위치 차이 (로그 스케일, 0은 1e-9로 표시)")
    a.set_xlabel("sim_time [s]"); a.set_ylabel("|Δ위치| [m]"); a.legend()

    # 제어 주기의 규칙성: 연속한 두 샘플 사이의 sim_time 간격
    a = ax[1, 1]
    dt_ls = np.diff(sim_t(ls[0])) * 1000
    bins = np.arange(-2.5, 152.5, 5)   # 막대 중심이 0, 5, 10 … 50 ms에 오도록
    a.hist(dt_ls, bins=bins, color=plot_style.COLOR_A, alpha=0.85, label="Lockstep")
    if rt:
        dt_rt = np.diff(sim_t(rt[0])) * 1000
        a.hist(dt_rt, bins=bins, color=plot_style.COLOR_B, alpha=0.6, label="Realtime")
    a.axvline(50, ls="--", color="gray", lw=1)
    a.set_title("제어 주기 분포 (목표 50ms)"); a.set_xlabel("샘플 간 sim_time 간격 [ms]"); a.set_ylabel("횟수")
    a.legend()

    fig.tight_layout()
    return plot_style.save(fig, "phase0b_determinism")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--duration", type=float, default=15.0)
    ap.add_argument("--skip-realtime", action="store_true")
    args = ap.parse_args()
    plot_style.setup()
    out = plot_style.OUTPUT_DIR

    with UnityVehicleClient() as c:
        ls = [run_lockstep(c, ZigzagController(), args.duration, out / f"determinism_lockstep_{i}.csv") for i in (1, 2)]
        for i, r in enumerate(ls, 1):
            print(f"[Lockstep {i}] {len(r.states)} steps, sim {r.sim_seconds:.2f}s, wall {r.wall_seconds:.2f}s "
                  f"(실시간 대비 {r.real_time_factor:.2f}배)")
        rt = None
        if not args.skip_realtime:
            rt = [run_realtime(c, ZigzagController(), args.duration, out / f"determinism_realtime_{i}.csv") for i in (1, 2)]
            for i, r in enumerate(rt, 1):
                print(f"[Realtime {i}] {len(r.states)} samples, sim {r.sim_seconds:.2f}s, wall {r.wall_seconds:.2f}s")
        c.set_mode("realtime")

    _, d, same = compare(*ls)
    print(f"\n[결과] Lockstep  최대 위치 차이 = {d.max():.3e} m  → {'비트 단위 동일 ✅' if same else '차이 있음 ❌'}")
    if rt:
        _, d2, _ = compare(*rt)
        print(f"[결과] Realtime  최대 위치 차이 = {d2.max():.3f} m")
    print(f"[그래프] {plot(ls, rt, args.duration)}")
    sys.exit(0 if same else 1)


if __name__ == "__main__":
    main()
