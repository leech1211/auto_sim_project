using UnityEngine;

/// <summary>
/// 씬에 놓이는 "등록 창구" 컴포넌트.
///
/// 실제 TCP 서버와 시뮬레이션 시계는 씬이 다시 로드돼도 살아 있어야 하므로
/// DontDestroyOnLoad인 SimBridgeHost가 가진다. 이 컴포넌트는 씬이 로드될 때마다
/// "이 씬의 차량/카메라는 이것"이라고 Host에 등록만 한다.
/// (Inspector 설정과 기존 씬 참조를 그대로 쓰기 위해 이름과 필드는 예전 그대로 유지)
/// </summary>
[DefaultExecutionOrder(-50)]
public class VehicleServer : MonoBehaviour
{
    [Header("서버 설정")]
    public int  tcpPort   = 9090;
    public bool autoStart = true;

    [Header("참조")]
    public VehicleController vehicle;
    public CameraCapture     cameraCapture;   // 비어 있으면 Main Camera에 자동으로 붙인다

    [Header("카메라 자동 연결")]
    public bool autoAttachMainCamera = true;

    void Awake()
    {
        // ※ Unity 오브젝트에는 ?? 연산자를 쓰지 않는다 (Unity의 "가짜 null"을 못 거름)
        if (vehicle == null) vehicle = GetComponent<VehicleController>();
        if (vehicle == null) vehicle = FindObjectOfType<VehicleController>();

        if (cameraCapture == null && autoAttachMainCamera && Camera.main != null)
        {
            cameraCapture = Camera.main.GetComponent<CameraCapture>();
            if (cameraCapture == null) cameraCapture = Camera.main.gameObject.AddComponent<CameraCapture>();
        }

        if (!autoStart) return;
        SimBridgeHost.GetOrCreate(tcpPort).Register(this);
    }

    void OnDestroy()
    {
        SimBridgeHost.Instance?.Unregister(this);
    }

    /// <summary>WebSocket 서버 등 다른 전송 계층이 같은 명령 처리를 쓰기 위한 진입점 (JSON만 반환)</summary>
    public string HandleCommand(string json)
    {
        var host = SimBridgeHost.Instance;
        return host != null
            ? host.HandleCommand(json).Json
            : BridgeResponse.Error("SimBridgeHost 없음").Json;
    }
}
