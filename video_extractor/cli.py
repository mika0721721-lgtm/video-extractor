"""命令行入口."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from . import __version__
from .audio import extract_audio
from .clip import extract_clip
from .download import DownloadError, download_video, get_video_info
from .frames import extract_frames, extract_single_frame
from .subtitles import extract_subtitle, list_subtitles
from .utils import FFmpegError, error, info

VIDEO_EXTS = {".mp4", ".mkv", ".mov", ".avi", ".webm", ".flv", ".ts", ".m4v", ".wmv"}

PARSER = argparse.ArgumentParser(
    prog="video-extractor",
    description="全能视频提取工具: 音频 / 帧 / 字幕 / 在线下载 / GUI",
)
PARSER.add_argument("-v", "--version", action="version", version=f"%(prog)s {__version__}")
SUBS = PARSER.add_subparsers(dest="command", metavar="命令")


def _video_files(paths: list[str], recursive: bool = False) -> list[str]:
    """把输入的路径/目录/通配符展开成视频文件列表."""
    files: list[str] = []
    for p in paths:
        path = Path(p)
        if path.is_dir():
            pattern = "**/*" if recursive else "*"
            files.extend(
                str(f) for f in path.glob(pattern)
                if f.is_file() and f.suffix.lower() in VIDEO_EXTS
            )
        elif path.is_file():
            files.append(str(path))
        else:
            # 支持 shell 已展开的通配符或不存在路径的提示
            error(f"找不到文件: {p}")
    return files


# ---- audio ----
pa = SUBS.add_parser("audio", help="提取音频 (支持多个文件)")
pa.add_argument("input", nargs="+", help="视频路径, 可多个/目录")
pa.add_argument("-r", "--recursive", action="store_true", help="输入为目录时递归查找")
pa.add_argument("-f", "--format", dest="fmt", default="mp3",
                choices=["mp3", "wav", "m4a", "ogg", "flac"], help="音频格式 (默认 mp3)")
pa.add_argument("-s", "--start", help="起始时间, 如 1:30")
pa.add_argument("-e", "--end", help="结束时间, 如 2:45")
pa.add_argument("-o", "--out", help="输出目录")
pa.add_argument("-q", "--quiet", action="store_true", help="静默日志")

# ---- frame ----
pf = SUBS.add_parser("frame", help="提取视频帧 (支持多个文件)")
pf.add_argument("input", nargs="+", help="视频路径, 可多个/目录")
pf.add_argument("-r", "--recursive", action="store_true", help="输入为目录时递归查找")
pf.add_argument("--single", metavar="TIME", help="提取单个时间点的帧, 如 1:30 或 90.5")
pf.add_argument("--interval", type=float, metavar="SEC", help="每 N 秒抽一帧")
pf.add_argument("--times", metavar="T1,T2", help="按逗号分隔时间点抽帧, 如 0:05,1:30")
pf.add_argument("-e", "--ext", default=".png", choices=[".png", ".jpg", ".bmp"], help="图片格式 (默认 .png)")
pf.add_argument("-w", "--width", type=int, help="缩放宽度 (保持宽高比)")
pf.add_argument("-o", "--out", help="输出目录")
pf.add_argument("-q", "--quiet", action="store_true", help="静默日志")

# ---- subtitle ----
ps = SUBS.add_parser("subtitle", help="提取字幕 (支持多个文件)")
ps.add_argument("input", nargs="+", help="视频路径, 可多个/目录")
ps.add_argument("-r", "--recursive", action="store_true", help="输入为目录时递归查找")
ps.add_argument("--list", action="store_true", help="仅列出视频中的字幕流")
ps.add_argument("--index", type=int, help="字幕流序号 (0 起), 默认自动选第一个")
ps.add_argument("-f", "--format", dest="fmt", default="srt",
                choices=["srt", "ass", "vtt"], help="字幕格式 (默认 srt)")
ps.add_argument("-o", "--out", help="输出目录")
ps.add_argument("-q", "--quiet", action="store_true", help="静默日志")

# ---- clip ----
pc = SUBS.add_parser("clip", help="截取视频片段 (支持多个文件)")
pc.add_argument("input", nargs="+", help="视频路径, 可多个/目录")
pc.add_argument("-r", "--recursive", action="store_true", help="输入为目录时递归查找")
pc.add_argument("-s", "--start", required=True, help="开始时间, 如 1:30")
pc.add_argument("-e", "--end", required=True, help="结束时间, 如 2:45")
pc.add_argument("--height", type=int, choices=[144, 240, 360, 480, 720, 1080],
                help="输出画质高度, 不指定则保持原画")
pc.add_argument("-o", "--out", help="输出目录")
pc.add_argument("-q", "--quiet", action="store_true", help="静默日志")

# ---- download ----
pd = SUBS.add_parser("download", help="下载在线视频 (yt-dlp)")
pd.add_argument("url", help="视频链接, 支持空格分隔多个 URL")
pd.add_argument("-o", "--out", default="downloads", help="输出目录 (默认 ./downloads)")
pd.add_argument("-a", "--audio", action="store_true", help="只下载音频 (mp3)")
pd.add_argument("-s", "--subtitles", action="store_true", help="同时下载字幕")
pd.add_argument("-r", "--quality", metavar="H", help="画质高度, 如 1080 / 720")
pd.add_argument("--proxy", help="代理地址, 如 http://127.0.0.1:7890")
pd.add_argument("--info", action="store_true", help="只查询视频信息, 不下载")

# ---- batch ----
pb = SUBS.add_parser("batch", help="批量处理目录下的所有视频")
pb.add_argument("directory", help="要扫描的视频目录")
pb.add_argument("--mode", required=True, choices=["audio", "frame", "subtitle"],
                help="处理模式")
pb.add_argument("-r", "--recursive", action="store_true", help="递归扫描子目录")
pb.add_argument("-f", "--format", dest="fmt", default="mp3",
                choices=["mp3", "wav", "m4a", "ogg", "flac", "srt", "ass", "vtt"],
                help="输出格式 (audio: 音频格式, subtitle: 字幕格式)")
pb.add_argument("--single", metavar="TIME", help="frame 模式: 单帧时间点")
pb.add_argument("--interval", type=float, metavar="SEC", help="frame 模式: 间隔秒数")
pb.add_argument("--times", metavar="T1,T2", help="frame 模式: 时间点列表")
pb.add_argument("--ext", "-e", default=".png", choices=[".png", ".jpg", ".bmp"], help="frame 模式: 图片格式")
pb.add_argument("--width", "-w", type=int, help="frame 模式: 缩放宽度")
pb.add_argument("-o", "--out", help="输出目录 (默认与源视频同目录)")
pb.add_argument("-q", "--quiet", action="store_true", help="静默日志")

# ---- gui ----
pg = SUBS.add_parser("gui", help="启动图形界面")

# ---- web ----
pw = SUBS.add_parser("web", help="启动 Web 后端 (Python 提取服务)")
pw.add_argument("--host", default="0.0.0.0", help="监听地址 (默认 0.0.0.0)")
pw.add_argument("--port", type=int, default=8080, help="监听端口 (默认 8080)")


def main(argv: list[str] | None = None) -> int:
    args = PARSER.parse_args(argv)
    try:
        return _dispatch(args)
    except (FFmpegError, DownloadError) as e:
        error(str(e))
        return 1
    except (ValueError, OSError) as e:
        error(str(e))
        return 1


def _dispatch(args: argparse.Namespace) -> int:
    if args.command == "audio":
        for video in _video_files(args.input, args.recursive):
            extract_audio(video, fmt=args.fmt, start=args.start, end=args.end,
                          out_dir=args.out, quiet=args.quiet)
    elif args.command == "frame":
        for video in _video_files(args.input, args.recursive):
            if args.single is not None:
                extract_single_frame(video, args.single, out_dir=args.out,
                                     ext=args.ext, width=args.width, quiet=args.quiet)
            elif args.interval is not None:
                extract_frames(video, "interval", args.interval, out_dir=args.out,
                               ext=args.ext, width=args.width, quiet=args.quiet)
            elif args.times is not None:
                extract_frames(video, "times", args.times, out_dir=args.out,
                               ext=args.ext, width=args.width, quiet=args.quiet)
            else:
                PARSER.parse_args([args.command, "--help"])
                return 1
    elif args.command == "subtitle":
        for video in _video_files(args.input, args.recursive):
            if args.list:
                for line in list_subtitles(video):
                    info(line)
            else:
                extract_subtitle(video, stream_index=args.index, fmt=args.fmt,
                                 out_dir=args.out, quiet=args.quiet)
    elif args.command == "clip":
        for video in _video_files(args.input, args.recursive):
            extract_clip(video, start=args.start, end=args.end, height=args.height,
                         out_dir=args.out, quiet=args.quiet)
    elif args.command == "download":
        if args.info:
            info_video(args.url, args.proxy)
        else:
            download_video(args.url, out_dir=args.out, audio_only=args.audio,
                           subtitles=args.subtitles, quality=args.quality,
                           proxy=args.proxy)
    elif args.command == "batch":
        return _run_batch(args)
    elif args.command == "gui":
        return _run_gui()
    elif args.command == "web":
        return _run_web(args)
    else:
        PARSER.print_help()
        return 1
    return 0


def _run_batch(args: argparse.Namespace) -> int:
    from pathlib import Path

    videos = _video_files([args.directory], args.recursive)
    if not videos:
        error(f"目录中未找到视频文件: {args.directory}")
        return 1
    info(f"批量处理 {len(videos)} 个视频 (模式: {args.mode})")
    failed = 0
    for video in videos:
        try:
            if args.mode == "audio":
                extract_audio(video, fmt=args.fmt, out_dir=args.out, quiet=args.quiet)
            elif args.mode == "frame":
                if args.single is not None:
                    extract_single_frame(video, args.single, out_dir=args.out,
                                         ext=args.ext, width=args.width, quiet=args.quiet)
                elif args.interval is not None:
                    extract_frames(video, "interval", args.interval, out_dir=args.out,
                                   ext=args.ext, width=args.width, quiet=args.quiet)
                elif args.times is not None:
                    extract_frames(video, "times", args.times, out_dir=args.out,
                                   ext=args.ext, width=args.width, quiet=args.quiet)
                else:
                    error(f"frame 模式需指定 --single/--interval/--times 之一")
                    return 1
            elif args.mode == "subtitle":
                extract_subtitle(video, fmt=args.fmt, out_dir=args.out, quiet=args.quiet)
        except (FFmpegError, ValueError, OSError) as e:
            error(f"处理失败 {video}: {e}")
            failed += 1
    info(f"批量完成: 成功 {len(videos) - failed}, 失败 {failed}")
    return 1 if failed else 0


def _run_gui() -> int:
    from .gui import launch

    launch()
    return 0


def _run_web(args: argparse.Namespace) -> int:
    from ..server import app

    app.run(host=args.host, port=args.port, debug=False, threaded=True)
    return 0


def info_video(url: str, proxy: str | None) -> None:
    try:
        d = get_video_info(url, proxy=proxy)
    except DownloadError as e:
        error(str(e))
        return
    info(f"标题: {d['title']}")
    info(f"时长: {d['duration']} 秒")
    info(f"分辨率: {d['resolution']}")
    info(f"上传者: {d['uploader']}")
    info(f"可用格式: {d['formats']} 种")


if __name__ == "__main__":
    sys.exit(main())