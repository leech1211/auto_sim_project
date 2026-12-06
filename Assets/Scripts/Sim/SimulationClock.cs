using UnityEngine;

public enum SimMode
{
    /// <summary>Unity가 벽시계에 맞춰 FixedUpdate마다 물리를 진행 (키보드 주행용)</summary>
    Realtime,
    /// <summary>외부(Python)가 step(n)을 보낼 때만 물리를 진행 — 재현 가능, PC 성능과 무관</summary>
    Lockstep,
}

/// <summary>
/// 시뮬레이션 시간의 단일 출처(Single Source of Truth).
///
/// sim_time은 벽시계가 아니라 "지금까지 진행한 물리 스텝 수 × dt"로 정의한다.
/// → 렌더링이 느리거나 Python이 오래 계산해도 시뮬레이션 안의 시간은 정확히 10ms씩 흐른다.
/// (에뮬레이션 vECU의 "논리 시간"과 같은 개념)
/// </summary>
public class SimulationClock
{
    public SimMode Mode  { get; private set; } = SimMode.Realtime;
    public float   Dt    { get; }
    public long    Frame { get; private set; }
    public double  SimTime => Frame * (double)Dt;

    public SimulationClock(float dt)
    {
        Dt = dt;
        Time.fixedDeltaTime = dt;
    }

    public void SetMode(SimMode mode)
    {
        Mode = mode;
        Physics.simulationMode = mode == SimMode.Lockstep
            ? SimulationMode.Script        // Physics.Simulate()를 직접 호출해야만 진행
            : SimulationMode.FixedUpdate;  // Unity 기본 동작
    }

    /// <summary>Realtime 모드에서 FixedUpdate마다 호출 — 스텝 수만 센다</summary>
    public void CountRealtimeStep()
    {
        if (Mode == SimMode.Realtime) Frame++;
    }

    /// <summary>
    /// Lockstep 모드에서 n 스텝 진행. 한 스텝의 순서는 항상 같다:
    ///   입력 반영 → 물리 dt 진행 → 측정값 갱신
    /// </summary>
    public void Step(int n, VehicleController vehicle)
    {
        for (int i = 0; i < n; i++)
        {
            if (vehicle != null) vehicle.ApplyInputs();
            Physics.Simulate(Dt);
            if (vehicle != null) vehicle.SampleState(Dt);
            Frame++;
        }
    }

    public void ResetTime() => Frame = 0;
}
