using System;
using System.Collections.Generic;
using System.Threading;
using UnityEngine;
using UnityEngine.SceneManagement;
#if UNITY_EDITOR
using UnityEditor.SceneManagement;
#endif

/// <summary>
/// 브리지의 본체. 씬이 바뀌어도 살아 있는(DontDestroyOnLoad) 단일 인스턴스.
///
///  - TcpBridgeServer(전송)  : 네트워크 스레드에서 요청을 받아 HandleCommand 호출
///  - HandleCommand(해석)    : 명령을 메인 스레드 작업으로 바꿔 큐에 넣고 결과를 기다림
///  - SimulationClock(시간)  : Realtime / Lockstep, sim_time 관리
///
/// Unity API는 메인 스레드에서만 호출할 수 있으므로, 네트워크 스레드 → 메인 스레드로
/// 작업을 넘기는 큐(Producer-Consumer)가 핵심 구조다.
/// </summary>
[DefaultExecutionOrder(-100)]
public class SimBridgeHost : MonoBehaviour
{
    public const float PhysicsHz = 100f;   // 물리 10ms → Phase 2의 CAN 10ms 주기와 맞춤

    public static SimBridgeHost Instance { get; private set; }

    public SimulationClock Clock { get; private set; }

    private TcpBridgeServer server;
    private VehicleServer registered;   // 현재 씬의 등록 창구

    // 네트워크 스레드 → 메인 스레드 작업 큐
    private readonly Queue<Action> mainQueue = new Queue<Action>();
    private readonly object queueLock = new object();

    // reset_world 완료 신호
    private readonly ManualResetEventSlim sceneReady = new ManualResetEventSlim(true);

    // Lockstep 동안 렌더 프레임 제한을 풀어 요청 처리 속도를 높인다 → 원래 값 보관
    private int savedTargetFrameRate, savedVSync;

    VehicleController Vehicle => registered != null ? registered.vehicle : null;
    CameraCapture     Cam     => registered != null ? registered.cameraCapture : null;

    // Enter Play Mode 옵션에서 도메인 리로드를 꺼도 static이 남지 않도록
    [RuntimeInitializeOnLoadMethod(RuntimeInitializeLoadType.SubsystemRegistration)]
    static void ResetStatics() => Instance = null;

    public static SimBridgeHost GetOrCreate(int port)
    {
        if (Instance != null) return Instance;
        var go = new GameObject("[SimBridgeHost]");
        DontDestroyOnLoad(go);
        var host = go.AddComponent<SimBridgeHost>();
        host.Init(port);
        return host;
    }

    void Init(int port)
    {
        Instance = this;
        Clock = new SimulationClock(1f / PhysicsHz);
        Clock.SetMode(SimMode.Realtime);
        server = new TcpBridgeServer(port, HandleCommand);
        try { server.Start(); }
        catch (Exception e) { Debug.LogError($"[SimBridgeHost] TCP {port} 시작 실패: {e.Message}"); }
        SceneManager.sceneLoaded += OnSceneLoaded;
    }

    public void Register(VehicleServer vs)
    {
        registered = vs;
        if (vs.vehicle != null) vs.vehicle.externallyStepped = Clock.Mode == SimMode.Lockstep;
    }

    public void Unregister(VehicleServer vs)
    {
        if (registered == vs) registered = null;
    }

    void OnSceneLoaded(Scene scene, LoadSceneMode mode)
    {
        // 새 씬의 Awake(=Register)가 끝난 뒤 호출된다 → 시계를 0으로 되돌리고 대기 중인 요청을 깨운다
        Clock.ResetTime();
        sceneReady.Set();
    }

    void FixedUpdate()
    {
        // Realtime일 때만 호출됨(Lockstep에서는 Unity가 FixedUpdate 물리를 돌리지 않지만 콜백은 오므로 내부에서 거름)
        Clock.CountRealtimeStep();
    }

    void Update()
    {
        while (true)
        {
            Action job;
            lock (queueLock)
            {
                if (mainQueue.Count == 0) break;
                job = mainQueue.Dequeue();
            }
            job();
        }
    }

    void OnDestroy()
    {
        SceneManager.sceneLoaded -= OnSceneLoaded;
        server?.Stop();
        Physics.simulationMode = SimulationMode.FixedUpdate;   // 에디터 설정을 원래대로
        if (Instance == this) Instance = null;
    }

