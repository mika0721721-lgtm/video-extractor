"""tkinter 图形界面: 选文件/填参数/一键执行."""

from __future__ import annotations

import queue
import threading
import tkinter as tk
from pathlib import Path
from tkinter import filedialog, messagebox, ttk

from .audio import extract_audio
from .download import DownloadError, download_video
from .frames import extract_frames, extract_single_frame
from .subtitles import extract_subtitle
from .utils import FFmpegError


class VideoExtractorApp(tk.Tk):
    def __init__(self) -> None:
        super().__init__()
        self.title("视频提取工具")
        self.geometry("760x620")
        self.minsize(640, 520)

        self.log_q: queue.Queue[str] = queue.Queue()
        self.files: list[str] = []

        self._build_filebar()
        self._build_notebook()
        self._build_log()
        self.after(100, self._drain_log)

    # ---------- 文件选择区 ----------
    def _build_filebar(self) -> None:
        bar = ttk.Frame(self, padding=8)
        bar.pack(fill="x")
        ttk.Label(bar, text="视频文件:").pack(side="left")
        self.file_var = tk.StringVar(value="未选择文件")
        ttk.Entry(bar, textvariable=self.file_var, state="readonly").pack(
            side="left", fill="x", expand=True, padx=6)
        ttk.Button(bar, text="选择文件", command=self._pick_files).pack(side="left")
        ttk.Button(bar, text="选择目录", command=self._pick_dir).pack(side="left", padx=(6, 0))
        ttk.Button(bar, text="清空", command=self._clear_files).pack(side="left", padx=(6, 0))

    def _pick_files(self) -> None:
        files = filedialog.askopenfilenames(
            title="选择视频",
            filetypes=[("视频文件", "*.mp4 *.mkv *.mov *.avi *.webm *.flv *.ts *.m4v *.wmv")],
        )
        if files:
            self.files = list(files)
            self.file_var.set(f"{len(self.files)} 个文件: " + " ; ".join(Path(f).name for f in files[:3]))

    def _pick_dir(self) -> None:
        d = filedialog.askdirectory(title="选择包含视频的目录")
        if d:
            exts = {".mp4", ".mkv", ".mov", ".avi", ".webm", ".flv", ".ts", ".m4v", ".wmv"}
            self.files = [str(f) for f in Path(d).rglob("*") if f.suffix.lower() in exts]
            self.file_var.set(f"{len(self.files)} 个文件 (来自目录: {d})")

    def _clear_files(self) -> None:
        self.files = []
        self.file_var.set("未选择文件")

    # ---------- 操作页签 ----------
    def _build_notebook(self) -> None:
        nb = ttk.Notebook(self)
        nb.pack(fill="both", expand=True, padx=8, pady=(0, 8))
        self.nb = nb
        nb.add(self._tab_audio(), text="提取音频")
        nb.add(self._tab_frame(), text="提取帧")
        nb.add(self._tab_subtitle(), text="提取字幕")
        nb.add(self._tab_download(), text="下载视频")

    def _outdir_frame(self, parent: ttk.Frame) -> ttk.Entry:
        row = ttk.Frame(parent)
        row.pack(fill="x", pady=3)
        ttk.Label(row, text="输出目录:").pack(side="left")
        var = tk.StringVar(value="")
        ent = ttk.Entry(row, textvariable=var)
        ent.pack(side="left", fill="x", expand=True, padx=6)
        ttk.Button(row, text="浏览",
                   command=lambda: var.set(filedialog.askdirectory() or var.get())).pack(side="left")
        return ent

    def _tab_audio(self) -> ttk.Frame:
        f = ttk.Frame(self.nb, padding=10)
        row = ttk.Frame(f)
        row.pack(fill="x", pady=3)
        ttk.Label(row, text="格式:").pack(side="left")
        self.audio_fmt = tk.StringVar(value="mp3")
        ttk.Combobox(row, textvariable=self.audio_fmt, state="readonly", width=8,
                     values=["mp3", "wav", "m4a", "ogg", "flac"]).pack(side="left", padx=6)
        ttk.Label(row, text="起止时间(可选):").pack(side="left", padx=(12, 0))
        self.audio_start = tk.StringVar()
        ttk.Entry(row, textvariable=self.audio_start, width=8).pack(side="left", padx=4)
        ttk.Label(row, text="~").pack(side="left")
        self.audio_end = tk.StringVar()
        ttk.Entry(row, textvariable=self.audio_end, width=8).pack(side="left", padx=4)
        self.audio_out = self._outdir_frame(f)
        self._run_button(f, "提取音频", self._do_audio)
        return f

    def _tab_frame(self) -> ttk.Frame:
        f = ttk.Frame(self.nb, padding=10)
        row = ttk.Frame(f)
        row.pack(fill="x", pady=3)
        ttk.Label(row, text="模式:").pack(side="left")
        self.frame_mode = tk.StringVar(value="interval")
        ttk.Combobox(row, textvariable=self.frame_mode, state="readonly", width=12,
                     values=["interval 按间隔", "times 指定时间点", "single 单帧"]).pack(side="left", padx=6)
        ttk.Label(row, text="参数:").pack(side="left")
        self.frame_val = tk.StringVar(value="5")
        ttk.Entry(row, textvariable=self.frame_val, width=16).pack(side="left", padx=6)
        ttk.Label(row, text="提示: interval=秒 / times=0:05,1:30 / single=1:30").pack(side="left")

        row2 = ttk.Frame(f)
        row2.pack(fill="x", pady=3)
        ttk.Label(row2, text="格式:").pack(side="left")
        self.frame_ext = tk.StringVar(value=".png")
        ttk.Combobox(row2, textvariable=self.frame_ext, state="readonly", width=8,
                     values=[".png", ".jpg", ".bmp"]).pack(side="left", padx=6)
        ttk.Label(row2, text="缩放宽度(可选):").pack(side="left")
        self.frame_width = tk.StringVar(value="")
        ttk.Entry(row2, textvariable=self.frame_width, width=8).pack(side="left", padx=6)

        self.frame_out = self._outdir_frame(f)
        self._run_button(f, "提取帧", self._do_frame)
        return f

    def _tab_subtitle(self) -> ttk.Frame:
        f = ttk.Frame(self.nb, padding=10)
        row = ttk.Frame(f)
        row.pack(fill="x", pady=3)
        ttk.Label(row, text="格式:").pack(side="left")
        self.sub_fmt = tk.StringVar(value="srt")
        ttk.Combobox(row, textvariable=self.sub_fmt, state="readonly", width=8,
                     values=["srt", "ass", "vtt"]).pack(side="left", padx=6)
        ttk.Label(row, text="字幕流序号(留空自动):").pack(side="left")
        self.sub_index = tk.StringVar(value="")
        ttk.Entry(row, textvariable=self.sub_index, width=6).pack(side="left", padx=6)
        self.sub_out = self._outdir_frame(f)
        self._run_button(f, "提取字幕", self._do_subtitle)
        return f

    def _tab_download(self) -> ttk.Frame:
        f = ttk.Frame(self.nb, padding=10)
        row = ttk.Frame(f)
        row.pack(fill="x", pady=3)
        ttk.Label(row, text="URL:").pack(side="left")
        self.dl_url = tk.StringVar()
        ttk.Entry(row, textvariable=self.dl_url).pack(side="left", fill="x", expand=True, padx=6)
        row2 = ttk.Frame(f)
        row2.pack(fill="x", pady=3)
        self.dl_audio = tk.BooleanVar(value=False)
        ttk.Checkbutton(row2, text="仅音频", variable=self.dl_audio).pack(side="left")
        self.dl_sub = tk.BooleanVar(value=False)
        ttk.Checkbutton(row2, text="带字幕", variable=self.dl_sub).pack(side="left", padx=6)
        ttk.Label(row2, text="画质:").pack(side="left")
        self.dl_quality = tk.StringVar(value="")
        ttk.Entry(row2, textvariable=self.dl_quality, width=8).pack(side="left", padx=4)
        self.dl_out = self._outdir_frame(f)
        self._run_button(f, "开始下载", self._do_download)
        return f

    def _run_button(self, parent: ttk.Frame, text: str, cmd) -> None:
        b = ttk.Button(parent, text=text, command=cmd)
        b.pack(pady=6)

    # ---------- 日志区 ----------
    def _build_log(self) -> None:
        frame = ttk.Frame(self, padding=(8, 0, 8, 8))
        frame.pack(fill="both", expand=True)
        self.log = tk.Text(frame, height=10, state="disabled", wrap="word")
        sb = ttk.Scrollbar(frame, command=self.log.yview)
        self.log.configure(yscrollcommand=sb.set)
        sb.pack(side="right", fill="y")
        self.log.pack(side="left", fill="both", expand=True)

    def _log(self, msg: str) -> None:
        self.log_q.put(msg)

    def _drain_log(self) -> None:
        try:
            while True:
                msg = self.log_q.get_nowait()
                self.log.configure(state="normal")
                self.log.insert("end", msg + "\n")
                self.log.see("end")
                self.log.configure(state="disabled")
        except queue.Empty:
            pass
        self.after(100, self._drain_log)

    def _require_files(self) -> bool:
        if not self.files:
            self._log("[错误] 请先选择视频文件 (顶部选择文件/目录)")
            return False
        return True

    def _thread(self, target, *args) -> None:
        def runner():
            try:
                target(*args)
                self._log("[完成] 任务结束")
            except (FFmpegError, DownloadError, ValueError, OSError) as e:
                self._log(f"[错误] {e}")

        threading.Thread(target=runner, daemon=True).start()

    # ---------- 各操作 ----------
    def _do_audio(self) -> None:
        if not self._require_files():
            return
        fmt = self.audio_fmt.get()
        start = self.audio_start.get().strip() or None
        end = self.audio_end.get().strip() or None
        out = self.audio_out.get().strip() or None
        self._log(f"[开始] 提取音频 -> {fmt}, 共 {len(self.files)} 个文件")
        self._thread(_run_audio_batch, list(self.files), fmt, start, end, out, self._log)

    def _do_frame(self) -> None:
        if not self._require_files():
            return
        mode_raw = self.frame_mode.get()
        mode = "interval" if "interval" in mode_raw else ("times" if "times" in mode_raw else "single")
        val = self.frame_val.get().strip()
        ext = self.frame_ext.get()
        width = self.frame_width.get().strip() or None
        if width:
            width = int(width)
        out = self.frame_out.get().strip() or None
        self._log(f"[开始] 抽帧 ({mode}: {val}) , 共 {len(self.files)} 个文件")
        self._thread(_run_frame_batch, list(self.files), mode, val, ext, width, out, self._log)

    def _do_subtitle(self) -> None:
        if not self._require_files():
            return
        fmt = self.sub_fmt.get()
        idx_raw = self.sub_index.get().strip()
        idx = int(idx_raw) if idx_raw else None
        out = self.sub_out.get().strip() or None
        self._log(f"[开始] 提取字幕 -> {fmt}, 共 {len(self.files)} 个文件")
        self._thread(_run_subtitle_batch, list(self.files), fmt, idx, out, self._log)

    def _do_download(self) -> None:
        url = self.dl_url.get().strip()
        if not url:
            self._log("[错误] 请填写视频 URL")
            return
        out = self.dl_out.get().strip() or "downloads"
        quality = self.dl_quality.get().strip() or None
        self._log(f"[开始] 下载: {url}")
        self._thread(_run_download, url, out, self.dl_audio.get(), self.dl_sub.get(),
                     quality, self._log)


