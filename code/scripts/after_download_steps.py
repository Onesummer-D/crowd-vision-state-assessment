# -*- coding: utf-8 -*-
"""下载完成后的自动步骤：解压 train02/03/val → prepare labels(formal) → verify(formal)。

用法（在 code/ 下用 .venv python 运行）：
    .venv/Scripts/python.exe scripts/after_download_steps.py
任一关键步骤失败即以非零退出并打印定位信息。

安全修复（第五轮最终复审）：此前版本将 zip 直接解到 DATA 目录再平铺，源目录与目标目录
可能为同一目录（验证集），或把已存在的另一类图像误移动（训练包覆盖验证集）。
现改为：每个 zip 解到独立临时目录 → 从临时目录顶层 Images/ 平铺到目标 → 删除临时目录。
重复执行不产生删除/串目录副作用。
"""
import shutil
import subprocess
import sys
import tempfile
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent          # code/
DATA = ROOT.parent / "data" / "crowdhuman"              # data/crowdhuman/
IMAGES = DATA / "Images_train"                          # 训练图像平铺目标
VAL_IMAGES = DATA / "Images"                            # 验证图像平铺目标
PY = sys.executable


def run(cmd, **kw):
    print(f"\n>>> {' '.join(str(c) for c in cmd)}", flush=True)
    r = subprocess.run([str(c) for c in cmd], cwd=ROOT, **kw)
    if r.returncode != 0:
        print(f"!!! 步骤失败 exit={r.returncode}: {cmd}", flush=True)
        sys.exit(r.returncode)
    return r


def extract_flat(zip_path: Path, dest: Path):
    """把 zip 解到独立临时目录，再将其顶层 Images/ 内容平铺到 dest（已存在的同名文件跳过）。

    绝不原地解到 DATA：避免源目录与目标目录相同导致文件被删，
    也避免训练/验证两类图像互相串目录。
    """
    assert zip_path.exists(), f"缺少 {zip_path}"
    dest.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=DATA) as tmp:
        tmp = Path(tmp)
        with zipfile.ZipFile(zip_path) as zf:
            names = [n for n in zf.namelist() if n.lower().endswith((".jpg", ".jpeg", ".png"))]
            print(f"{zip_path.name}: {len(names)} 个图像条目", flush=True)
            zf.extractall(tmp)
        # 找临时目录下的顶层 Images/（或 zip 根目录本身就是图像目录）
        inner = tmp / "Images"
        src_dir = inner if inner.is_dir() else tmp
        n_new, n_skip = 0, 0
        for f in src_dir.iterdir():
            if not f.is_file():
                continue
            dst = dest / f.name
            if dst.exists():
                n_skip += 1
                continue
            shutil.move(str(f), str(dst))
            n_new += 1
    print(f"{zip_path.name} 平铺完成 -> {dest}（新增 {n_new}，跳过已存在 {n_skip}）", flush=True)


def main():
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