    // ═══════════════════════════════════════════════════════════
    //  명령 처리 (네트워크 스레드에서 호출됨)
    // ═══════════════════════════════════════════════════════════

    public BridgeResponse HandleCommand(string json)
    {
        BridgeCommand cmd;
        try { cmd = JsonUtility.FromJson<BridgeCommand>(json); }
        catch (Exception e) { return BridgeResponse.Error("JSON 파싱 실패: " + e.Message); }
        if (cmd == null || string.IsNullOrEmpty(cmd.type)) return BridgeResponse.Error("type 없음");

        try
        {
            switch (cmd.type)
            {
                case "ping":
                    return new BridgeResponse(new JsonObj()
                        .Add("ok", true).Add("msg", "pong").Add("protocol", BridgeProtocol.Version).ToString());

                case "get_info":     return RunOnMain(BuildInfo);
                case "get_state":    return RunOnMain(BuildStateResponse);
                case "control":      return RunOnMain(() => { ApplyControl(cmd); return BridgeResponse.Ok("control accepted"); });
                case "keyboard_mode":return RunOnMain(() => { if (Vehicle) Vehicle.useExternalControl = false; return BridgeResponse.Ok("keyboard mode"); });
                case "set_mode":     return RunOnMain(() => SetMode(cmd.mode));
                case "step":         return RunOnMain(() => Step(cmd), timeoutMs: 5000 + Math.Max(1, cmd.n) * 20);
                case "get_image":    return RunOnMain(() => CaptureImage(cmd.binary), timeoutMs: 3000);
                case "reset":        return RunOnMain(() => Teleport(cmd));
                case "reset_world":  return ResetWorld();
                default:             return BridgeResponse.Error($"unknown command: {cmd.type}");
            }
        }
        catch (Exception e)
        {
            return BridgeResponse.Error(e.Message);
        }
    }

    /// <summary>메인 스레드에서 work를 실행하고 결과를 기다린다</summary>
    BridgeResponse RunOnMain(Func<BridgeResponse> work, int timeoutMs = 2000)
    {
        BridgeResponse result = BridgeResponse.Error("main thread timeout");
        using (var done = new ManualResetEventSlim(false))
        {
            lock (queueLock)
            {
                mainQueue.Enqueue(() =>
                {
                    try { result = work(); }
                    catch (Exception e) { result = BridgeResponse.Error(e.Message); }
                    finally { done.Set(); }
                });
            }
            if (!done.Wait(timeoutMs)) return BridgeResponse.Error("main thread timeout");
        }
        return result;
    }

    // ═══════════════════════════════════════════════════════════
    //  아래는 모두 메인 스레드에서 실행
    // ═══════════════════════════════════════════════════════════

    void ApplyControl(BridgeCommand cmd)
    {
        if (Vehicle) Vehicle.SetControl(cmd.throttle, cmd.steering, cmd.brake);
    }

    BridgeResponse SetMode(string mode)
    {
        SimMode m;
        if (mode == "lockstep") m = SimMode.Lockstep;
        else if (mode == "realtime") m = SimMode.Realtime;
        else return BridgeResponse.Error($"unknown mode: {mode} (lockstep | realtime)");

        if (m == SimMode.Lockstep && Clock.Mode != SimMode.Lockstep)
        {
            savedTargetFrameRate = Application.targetFrameRate;
            savedVSync = QualitySettings.vSyncCount;
            Application.targetFrameRate = -1;   // 프레임 제한 해제 → Update(=요청 처리)가 더 자주 돈다
            QualitySettings.vSyncCount = 0;
        }
        else if (m == SimMode.Realtime && Clock.Mode == SimMode.Lockstep)
        {
            Application.targetFrameRate = savedTargetFrameRate;
            QualitySettings.vSyncCount = savedVSync;
        }

        Clock.SetMode(m);
        if (Vehicle) Vehicle.externallyStepped = m == SimMode.Lockstep;
        return BuildInfo();
    }

    BridgeResponse Step(BridgeCommand cmd)
    {
        if (Clock.Mode != SimMode.Lockstep)
            return BridgeResponse.Error("step은 lockstep 모드에서만 가능 (set_mode lockstep 먼저)");
        if (cmd.apply_control) ApplyControl(cmd);
        Clock.Step(Math.Max(1, cmd.n), Vehicle);
        return BuildStateResponse();
    }

