# -*- coding: utf-8 -*-
"""train2017.zip 空洞修复（parallel_fetch.py 线程静默死亡问题的补救）。

背景：下载完成时文件大小正确，但 conn 4 线程在第 4 次重试失败后抛异常退出，
其后 [HOLE_START, HOLE_END] 约 2 GB 区间从未写入（预分配文件该段为全 0），
testzip 在 train2017/000000504069.jpg 处 CRC 失败。主线程未收集线程异常、
且按文件大小判定完成并删除了 state——两个缺陷已记入并行下载器待修清单。

本脚本：Range 分段拉取该区间并 seek 写入，随后全量 testzip 验证。
"""
import subprocess
import sys
import time
import zipfile
from pathlib import Path

ZIP = Path(__file__).resolve().parent.parent.parent / "data" / "coco" / "train2017.zip"
URL = "http://images.cocodataset.org/zips/train2017.zip"
HOLE_START = 10054306864
HOLE_END = 12085538619          # conn 4 段尾（含）
CHUNK = 4 * 1024 * 1024


def fetch_chunk(start, end, retries=6):
    for attempt in range(retries):
        try:
            out = subprocess.run(
                ["curl", "-sL", "--retry", "2", "--max-time", "600",
                 "-r", f"{start}-{end}", URL],
                capture_output=True, check=True, timeout=660).stdout
            if len(out) == end - start + 1:
                return out
            print(f"  大小不符 {len(out)} != {end-start+1}，重试")
        except Exception as e:
            print(f"  异常 {e}，重试")
        time.sleep(3 * (attempt + 1))
    raise RuntimeError(f"块失败: {start}-{end}")


def main():
    t0 = time.time()
    total = HOLE_END - HOLE_START + 1
    done = 0
    with open(ZIP, "r+b") as fh:
        cur = HOLE_START
        while cur <= HOLE_END:
            end = min(cur + CHUNK - 1, HOLE_END)
            data = fetch_chunk(cur, end)
            fh.seek(cur)
            fh.write(data)
            done += len(data)
            cur = end + 1
            print(f"修复进度 {done/1e6:.0f}MB / {total/1e6:.0f}MB "
                  f"({done/total*100:.1f}%)", flush=True)
    print(f"区间写入完成，耗时 {(time.time()-t0)/60:.1f} 分钟，开始全量 testzip...")
    zf = zipfile.ZipFile(ZIP)
    bad = zf.testzip()
    if bad:
        print(f"仍有损坏条目: {bad}")
        return 1
    print("testzip PASS：全部 118287 个条目 CRC 校验通过")
    return 0


if __name__ == "__main__":
    sys.exit(main())
