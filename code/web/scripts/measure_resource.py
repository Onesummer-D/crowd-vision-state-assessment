"""W2 资源复测：720 窗口数据集上的服务启动/查询延迟/内存工作集测量。

输出 JSON 到 code/web/evidence/w2/resource-measurement.log。
口径：Windows 开发机（非 RK3588 实测），每次运行独立生成数据集。
"""
import json
import subprocess
import sys
import tempfile
import time
import urllib.request
from pathlib import Path

CODE_WEB = Path(__file__).resolve().parent.parent
REPO = CODE_WEB.parent.parent
FRONTEND_DIST = CODE_WEB / "frontend" / "dist"
OUT_LOG = CODE_WEB / "evidence" / "w2" / "resource-measurement.log"

# 选择一个含 720 窗口的会话/区域（gen_synthetic --windows 720 的首个会话）
def wait_health(port: int, timeout_s: float = 120.0):
    t0 = time.perf_counter()
    while time.perf_counter() - t0 < timeout_s:
        try:
            with urllib.request.urlopen(f"http://127.0.0.1:{port}/health", timeout=5) as r:
                return (time.perf_counter() - t0) * 1000, json.loads(r.read())
        except Exception:
            time.sleep(0.1)
    raise RuntimeError("服务启动超时")


def get(port: int, path: str) -> tuple[float, dict]:
    t0 = time.perf_counter()
    with urllib.request.urlopen(f"http://127.0.0.1:{port}{path}", timeout=60) as r:
        body = json.loads(r.read())
    return (time.perf_counter() - t0) * 1000, body


def server_pid_by_port(port: int) -> int | None:
    """Windows 下 spawn 的 python 可能是 shim：直接按监听端口反查真实服务 PID。"""
    try:
        out = subprocess.run(
            ["netstat", "-ano", "-p", "tcp"],
            capture_output=True, text=True, timeout=15,
        ).stdout
        for line in out.splitlines():
            parts = line.split()
            if len(parts) >= 4 and parts[1] == f"127.0.0.1:{port}" and parts[3] == "LISTENING":
                return int(parts[4])
    except Exception:
        return None
    return None


def working_set_mb(pid: int | None) -> float | None:
    if pid is None:
        return None
    try:
        out = subprocess.run(
            ["powershell", "-NoProfile", "-Command",
             f"(Get-Process -Id {pid}).WorkingSet64 / 1MB"],
            capture_output=True, text=True, timeout=15,
        ).stdout.strip()
        return round(float(out), 1)
    except Exception:
        return None


def main() -> None:
    port = 8931
    with tempfile.TemporaryDirectory() as td:
        t0 = time.perf_counter()
        subprocess.run(
            [sys.executable, str(CODE_WEB / "fixtures" / "gen_synthetic.py"),
             "--out", td, "--windows", "720"],
            check=True, cwd=str(REPO),
        )
        gen_s = round(time.perf_counter() - t0, 1)
        n_files = sum(1 for p in Path(td).rglob("*") if p.is_file())

        proc = subprocess.Popen(
            [sys.executable, "-m", "server.app", "--data", td,
             "--dist", str(FRONTEND_DIST), "--host", "127.0.0.1", "--port", str(port)],
            cwd=str(CODE_WEB), stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
        )
        try:
            startup_ms, _ = wait_health(port)
            # 找到 720 窗口会话
            _, sessions = get(port, "/sessions")
            sid = None
            for s in sessions.get("sessions", []):
                if s.get("note") and "资源测量" in str(s.get("note")):
                    sid = s["session_id"]
                    break
            if sid is None:
                sid = sessions["sessions"][-1]["session_id"]
            match = next((s for s in sessions.get("sessions", [])
                          if s.get("note") and "资源测量" in str(s.get("note"))), None)
            scope = (match or sessions["sessions"][0]).get("scopes", [{}])[0].get("scope_id")
            _, zones = get(port, f"/zones?session_id={sid}&scope={scope}")
            zid = zones["zones"][0]

            health_ms, _ = get(port, "/health")
            # 首查取回全部点（500/页上限，翻页累计计时）
            series_ms = 0.0
            sbody: dict = {}
            off = 0
            while True:
                ms, sbody = get(
                    port, f"/series?session_id={sid}&zone_id={zid}&scope={scope}"
                    f"&metric=headcount&offset={off}&limit=500")
                series_ms += ms
                n = len(sbody.get("points", []))
                off += n
                if n == 0 or off >= sbody.get("total", 0):
                    break
            latest = []
            for _ in range(50):
                ms, _ = get(port, f"/result/latest?session_id={sid}&zone_id={zid}&scope={scope}")
                latest.append(ms)
            latest.sort()
            p50 = latest[len(latest) // 2]
            result = {
                "数据集文件数": n_files,
                "生成耗时_s": gen_s,
                "服务启动含全量扫描_ms": round(startup_ms, 1),
                "health_ms": round(health_ms, 1),
                "series首查720点_ms": round(series_ms, 1),
                "series_total": sbody.get("total"),
                "latest_p50_ms": round(p50, 1),
                "latest_max_ms": round(latest[-1], 1),
                "进程工作集_MB": working_set_mb(server_pid_by_port(port)),
                "平台": "Windows 开发机（非 RK3588 实测）",
            }
            OUT_LOG.write_text(json.dumps(result, ensure_ascii=False, indent=1) + "\n",
                               encoding="utf-8")
            print(json.dumps(result, ensure_ascii=False, indent=1))
        finally:
            proc.terminate()
            try:
                proc.wait(timeout=10)
            except subprocess.TimeoutExpired:
                proc.kill()


if __name__ == "__main__":
    main()