    BridgeResponse Teleport(BridgeCommand cmd)
    {
        if (!Vehicle) return BridgeResponse.Error("no vehicle");
        Vehicle.ResetVehicle(new Vector3(cmd.px, cmd.py, cmd.pz), Quaternion.Euler(cmd.rx, cmd.ry, cmd.rz));
        return BridgeResponse.Ok("reset done");
    }

    BridgeResponse CaptureImage(bool binary)
    {
        if (Cam == null) return BridgeResponse.Error("no camera");
        byte[] jpg = Cam.CaptureJpeg();
        if (jpg == null) return BridgeResponse.Error("capture failed");

        var header = new JsonObj()
            .Add("ok", true).Add("type", "image").Add("format", "jpg")
            .Add("width", Cam.captureWidth).Add("height", Cam.captureHeight)
            .Add("sim_time", Clock.SimTime).Add("frame", Clock.Frame);

        if (binary)
            return new BridgeResponse(header.Add("payload_bytes", jpg.Length).ToString(), jpg);

        // 하위 호환: 예전 클라이언트는 base64 문자열을 기대한다
        return new BridgeResponse(header.Add("data", Convert.ToBase64String(jpg)).ToString());
    }

    /// <summary>
    /// 씬을 통째로 다시 로드해 "완전히 같은 초기 상태"를 만든다.
    /// (위치만 옮기는 reset은 WheelCollider 내부 상태가 남아 재현성이 깨진다)
    /// 네트워크 스레드에서 호출되며, 새 씬 로드가 끝날 때까지 기다린다.
    /// </summary>
    BridgeResponse ResetWorld()
    {
        sceneReady.Reset();
        var start = RunOnMain(() =>
        {
            Scene scene = SceneManager.GetActiveScene();
            if (scene.buildIndex >= 0)
            {
                SceneManager.LoadScene(scene.buildIndex);
            }
            else
            {
#if UNITY_EDITOR
                // Build Settings에 없는 씬도 에디터 Play 모드에서는 경로로 로드할 수 있다
                EditorSceneManager.LoadSceneInPlayMode(scene.path, new LoadSceneParameters(LoadSceneMode.Single));
#else
                return BridgeResponse.Error("현재 씬이 Build Settings에 없음");
#endif
            }
            return BridgeResponse.Ok("loading");
        });
        if (!IsOk(start)) { sceneReady.Set(); return start; }

        if (!sceneReady.Wait(15000)) return BridgeResponse.Error("scene reload timeout");
        return RunOnMain(BuildStateResponse);
    }

    static bool IsOk(BridgeResponse r) => r.Json != null && r.Json.StartsWith("{\"ok\":true");

    BridgeResponse BuildInfo()
    {
        return new BridgeResponse(new JsonObj()
            .Add("ok", true).Add("type", "info")
            .Add("protocol", BridgeProtocol.Version)
            .Add("mode", Clock.Mode == SimMode.Lockstep ? "lockstep" : "realtime")
            .Add("dt", Clock.Dt)
            .Add("sim_time", Clock.SimTime).Add("frame", Clock.Frame)
            .Add("scene", SceneManager.GetActiveScene().name)
            .Add("has_vehicle", Vehicle != null)
            .Add("has_camera", Cam != null)
            .ToString());
    }

    BridgeResponse BuildStateResponse()
    {
        if (!Vehicle) return BridgeResponse.Error("no vehicle");
        VehicleState s = Vehicle.GetState();
        return new BridgeResponse(new JsonObj()
            .Add("ok", true).Add("type", "state")
            .Add("sim_time", Clock.SimTime).Add("frame", Clock.Frame)
            .Add("mode", Clock.Mode == SimMode.Lockstep ? "lockstep" : "realtime")
            .Add3("p", s.position)            // 위치 (m, 월드)
            .Add3("r", s.rotation)            // 오일러각 (deg)
            .Add3("v", s.velocity)            // 속도 (m/s, 월드)
            .Add3("lv", s.localVelocity)      // 속도 (m/s, 차체: z=전방)
            .Add3("a", s.localAccel)          // 가속도 (m/s², 차체)
            .Add("yaw_rate", s.yawRateDeg)
            .Add("steer_angle", s.steerAngleDeg)
            .Add("wheel_rpm", s.wheelRpm)
            .Add("speed", s.speedKmh)
            .Add("throttle", s.throttle).Add("steering", s.steering).Add("brake", s.brake)
            .Add("collision", s.isColliding)
            .Add("collision_object", s.collisionObject)
            .ToString());
    }
}
