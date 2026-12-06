"""
bench_image.py — 카메라 이미지 전송: base64 JSON(예전) vs 바이너리 프레임(v2) 비교

    python bench_image.py --count 30
"""

import argparse
import time

from unity_vehicle_client import UnityVehicleClient


def bench(fn, count):
    sizes, t0 = [], time.perf_counter()
    for _ in range(count):
        sizes.append(fn())
    return (time.perf_counter() - t0) / count * 1000, sum(sizes) / len(sizes)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--count", type=int, default=30)
    args = ap.parse_args()

    with UnityVehicleClient() as c:
        c.get_image_bytes()   # 워밍업

        def legacy():
            header, _ = c._request({"type": "get_image"})   # JSON 안에 base64 문자열
            return len(header["data"])

        def binary():
            _, jpg = c.get_image_bytes()
            return len(jpg)

        ms_b64, bytes_b64 = bench(legacy, args.count)
        ms_bin, bytes_bin = bench(binary, args.count)

    print("| 방식 | 평균 왕복 시간 | 전송 크기(이미지 부분) |")
    print("| --- | --- | --- |")
    print(f"| base64 JSON (예전) | {ms_b64:.1f} ms | {bytes_b64/1024:.1f} KB |")
    print(f"| 바이너리 프레임 (v2) | {ms_bin:.1f} ms | {bytes_bin/1024:.1f} KB |")
    print(f"→ 크기 {100*(1-bytes_bin/bytes_b64):.0f}% 감소, 시간 {100*(1-ms_bin/ms_b64):.0f}% 감소")


if __name__ == "__main__":
    main()
