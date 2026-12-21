"""在验证驱动中托管本轮直接启动的前台服务。只使用 Python 标准库。"""
from contextlib import contextmanager
import math
from pathlib import Path
import subprocess
import tempfile
import time


@contextmanager
def service(argv, probe, *, timeout=10, cwd=None):
    """probe(pid, temporary_dir, remaining_seconds) 必须验证实例身份及关键依赖。"""
    if not isinstance(argv, (tuple, list)) or not argv or not callable(probe):
        raise ValueError("需要已核实的前台命令参数和只读探测函数")
    if not math.isfinite(timeout) or timeout <= 0:
        raise ValueError("必须指定有限的正超时")
    with tempfile.TemporaryDirectory(prefix="openx-verify-") as work:
        folder = Path(work)
        # 驱动通过最后一个参数接收本轮的空目录，证据另存到调用方指定位置。
        child = subprocess.Popen([*argv, work], cwd=cwd, stdin=subprocess.DEVNULL,
                                 stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        try:
            deadline = time.monotonic() + timeout
            while True:
                if child.poll() is not None:
                    raise RuntimeError(f"实例提前退出，退出码 {child.returncode}")
                left = deadline - time.monotonic()
                if left <= 0:
                    raise TimeoutError("等待实例与依赖就绪超时")
                ready = probe(child.pid, folder, left)
                if ready and time.monotonic() < deadline and child.poll() is None:
                    yield child, folder
                    break
                time.sleep(min(0.05, max(0, deadline - time.monotonic())))
        finally:
            if child.poll() is None:
                child.terminate()
                try:
                    child.wait(timeout=2)
                except subprocess.TimeoutExpired:
                    child.kill()
                    child.wait(timeout=2)
