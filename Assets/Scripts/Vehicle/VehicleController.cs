using UnityEngine;

/// <summary>
/// WheelCollider 기반 차량 (Plant 모델).
/// 키보드 + Python 외부 제어를 모두 지원한다.
///
/// 시뮬레이션 진행 방식은 두 가지다.
///   - Realtime : Unity가 FixedUpdate마다 스스로 물리를 진행 (기존 방식, 키보드 주행용)
///   - Lockstep : SimulationClock이 ApplyInputs → Physics.Simulate → SampleState 순서로 직접 진행
///                (externallyStepped = true 이면 FixedUpdate는 아무 것도 하지 않는다)
/// </summary>
public class VehicleController : MonoBehaviour
{
    [Header("Wheel Colliders")]
    public WheelCollider frontLeftWheel;
    public WheelCollider frontRightWheel;
    public WheelCollider rearLeftWheel;
    public WheelCollider rearRightWheel;

    [Header("Wheel Transforms (시각적 메시)")]
    public Transform frontLeftTransform;
    public Transform frontRightTransform;
    public Transform rearLeftTransform;
    public Transform rearRightTransform;

    [Header("차량 설정")]
    public float maxMotorTorque = 1500f;   // 최대 구동 토크 (Nm)
    public float maxSteerAngle = 35f;       // 최대 조향각 (도)
    public float maxBrakeTorque = 3000f;    // 최대 제동 토크 (Nm)
    public float maxSpeed = 100f;           // 최대 속도 (km/h)

    [Header("차량 안정성")]
    public float centerOfMassY = -0.5f;    // 무게중심 낮추기 (전복 방지)

    // --- 외부에서 주입 가능한 제어 입력 (Python이 여기에 씀) ---
    [HideInInspector] public float externalThrottle = 0f;   // -1 ~ 1
    [HideInInspector] public float externalSteering = 0f;  // -1 ~ 1
    [HideInInspector] public float externalBrake = 0f;     // 0 ~ 1
    [HideInInspector] public bool useExternalControl = false;

    /// <summary>true면 SimulationClock(Lockstep)이 물리를 진행한다. FixedUpdate는 건너뛴다.</summary>
    [HideInInspector] public bool externallyStepped = false;

    // --- 충돌 상태 ---
    [HideInInspector] public bool isColliding = false;
    [HideInInspector] public string lastCollisionObject = "";
    [HideInInspector] public float lastCollisionTime = -999f;

    // --- 측정값 (SampleState에서 갱신) ---
    private Rigidbody rb;
    private Vector3 prevVelocity;
    private Vector3 localAccel;            // 차체 좌표계 가속도 (m/s²) — x:우, y:상, z:전방
    private float appliedThrottle, appliedSteering, appliedBrake;

    void Awake()
    {
        // Start가 아닌 Awake에서 잡아야, 씬 로드 직후 첫 step 전에 준비가 끝난다
        rb = GetComponent<Rigidbody>();
        if (rb != null)
        {
            // 무게중심을 낮춰 안정성 향상
            rb.centerOfMass = new Vector3(0, centerOfMassY, 0);
        }
    }

    void FixedUpdate()
    {
        if (externallyStepped) return;   // Lockstep: SimulationClock이 직접 호출

        // Realtime: 직전 물리 스텝의 결과를 측정하고, 이번 스텝의 입력을 넣는다
        SampleState(Time.fixedDeltaTime);
        ApplyInputs();
    }

    void LateUpdate()
    {
        // 바퀴 메시 동기화는 렌더링용이므로 물리 진행 방식과 무관하게 매 프레임
        UpdateWheelMeshes();
    }

    // ───────────────────────────────────────────────────────────
    //  물리 스텝 훅 (SimulationClock이 호출)
    // ───────────────────────────────────────────────────────────

    /// <summary>현재 제어 입력(외부 또는 키보드)을 WheelCollider에 반영</summary>
    public void ApplyInputs()
    {
        float throttle, steering, brake;

        if (useExternalControl || externallyStepped)
        {
            // Python 제어 모드 (Lockstep에서는 키보드를 읽지 않는다 → 재현성)
            throttle = externalThrottle;
            steering = externalSteering;
            brake    = externalBrake;
        }
        else
        {
            // 키보드 제어 모드
            throttle = Input.GetAxis("Vertical");    // ↑↓
            steering = Input.GetAxis("Horizontal");  // ←→
            brake    = Input.GetKey(KeyCode.Space) ? 1f : 0f;
        }

        ApplyControl(throttle, steering, brake);
    }

    /// <summary>물리 스텝이 끝난 뒤 호출: 가속도 등 파생 측정값 계산</summary>
    public void SampleState(float dt)
    {
        if (rb == null || dt <= 0f) return;
        Vector3 v = rb.velocity;
        localAccel   = transform.InverseTransformDirection((v - prevVelocity) / dt);
        prevVelocity = v;
    }

