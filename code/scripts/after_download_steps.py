# -*- coding: utf-8 -*-
"""下载完成后的自动步骤：解压 train02/03 → prepare labels(formal) → verify(formal)。

用法（在 code/ 下用 .venv python 运行）：
    .venv/Scripts/python.exe scripts/after_download_steps.py
任一关键步骤失败即以非零退出并打印定位信息。
"""
import subprocess
import sys
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent          # code/
DATA = ROOT.parent / "data" / "crowdhuman"              # data/crowdhuman/
IMAGES = DATA / "Images_train"                          # 平铺目标目录
PY = sys.executable


def run(cmd, **kw):
    print(f"\n>>> {' '.join(str(c) for c in cmd)}", flush=True)
    r = subprocess.run([str(c) for c in cmd], cwd=ROOT, **kw)
    if r.returncode != 0:
        print(f"!!! 步骤失败 exit={r.returncode}: {cmd}", flush=True)
        sys.exit(r.returncode)
    return r


def extract_flat(zip_path: Path, dest: Path):
    """解压 zip 到临时目录，把顶层 Images/ 文件夹平铺到 dest。"""
    assert zip_path.exists(), f"缺少 {zip_path}"
    with zipfile.ZipFile(zip_path) as zf:
        names = [n for n in zf.namelist() if n.lower().endswith((".jpg", ".jpeg", ".png"))]
        print(f"{zip_path.name}: {len(names)} 个图像条目", flush=True)
        zf.extractall(DATA)
    # 顶层 Images/ 平铺
    inner = DATA / "Images"
    if inner.is_dir():
        for f in inner.iterdir():
            dst = dest / f.name
            if dst.exists():
                f.unlink()
            else:
                f.rename(dst)
        inner.rmdir()
    print(f"{zip_path.name} 解压完成 -> {dest}", flush=True)


def main():
    IMAGES.mkdir(parents=True, exist_ok=True)
    VAL_IMAGES = DATA / "Images"
    VAL_IMAGES.mkdir(parents=True, exist_ok=True)
    for z, dest in (("CrowdHuman_train02.zip", IMAGES),
                    ("CrowdHuman_train03.zip", IMAGES),
                    ("CrowdHuman_val.zip", VAL_IMAGES)):
        extract_flat(DATA / z, dest)

    n = len(list(IMAGES.glob("*.jpg"))) + len(list(IMAGES.glob("*.png")))
    print(f"\nImages_train 共 {n} 张（>=4000 即可，清单只取 4000）", flush=True)

    run([PY, "scripts/prepare_finetune_data.py", "labels"])
    run([PY, "scripts/prepare_finetune_data.py", "verify", "--mode", "formal"])

    print("\n全部完成：formal 校验 PASS", flush=True)


if __name__ == "__main__":
    main()
