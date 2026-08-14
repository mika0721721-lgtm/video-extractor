"""ffmpeg 调用与通用工具函数."""

from __future__ import annotations

import shutil
import subprocess
import sys
from pathlib import Path


class FFmpegError(RuntimeError):
    """ffmpeg 执行失败."""


def ensure_ffmpeg() -> str:
    """返回 ffmpeg 路径，未安装则给出明确提示."""
    path = shutil.which("ffmpeg")
    if not path:
        raise FFmpegError(
            "未找到 ffmpeg。请先安装:\n"
            "  Ubuntu/Debian: sudo apt install ffmpeg\n"
            "  macOS:         brew install ffmpeg\n"
            "  Windows:       choco install ffmpeg 或 winget install ffmpeg"
        )
    return path


def ensure_ffprobe() -> str:
    path = shutil.which("ffprobe")
    if not path:
        raise FFmpegError("未找到 ffprobe，请随 ffmpeg 一起安装。")
    return path


def run_ffmpeg(args: list[str], quiet: bool = False) -> None:
    """执行 ffmpeg 命令，失败抛异常."""
    ffmpeg = ensure_ffmpeg()
    cmd = [ffmpeg, "-y", *args]
    if quiet:
        cmd += ["-hide_banner", "-loglevel", "error"]
    proc = subprocess.run(cmd, capture_output=True, text=True)
    if proc.returncode != 0:
        raise FFmpegError(
            f"ffmpeg 执行失败 (exit={proc.returncode})\n"
            f"命令: {' '.join(cmd)}\n"
            f"stderr: {proc.stderr[-2000:]}"
        )


def resolve_output(path: str, out_dir: str | None, default_stem: str, ext: str) -> Path:
    """计算输出路径: out_dir 优先，否则与源视频同目录."""
    src = Path(path)
    if out_dir:
        out = Path(out_dir) / f"{default_stem}{ext}"
    else:
        out = src.with_name(f"{default_stem}{ext}")
    out.parent.mkdir(parents=True, exist_ok=True)
    return out


def natural_key(value: float | str) -> str:
    """把秒数时间戳转成 mm:ss.xxx 形式."""
    if isinstance(value, str):
        value = float(value)
    h = int(value // 3600)
    m = int((value % 3600) // 60)
    s = value % 60
    if h:
        return f"{h}:{m:02d}:{s:06.3f}"
    return f"{m:02d}:{s:06.3f}"


def parse_time(value: str) -> float:
    """解析 hh:mm:ss(.xxx) 或 mm:ss(.xxx) 或纯秒."""
    parts = value.strip().split(":")
    if len(parts) == 1:
        return float(parts[0])
    if len(parts) == 2:
        m, s = parts
        return int(m) * 60 + float(s)
    if len(parts) == 3:
        h, m, s = parts
        return int(h) * 3600 + int(m) * 60 + float(s)
    raise ValueError(f"无法解析时间: {value!r}")


def error(msg: str) -> None:
    print(f"[错误] {msg}", file=sys.stderr)


def info(msg: str) -> None:
    print(f"[信息] {msg}")