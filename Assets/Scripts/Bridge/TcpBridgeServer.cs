using System;
using System.Collections.Generic;
using System.Net;
using System.Net.Sockets;
using System.Text;
using System.Threading;
using UnityEngine;

/// <summary>
/// 전송 계층(Transport): TCP 연결 수락 + 길이-접두사 프레이밍만 담당한다.
/// 명령의 의미는 모른다 → 받은 JSON을 handler에 넘기고, 돌려받은 응답을 그대로 보낸다.
/// (나중에 ZeroMQ나 ROS 2로 바꿀 때 이 클래스만 교체하면 되도록 분리)
/// </summary>
public class TcpBridgeServer
{
    public const int MaxMessageBytes = 1024 * 1024;   // 요청 최대 1MB

    private readonly int port;
    private readonly Func<string, BridgeResponse> handler;

    private TcpListener listener;
    private Thread acceptThread;
    private readonly List<TcpClient> clients = new List<TcpClient>();
    private readonly object clientsLock = new object();
    private volatile bool running;

    public bool IsRunning => running;

    public TcpBridgeServer(int port, Func<string, BridgeResponse> handler)
    {
        this.port = port;
        this.handler = handler;
    }

    public void Start()
    {
        listener = new TcpListener(IPAddress.Loopback, port);
        listener.Start();
        running = true;
        acceptThread = new Thread(AcceptLoop) { IsBackground = true, Name = "TcpBridge.Accept" };
        acceptThread.Start();
        Debug.Log($"[TcpBridgeServer] TCP 서버 시작 — 127.0.0.1:{port}");
    }

    public void Stop()
    {
        running = false;
        try { listener?.Stop(); } catch { /* 이미 닫힘 */ }
        lock (clientsLock)
        {
            foreach (var c in clients) { try { c.Close(); } catch { } }
            clients.Clear();
        }
        Debug.Log("[TcpBridgeServer] TCP 서버 종료");
    }

    void AcceptLoop()
    {
        while (running)
        {
            try
            {
                TcpClient client = listener.AcceptTcpClient();
                client.NoDelay = true;   // 작은 메시지 왕복 지연(Nagle) 제거
                lock (clientsLock) clients.Add(client);
                Debug.Log($"[TcpBridgeServer] 클라이언트 연결: {client.Client.RemoteEndPoint}");
                new Thread(() => ClientLoop(client)) { IsBackground = true, Name = "TcpBridge.Client" }.Start();
            }
            catch (Exception)
            {
                if (running) Debug.LogWarning("[TcpBridgeServer] Accept 실패 — 서버 종료 중일 수 있음");
                break;
            }
        }
    }

    void ClientLoop(TcpClient client)
    {
        var stream = client.GetStream();
        byte[] lenBuf = new byte[4];
        try
        {
            while (running)
            {
                ReadExact(stream, lenBuf, 4);
                int msgLen = BitConverter.ToInt32(lenBuf, 0);
                if (msgLen <= 0 || msgLen > MaxMessageBytes) break;

                byte[] body = new byte[msgLen];
                ReadExact(stream, body, msgLen);

                BridgeResponse resp = handler(Encoding.UTF8.GetString(body));
                Write(stream, resp);
            }
        }
        catch (Exception e)
        {
            if (running) Debug.Log($"[TcpBridgeServer] 연결 종료: {e.Message}");
        }
        finally
        {
            lock (clientsLock) clients.Remove(client);
            client.Close();
        }
    }

    static void Write(NetworkStream stream, BridgeResponse resp)
    {
        byte[] json = Encoding.UTF8.GetBytes(resp.Json);
        stream.Write(BitConverter.GetBytes(json.Length), 0, 4);
        stream.Write(json, 0, json.Length);
        if (resp.Payload != null && resp.Payload.Length > 0)
            stream.Write(resp.Payload, 0, resp.Payload.Length);
        stream.Flush();
    }

    static void ReadExact(NetworkStream stream, byte[] buf, int count)
    {
        int total = 0;
        while (total < count)
        {
            int n = stream.Read(buf, total, count - total);
            if (n == 0) throw new Exception("연결 끊김");
            total += n;
        }
    }
}