def _run_audio_batch(files, fmt, start, end, out, log) -> None:
    for v in files:
        try:
            log(f"  -> {Path(v).name}")
            extract_audio(v, fmt=fmt, start=start, end=end, out_dir=out, quiet=True)
        except (FFmpegError, ValueError, OSError) as e:
            log(f"  [失败] {Path(v).name}: {e}")


def _run_frame_batch(files, mode, val, ext, width, out, log) -> None:
    for v in files:
        try:
            log(f"  -> {Path(v).name}")
            if mode == "single":
                extract_single_frame(v, val, out_dir=out, ext=ext, width=width, quiet=True)
            else:
                extract_frames(v, mode, val, out_dir=out, ext=ext, width=width, quiet=True)
        except (FFmpegError, ValueError, OSError) as e:
            log(f"  [失败] {Path(v).name}: {e}")


def _run_subtitle_batch(files, fmt, idx, out, log) -> None:
    for v in files:
        try:
            log(f"  -> {Path(v).name}")
            extract_subtitle(v, stream_index=idx, fmt=fmt, out_dir=out, quiet=True)
        except (FFmpegError, ValueError, OSError) as e:
            log(f"  [失败] {Path(v).name}: {e}")


def _run_download(url, out, audio, sub, quality, log) -> None:
    try:
        download_video(url, out_dir=out, audio_only=audio, subtitles=sub,
                       quality=quality)
    except (DownloadError, ValueError, OSError) as e:
        log(f"[失败] {e}")


def launch() -> None:
    app = VideoExtractorApp()
    app.mainloop()


if __name__ == "__main__":
    launch()