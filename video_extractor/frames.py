"""从视频按时间点/间隔提取帧."""

from __future__ import annotations

import subprocess
from pathlib import Path

from .utils import (
    FFmpegError,
    ensure_ffmpeg,
    ensure_ffprobe,
    info,
    natural_key,
    parse_time,
)

FRAME_EXTS = {".png": "-png", ".jpg": "-mjpeg", ".bmp": "-bmp"}


def probe_duration(video: str) -> float:
    """用 ffprobe 获取视频时长(秒)."""
    ffprobe = ensure_ffprobe()
    cmd = [
        ffprobe,
        "-v", "error",
        "-show_entries", "format=duration",
        "-of", "default=noprint_wrappers=1:nokey=1",
        video,
    ]
    proc = subprocess.run(cmd, capture_output=True, text=True)
    if proc.returncode != 0:
        raise FFmpegError(f"无法读取视频时长: {video}\n{proc.stderr[-500:]}")
    try:
        return float(proc.stdout.strip())
    except ValueError:
        raise FFmpegError(f"无法解析时长输出: {proc.stdout!r}")


def _frame_at(
    video: str,
    out: Path,
    time_sec: float,
    ext: str,
    width: int | None,
    quiet: bool,
) -> None:
    ffmpeg = ensure_ffmpeg()
    vf = []
    if width:
        vf.append(f"scale={width}:-2")
    cmd = [ffmpeg, "-y", "-hide_banner", "-loglevel", "error"]
    cmd += ["-ss", f"{time_sec:.3f}", "-i", video, "-frames:v", "1"]
    if vf:
        cmd += ["-vf", ",".join(vf)]
    cmd += [str(out)]
    proc = subprocess.run(cmd, capture_output=True, text=True)
    if proc.returncode != 0:
        raise FFmpegError(f"抽帧失败 @ {time_sec:.3f}s:\n{proc.stderr[-500:]}")
    if not out.exists() or out.stat().st_size == 0:
        raise FFmpegError(f"抽帧失败 @ {time_sec:.3f}s: 时间点超出视频范围或未生成文件")
    if not quiet:
        info(f"帧已保存: {out}")


def extract_frames(
    video: str,
    mode: str,
    value: str | float,
    out_dir: str | None = None,
    ext: str = ".png",
    width: int | None = None,
    quiet: bool = False,
) -> list[str]:
    """从视频提取帧.

    Args:
        video: 输入视频路径.
        mode: "interval" 每 N 秒抽一帧 / "times" 按逗号分隔的时间点抽帧.
        value: interval 时为秒数, times 时为 "1,5,10" 或 "0:05,1:30".
        out_dir: 输出目录, 默认与源视频同目录.
        ext: .png/.jpg/.bmp.
        width: 可选缩放宽度 (保持宽高比).
        quiet: 静默输出.

    Returns:
        输出文件路径列表.
    """
    if ext not in FRAME_EXTS:
        raise FFmpegError(f"不支持的图片格式: {ext}, 可选 {sorted(FRAME_EXTS)}")

    src = Path(video)
    out_root = Path(out_dir) if out_dir else src.parent
    out_root.mkdir(parents=True, exist_ok=True)
    out_dir = str(out_root)

    if mode == "interval":
        seconds = float(value)
        if seconds <= 0:
            raise ValueError("间隔秒数必须 > 0")
        duration = probe_duration(video)
        times = []
        t = 0.0
        while t < duration - 0.05:
            times.append(t)
            t += seconds
        if not times:
            times = [0.0]
    elif mode == "times":
        times = [parse_time(part) for part in str(value).split(",") if part.strip()]
        if not times:
            raise ValueError("时间点不能为空")
    else:
        raise ValueError(f"未知抽帧模式: {mode}, 可选 interval/times")

    saved: list[str] = []
    for t in times:
        out = out_root / f"{src.stem}_frame_{natural_key(t).replace(':', '-')}{ext}"
        _frame_at(video, out, t, ext, width, quiet)
        saved.append(str(out))
    info(f"共提取 {len(saved)} 帧 -> {out_dir}")
    return saved


def extract_single_frame(
    video: str,
    time: str | float,
    out: str | None = None,
    out_dir: str | None = None,
    ext: str = ".png",
    width: int | None = None,
    quiet: bool = False,
) -> str:
    """提取单个时间点的帧.

    Args:
        video: 输入视频.
        time: 时间点 (mm:ss 或 hh:mm:ss 或秒).
        out: 输出文件路径, 优先于 out_dir.
        out_dir: 输出目录, 默认与源视频同目录.
        ext: .png/.jpg/.bmp.
        width: 可选缩放宽度.
        quiet: 静默输出.

    Returns:
        输出文件路径.
    """
    if ext not in FRAME_EXTS:
        raise FFmpegError(f"不支持的图片格式: {ext}, 可选 {sorted(FRAME_EXTS)}")
    seconds = parse_time(str(time))
    src = Path(video)
    if out:
        target = Path(out)
    elif out_dir:
        target = Path(out_dir) / f"{src.stem}_frame{ext}"
    else:
        target = src.with_name(f"{src.stem}_frame{ext}")
    target.parent.mkdir(parents=True, exist_ok=True)
    _frame_at(video, target, seconds, ext, width, quiet)
    return str(target)