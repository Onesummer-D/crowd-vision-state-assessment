# -*- coding: utf-8 -*-
"""通过 HTTP Range 请求读取远端 zip 的中央目录，统计冻结训练清单在 train01/02/03 的分布。

不下载压缩包本体，只拉取文件尾部的 EOCD 记录与中央目录条目。
"""
import csv
import io
import struct
import sys
import urllib.request
import zipfile

BASE = "https://hf-mirror.com/datasets/sshao0516/CrowdHuman/resolve/main/"
ZIPS = ["CrowdHuman_train01.zip", "CrowdHuman_train02.zip", "CrowdHuman_train03.zip"]

LIST_CSV = r"D:/Onesummer_D/Learning/Competitons/DaChuang/code/outputs/exp_rq1_data_prep/train_ids_crowdhuman.csv"


def fetch_range(url, start, end):
    """用 curl 做 Range 请求（urllib 在慢速镜像上易超时）。"""
    import subprocess
    out = subprocess.run(
        ["curl", "-sL", "--retry", "3", "--max-time", "120",
         "-r", f"{start}-{end}", url],
        capture_output=True, check=True)
    return out.stdout


def central_dir_from_tail(url, tail_size=64 * 1024):
    req = urllib.request.Request(url, method="HEAD")
    with urllib.request.urlopen(req, timeout=60) as resp:
        total = int(resp.headers.get("Content-Length") or resp.headers["x-linked-size"])
    tail = fetch_range(url, total - tail_size, total - 1)
    if len(tail) < tail_size:
        raise RuntimeError(f"tail 下载不完整: {len(tail)}/{tail_size}")
    eocd_pos = tail.rfind(b"PK\x05\x06")
    if eocd_pos < 0:
        raise RuntimeError("EOCD not found in tail, need bigger tail")
    (cd_size, cd_offset) = struct.unpack_from("<II", tail, eocd_pos + 12)
    if cd_offset >= total - tail_size:
        cd = tail[cd_offset - (total - tail_size): cd_offset - (total - tail_size) + cd_size]
    else:
        cd = fetch_range(url, cd_offset, cd_offset + cd_size - 1)
    return total, cd


def list_zip_names(url):
    total, cd = central_dir_from_tail(url)
    names = []
    pos = 0
    while pos + 46 <= len(cd):
        if cd[pos:pos + 4] != b"PK\x01\x02":
            break
        (_, _, _, _, _, _, _, _, _, _, nlen, elen, clen, _, _, _, _) = struct.unpack_from("<I6H3I5H2I", cd, pos)
        name = cd[pos + 46: pos + 46 + nlen].decode("utf-8", "replace")
        names.append(name)
        pos += 46 + nlen + elen + clen
    return total, names


def main():
    with open(LIST_CSV, encoding="utf-8") as f:
        want = {r["image_id"] for r in csv.DictReader(f)}
    print(f"冻结训练清单: {len(want)} 张")
    covered = {}
    for z in ZIPS:
        url = BASE + z
        try:
            total, names = list_zip_names(url)
        except Exception as e:
            print(f"{z}: 读取中央目录失败: {e}")
            continue
        jpg = [n for n in names if n.lower().endswith(".jpg")]
        ids = {n.rsplit("/", 1)[-1][:-4] for n in jpg}
        hit = want & ids
        covered[z] = hit
        print(f"{z}: 共 {len(jpg)} 张图像, 命中清单 {len(hit)} 张, 包大小 {total/1e9:.2f} GB")
    all_hit = set().union(*covered.values()) if covered else set()
    missing = want - all_hit
    print(f"\n三个包合计覆盖: {len(all_hit)} / {len(want)}")
    print(f"未覆盖: {len(missing)} 张")
    if missing:
        print("未覆盖样例:", sorted(missing)[:10])


if __name__ == "__main__":
    sys.exit(main())