    void ApplyControl(float throttle, float steering, float brake)
    {
        float currentSpeedKmh = rb != null ? rb.velocity.magnitude * 3.6f : 0f;

        // 속도 제한
        float motorTorque = 0f;
        if (currentSpeedKmh < maxSpeed)
            motorTorque = throttle * maxMotorTorque;

        float steerAngle = steering * maxSteerAngle;
        float brakeTorque = brake * maxBrakeTorque;

        // 앞바퀴 조향
        frontLeftWheel.steerAngle  = steerAngle;
        frontRightWheel.steerAngle = steerAngle;

        // 뒷바퀴 구동 (RWD)
        rearLeftWheel.motorTorque  = motorTorque;
        rearRightWheel.motorTorque = motorTorque;

        // 제동 (4륜)
        frontLeftWheel.brakeTorque  = brakeTorque;
        frontRightWheel.brakeTorque = brakeTorque;
        rearLeftWheel.brakeTorque   = brakeTorque;
        rearRightWheel.brakeTorque  = brakeTorque;

        appliedThrottle = throttle;
        appliedSteering = steering;
        appliedBrake    = brake;
    }

    /// <summary>WheelCollider 위치/회전을 시각적 메시에 동기화</summary>
    void UpdateWheelMeshes()
    {
        UpdateWheelPose(frontLeftWheel,  frontLeftTransform);
        UpdateWheelPose(frontRightWheel, frontRightTransform);
        UpdateWheelPose(rearLeftWheel,   rearLeftTransform);
        UpdateWheelPose(rearRightWheel,  rearRightTransform);
    }

    void UpdateWheelPose(WheelCollider col, Transform t)
    {
        if (t == null || col == null) return;
        col.GetWorldPose(out Vector3 pos, out Quaternion rot);
        t.position = pos;
        t.rotation = rot;
    }

    // --- 공개 API (Bridge가 호출) ---

    public Vector3 GetPosition()    => transform.position;
    public Vector3 GetRotation()    => transform.eulerAngles;
    public float   GetSpeedKmh()    => rb != null ? rb.velocity.magnitude * 3.6f : 0f;
    public Vector3 GetVelocity()    => rb != null ? rb.velocity : Vector3.zero;

    public VehicleState GetState()
    {
        Vector3 v = GetVelocity();
        return new VehicleState
        {
            position        = GetPosition(),
            rotation        = GetRotation(),
            velocity        = v,
            localVelocity   = transform.InverseTransformDirection(v),
            localAccel      = localAccel,
            // Unity는 왼손 좌표계(Y-up): angularVelocity.y > 0 이면 위에서 봤을 때 시계방향(우회전)
            yawRateDeg      = rb != null ? rb.angularVelocity.y * Mathf.Rad2Deg : 0f,
            steerAngleDeg   = frontLeftWheel != null ? frontLeftWheel.steerAngle : 0f,
            wheelRpm        = new[]
            {
                frontLeftWheel  != null ? frontLeftWheel.rpm  : 0f,
                frontRightWheel != null ? frontRightWheel.rpm : 0f,
                rearLeftWheel   != null ? rearLeftWheel.rpm   : 0f,
                rearRightWheel  != null ? rearRightWheel.rpm  : 0f,
            },
            speedKmh        = GetSpeedKmh(),
            throttle        = appliedThrottle,
            steering        = appliedSteering,
            brake           = appliedBrake,
            isColliding     = isColliding,
            collisionObject = lastCollisionObject
        };
    }

    public void SetControl(float throttle, float steering, float brake)
    {
        externalThrottle = Mathf.Clamp(throttle, -1f, 1f);
        externalSteering = Mathf.Clamp(steering, -1f, 1f);
        externalBrake    = Mathf.Clamp(brake,     0f, 1f);
        useExternalControl = true;
    }

    /// <summary>
    /// 위치만 옮기는 가벼운 리셋. WheelCollider 내부 상태(바퀴 회전 등)는 남으므로
    /// 완전히 같은 초기 상태가 필요하면 Bridge의 reset_world(씬 재로드)를 쓴다.
    /// </summary>
    public void ResetVehicle(Vector3 position, Quaternion rotation)
    {
        if (rb != null)
        {
            rb.velocity        = Vector3.zero;
            rb.angularVelocity = Vector3.zero;
        }
        transform.position = position;
        transform.rotation = rotation;
        prevVelocity = Vector3.zero;
        localAccel   = Vector3.zero;
    }

    // --- 충돌 감지 ---
    void OnCollisionEnter(Collision col)
    {
        isColliding         = true;
        lastCollisionObject = col.gameObject.name;
        lastCollisionTime   = Time.time;
    }

    void OnCollisionExit(Collision col)
    {
        isColliding = false;
    }
}

/// <summary>직렬화용 차량 상태 구조체</summary>
[System.Serializable]
public class VehicleState
{
    public Vector3 position;
    public Vector3 rotation;
    public Vector3 velocity;        // 월드 좌표계 (m/s)
    public Vector3 localVelocity;   // 차체 좌표계 (m/s) — z: 전방
    public Vector3 localAccel;      // 차체 좌표계 (m/s²)
    public float   yawRateDeg;      // deg/s (+: 우회전)
    public float   steerAngleDeg;   // 실제 앞바퀴 조향각 (deg)
    public float[] wheelRpm;        // FL, FR, RL, RR
    public float   speedKmh;
    public float   throttle;        // 실제로 적용된 입력
    public float   steering;
    public float   brake;
    public bool    isColliding;
    public string  collisionObject;
}
