using System;
using System.IO;
using UnityEditor;
using UnityEngine;

/// <summary>
/// 개발 기록용 스크린샷 도구.
/// 캡처한 PNG는 프로젝트 루트의 Docs/screenshots/ 에 저장되어 git과 노션 개발 일지에 함께 쓰인다.
/// (Assets 밖에 저장하므로 Unity가 텍스처로 임포트하지 않는다.)
///
/// 메뉴
///   Tools > Docs > Capture Scene View   : 현재 Scene 뷰 카메라 시점을 렌더링해서 저장 (에디트 모드 OK)
///   Tools > Docs > Capture Game View    : Game 뷰를 그대로 저장 (Play 모드에서 사용, UI 포함)
/// </summary>
public static class DocScreenshotTool
{
    const int Width  = 1600;
    const int Height = 900;

    static string OutputDir
    {
        get
        {
            // Application.dataPath = <프로젝트>/Assets
            string root = Directory.GetParent(Application.dataPath).FullName;
            string dir  = Path.Combine(root, "Docs", "screenshots");
            Directory.CreateDirectory(dir);
            return dir;
        }
    }

    static string NewFilePath(string prefix) =>
        Path.Combine(OutputDir, $"{DateTime.Now:yyyyMMdd_HHmmss}_{prefix}.png");

    [MenuItem("Tools/Docs/Capture Scene View")]
    public static void CaptureSceneView()
    {
        var sceneView = SceneView.lastActiveSceneView;
        if (sceneView == null || sceneView.camera == null)
        {
            Debug.LogWarning("[DocScreenshot] 열린 Scene 뷰가 없습니다.");
            return;
        }

        Camera cam = sceneView.camera;
        var rt   = new RenderTexture(Width, Height, 24, RenderTextureFormat.ARGB32);
        var tex  = new Texture2D(Width, Height, TextureFormat.RGB24, false);

        var prevTarget = cam.targetTexture;
        var prevActive = RenderTexture.active;
        try
        {
            cam.targetTexture = rt;
            cam.Render();
            RenderTexture.active = rt;
            tex.ReadPixels(new Rect(0, 0, Width, Height), 0, 0);
            tex.Apply();

            string path = NewFilePath(SanitizedSceneName() + "_scene");
            File.WriteAllBytes(path, tex.EncodeToPNG());
            Debug.Log($"[DocScreenshot] 저장: {path}");
        }
        finally
        {
            cam.targetTexture    = prevTarget;
            RenderTexture.active = prevActive;
            rt.Release();
            UnityEngine.Object.DestroyImmediate(rt);
            UnityEngine.Object.DestroyImmediate(tex);
        }
    }

    [MenuItem("Tools/Docs/Capture Game View")]
    public static void CaptureGameView()
    {
        string path = NewFilePath(SanitizedSceneName() + "_game");
        ScreenCapture.CaptureScreenshot(path);
        Debug.Log($"[DocScreenshot] 저장 요청: {path} (Game 뷰가 다시 그려질 때 기록됨)");
    }

    static string SanitizedSceneName()
    {
        string name = UnityEngine.SceneManagement.SceneManager.GetActiveScene().name;
        foreach (char c in Path.GetInvalidFileNameChars()) name = name.Replace(c, '_');
        return string.IsNullOrEmpty(name) ? "untitled" : name;
    }
}
