using System;
using System.Globalization;
using System.Text;
using UnityEngine;

/// <summary>
/// Python ↔ Unity 브리지 프로토콜 정의.
///
/// 요청 : [4바이트 LE 길이][UTF-8 JSON]
/// 응답 : [4바이트 LE 길이][UTF-8 JSON]  (+ JSON에 "payload_bytes": N 이 있으면 바로 뒤에 N바이트 원시 데이터)
/// </summary>
public static class BridgeProtocol
{
    public const int Version = 2;
}

/// <summary>요청 JSON 역직렬화용 (JsonUtility는 없는 필드를 기본값으로 둔다)</summary>
[Serializable]
public class BridgeCommand
{
    public string type;

    // control / step
    public float throttle;
    public float steering;
    public float brake;
    public bool  apply_control;   // step 요청에 제어 입력이 함께 들어있는지

    // step
    public int n;                 // 진행할 물리 스텝 수 (0 이하이면 1)

    // set_mode
    public string mode;           // "realtime" | "lockstep"

    // get_image
    public bool binary;           // true: JPEG 원시 바이트를 payload로 전송 (base64 X)

    // reset (teleport)
    public float px, py, pz;
    public float rx, ry, rz;
}

/// <summary>응답 = JSON 헤더 + (선택) 바이너리 payload</summary>
public readonly struct BridgeResponse
{
    public readonly string Json;
    public readonly byte[] Payload;

    public BridgeResponse(string json, byte[] payload = null)
    {
        Json = json;
        Payload = payload;
    }

    public static BridgeResponse Ok(string msg) =>
        new BridgeResponse(new JsonObj().Add("ok", true).Add("msg", msg).ToString());

    public static BridgeResponse Error(string msg) =>
        new BridgeResponse(new JsonObj().Add("ok", false).Add("error", msg).ToString());
}

/// <summary>
/// 아주 작은 JSON 객체 빌더. 숫자는 항상 InvariantCulture로 쓴다
/// (OS 로캘이 소수점을 ','로 쓰는 환경에서도 JSON이 깨지지 않게).
/// </summary>
public class JsonObj
{
    private readonly StringBuilder sb = new StringBuilder("{");
    private bool first = true;

    private JsonObj Key(string k)
    {
        if (!first) sb.Append(',');
        first = false;
        sb.Append('"').Append(k).Append("\":");
        return this;
    }

    public JsonObj Add(string k, bool v)   { Key(k).sb.Append(v ? "true" : "false"); return this; }
    public JsonObj Add(string k, int v)    { Key(k).sb.Append(v.ToString(CultureInfo.InvariantCulture)); return this; }
    public JsonObj Add(string k, long v)   { Key(k).sb.Append(v.ToString(CultureInfo.InvariantCulture)); return this; }
    public JsonObj Add(string k, float v)  { Key(k).sb.Append(Num(v)); return this; }
    public JsonObj Add(string k, double v) { Key(k).sb.Append(Num(v)); return this; }

    public JsonObj Add(string k, string v)
    {
        Key(k).sb.Append('"').Append(Escape(v ?? "")).Append('"');
        return this;
    }

    public JsonObj Add(string k, float[] arr)
    {
        Key(k).sb.Append('[');
        for (int i = 0; arr != null && i < arr.Length; i++)
        {
            if (i > 0) sb.Append(',');
            sb.Append(Num(arr[i]));
        }
        sb.Append(']');
        return this;
    }

    /// <summary>Vector3를 prefix+x/y/z 세 개의 키로 펼친다 (예: "p" → px, py, pz)</summary>
    public JsonObj Add3(string prefix, Vector3 v) =>
        Add(prefix + "x", v.x).Add(prefix + "y", v.y).Add(prefix + "z", v.z);

    public override string ToString() => sb.ToString() + "}";

    // float는 R(라운드트립) 형식 → 같은 값이면 항상 같은 문자열 (결정성 비교에 중요)
    static string Num(float v)  => float.IsFinite(v) ? v.ToString("R", CultureInfo.InvariantCulture) : "null";
    static string Num(double v) => double.IsFinite(v) ? v.ToString("R", CultureInfo.InvariantCulture) : "null";

    static string Escape(string s) => s.Replace("\\", "\\\\").Replace("\"", "\\\"");
}
