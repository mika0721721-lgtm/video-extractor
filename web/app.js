/* 全局状态 */
const CORE_BASE = "https://unpkg.com/@ffmpeg/core@0.12.6/dist/umd";
const MAX_WARN_SIZE = 200 * 1024 * 1024; // 200MB 提醒

let backendMode = false; // true: 使用 Python 后端; false: 浏览器内 ffmpeg.wasm
let ffmpeg = null;
let engineLoaded = false;
let busy = false;

const $ = (id) => document.getElementById(id);
const logBox = $("logBox");
const statusEl = $("engineStatus");
const progressBar = $("progressBar");
const resultsEl = $("results");

/* ---------- 工具 ---------- */
function setStatus(text, cls) {
  statusEl.textContent = text;
  statusEl.className = "badge " + cls;
}

function appendLog(msg, cls) {
  const line = document.createElement("div");
  if (cls) line.className = cls;
  line.textContent = msg;
  logBox.appendChild(line);
  logBox.scrollTop = logBox.scrollHeight;
}

function setProgress(pct) {
  progressBar.style.width = Math.max(0, Math.min(100, pct)) + "%";
}

function extOf(name) {
  const i = name.lastIndexOf(".");
  return i < 0 ? "" : name.slice(i);
}

function inputName(file) {
  return "input" + (extOf(file.name) || ".mp4");
}

function parseSeconds(str) {
  if (!str) return null;
  str = str.trim();
  const parts = str.split(":");
  if (parts.length === 1) return parseFloat(parts[0]);
  if (parts.length === 2) return parseInt(parts[0], 10) * 60 + parseFloat(parts[1]);
  if (parts.length === 3)
    return parseInt(parts[0], 10) * 3600 + parseInt(parts[1], 10) * 60 + parseFloat(parts[2]);
  return NaN;
}

function mkSuffix() {
  return "_" + new Date().getTime();
}

function addResult(name, extra) {
  const item = document.createElement("div");
  item.className = "result-item";
  const span = document.createElement("span");
  span.className = "fname";
  span.textContent = (extra ? extra + " · " : "") + name;
  item.appendChild(span);
  resultsEl.appendChild(item);
}

function downloadBlob(name, blob) {
  const url = URL.createObjectURL(blob);
  const a = document.createElement("a");
  a.href = url;
  a.download = name;
  document.body.appendChild(a);
  a.click();
  a.remove();
  setTimeout(() => URL.revokeObjectURL(url), 5000);
}

async function saveFile(name, data) {
  const bytes = data instanceof Uint8Array ? data : new Uint8Array(data);
  downloadBlob(name, new Blob([bytes.buffer], { type: "application/octet-stream" }));
}

function setBusy(v) {
  busy = v;
  ["runAudio", "runFrame", "runClip", "runSubtitle", "runDownload"].forEach((id) => {
    const el = $(id);
    if (el) el.disabled = v;
  });
  $("pickBtn").disabled = v;
}

window.addEventListener("unhandledrejection", (e) => {
  appendLog("[未捕获错误] " + (e.reason && e.reason.message || e.reason), "err");
});

/* ---------- 后端模式 (Python) ---------- */
async function detectBackend() {
  try {
    const resp = await fetch("/api/ping", { method: "GET" });
    if (resp.ok) {
      const data = await resp.json();
      if (data && data.ok) {
        backendMode = true;
        setStatus("Python 后端 ✓", "ready");
        appendLog("检测到 Python 后端，本页处理由服务器执行（支持在线下载）。", "ok");
        $("dlTab").classList.remove("hidden");
        return;
      }
    }
  } catch (e) {
    /* 无后端, 使用 wasm */
  }
  setStatus("本地引擎", "ready");
}

async function backendForm(api, extra) {
  const fd = new FormData();
  fd.append("file", currentFile);
  for (const [k, v] of Object.entries(extra)) {
    if (v !== undefined && v !== null && v !== "") fd.append(k, String(v));
  }
  const resp = await fetch(api, { method: "POST", body: fd });
  const ctype = resp.headers.get("Content-Type") || "";
  if (!resp.ok) {
    let msg = "处理失败";
    if (ctype.includes("application/json")) {
      try {
        const e = await resp.json();
        msg = e.error || msg;
      } catch (err) {}
    }
    throw new Error(msg);
  }
  const blob = await resp.blob();
  if (ctype.includes("application/zip")) return { blob, isZip: true };
  return { blob, isZip: false };
}

async function runBackendAudio(fmt, start, end) {
  const outName = currentFile.name.replace(extOf(currentFile.name), "") + "_audio_" + fmt + "." + fmt;
  const { blob } = await backendForm("/api/audio", { fmt, start, end });
  downloadBlob(outName, blob);
  addResult(outName, fmt.toUpperCase());
}

async function runBackendFrames(mode, val, ext) {
  const base = currentFile.name.replace(extOf(currentFile.name), "") + "_frames";
  const dotExt = ext.startsWith(".") ? ext : "." + ext;
  const { blob, isZip } = await backendForm("/api/frames", { mode, value: val, ext: dotExt });
  if (isZip) {
    downloadBlob(base + ".zip", blob);
    addResult(base + ".zip", "多帧打包");
  } else {
    downloadBlob(base + dotExt, blob);
    addResult(base + dotExt, "@" + val);
  }
}

async function runBackendClip(start, end, quality) {
  const outName = currentFile.name.replace(extOf(currentFile.name), "") + "_clip.mp4";
  const { blob } = await backendForm("/api/clip", { start, end, quality });
  downloadBlob(outName, blob);
  addResult(outName, `${start} ~ ${end}`);
}

async function runBackendSubtitle(fmt) {
  const outName = currentFile.name.replace(extOf(currentFile.name), "") + "_sub." + fmt;
  const { blob } = await backendForm("/api/subtitle", { fmt });
  downloadBlob(outName, blob);
  addResult(outName, fmt.toUpperCase());
}

/* ---------- ffmpeg.wasm 引擎 ---------- */
async function loadEngine() {
  if (engineLoaded) return;
  setStatus("引擎加载中…", "loading");
  appendLog("正在加载 FFmpeg 引擎（约 30MB，首次稍慢）…");
  try {
    const { FFmpeg } = FFmpegWASM;
    ffmpeg = new FFmpeg();
    ffmpeg.on("log", ({ message }) => {
      if (!message) return;
      const m = message.trim();
      if (m.startsWith("frame=") || m.startsWith("size=")) return;
      appendLog(m);
    });
    ffmpeg.on("progress", ({ progress }) => setProgress(progress * 100));
    await ffmpeg.load({
      coreURL: await FFmpegUtil.toBlobURL(CORE_BASE + "/ffmpeg-core.js", "text/javascript"),
      wasmURL: await FFmpegUtil.toBlobURL(CORE_BASE + "/ffmpeg-core.wasm", "application/wasm"),
    });
    engineLoaded = true;
    setStatus("就绪 ✓", "ready");
    appendLog("FFmpeg 引擎就绪，可以开始处理。", "ok");
  } catch (e) {
    setStatus("加载失败", "error");
    appendLog("引擎加载失败: " + e.message, "err");
    throw e;
  }
}

async function probeDuration(name) {
  let dur = null;
  const handler = ({ message }) => {
    const m = message || "";
    const mm = m.match(/Duration:\s*(\d+):(\d+):(\d+\.?\d*)/);
    if (mm) dur = (+mm[1]) * 3600 + (+mm[2]) * 60 + parseFloat(mm[3]);
  };
  ffmpeg.on("log", handler);
  try {
    await ffmpeg.exec(["-i", name]);
  } catch (e) {}
  ffmpeg.off("log", handler);
  return dur;
}

async function extractFramesAt(inName, times, base, ext, onFrame) {
  for (let i = 0; i < times.length; i++) {
    const outName = base + "_" + String(i).padStart(3, "0") + "." + ext;
    await ffmpeg.exec(["-ss", String(times[i]), "-i", inName, "-frames:v", "1", outName]);
    const data = await ffmpeg.readFile(outName);
    onFrame(outName, times[i], data);
  }
}

/* ---------- 文件选择 ---------- */
let currentFile = null;

$("pickBtn").addEventListener("click", () => $("fileInput").click());
$("fileInput").addEventListener("change", (e) => {
  const f = e.target.files[0];
  if (!f) return;
  currentFile = f;
  const size = f.size > 1024 * 1024
    ? (f.size / 1024 / 1024).toFixed(1) + " MB"
    : (f.size / 1024).toFixed(1) + " KB";
  $("fileInfo").textContent = `✓ ${f.name} · ${size}`;
  if (f.size > MAX_WARN_SIZE) {
    appendLog("⚠ 视频较大，处理可能较慢，请耐心等待。", "err");
  }
});

/* ---------- 页签切换 ---------- */
document.querySelectorAll(".tab").forEach((tab) => {
  tab.addEventListener("click", () => {
    document.querySelectorAll(".tab").forEach((t) => t.classList.remove("active"));
    document.querySelectorAll(".panel").forEach((p) => p.classList.remove("active"));
    tab.classList.add("active");
    $("panel-" + tab.dataset.tab).classList.add("active");
  });
});

/* ---------- 处理逻辑 ---------- */
async function requireFile() {
  if (!currentFile) {
    appendLog("请先选择视频文件。", "err");
    return false;
  }
  return true;
}

/* ---- 音频 ---- */
$("runAudio").addEventListener("click", async () => {
  if (busy) return;
  if (!(await requireFile())) return;
  const fmt = $("audioFmt").value;
  const start = $("audioStart").value.trim();
  const end = $("audioEnd").value.trim();
  resultsEl.innerHTML = "";
  logBox.innerHTML = "";
  appendLog(`开始提取音频 → ${fmt.toUpperCase()}` + (start || end ? ` (${start || "开头"} ~ ${end || "结尾"})` : ""));
  setBusy(true);
  setProgress(0);
  try {
    if (backendMode) {
      await runBackendAudio(fmt, start, end);
    } else {
      await loadEngine();
      const outName = currentFile.name.replace(extOf(currentFile.name), "") + "_audio_" + fmt + "." + fmt;
      const inName = inputName(currentFile);
      await ffmpeg.writeFile(inName, await FFmpegUtil.fetchFile(currentFile));
      const args = [];
      if (start) args.push("-ss", String(parseSeconds(start)));
      if (end) args.push("-to", String(parseSeconds(end)));
      args.push("-i", inName, "-vn");
      const codec = fmt === "mp3" ? ["-c:a", "libmp3lame", "-q:a", "2"]
        : fmt === "wav" ? ["-c:a", "pcm_s16le"]
        : ["-c:a", "libvorbis", "-q:a", "4"];
      args.push(...codec, outName);
      await ffmpeg.exec(args);
      const data = await ffmpeg.readFile(outName);
      await saveFile(outName, data);
      addResult(outName);
      ffmpeg.deleteFile(inName);
    }
    setProgress(100);
    appendLog("音频提取完成 ✓", "ok");
  } catch (e) {
    appendLog("处理失败: " + (e.message || e), "err");
  } finally {
    setBusy(false);
  }
});

/* ---- 抽帧 ---- */
$("runFrame").addEventListener("click", async () => {
  if (busy) return;
  if (!(await requireFile())) return;
  const mode = $("frameMode").value;
  const val = $("frameVal").value.trim();
  const ext = $("frameExt").value;
  resultsEl.innerHTML = "";
  logBox.innerHTML = "";
  setBusy(true);
  setProgress(0);
  try {
    if (backendMode) {
      await runBackendFrames(mode, val, ext);
    } else {
      await loadEngine();
      const suffix = mkSuffix();
      const base = currentFile.name.replace(extOf(currentFile.name), "") + "_frame" + suffix;
      const inName = inputName(currentFile);
      await ffmpeg.writeFile(inName, await FFmpegUtil.fetchFile(currentFile));
      if (mode === "single") {
        const t = parseSeconds(val);
        if (isNaN(t)) throw new Error("时间格式无效: " + val);
        const outName = base + "." + ext;
        await ffmpeg.exec(["-ss", String(t), "-i", inName, "-frames:v", "1", outName]);
        const data = await ffmpeg.readFile(outName);
        await saveFile(outName, data);
        addResult(outName, "@" + val);
      } else if (mode === "interval") {
        const iv = parseFloat(val);
        if (!(iv > 0)) throw new Error("间隔秒数无效: " + val);
        appendLog("正在读取视频时长…");
        const dur = await probeDuration(inName);
        if (!dur) throw new Error("无法读取视频时长");
        const times = [];
        let t = 0;
        while (t < dur - 0.05) {
          times.push(t);
          t += iv;
        }
        appendLog(`视频时长 ${dur.toFixed(1)}s, 按 ${iv}s 间隔共 ${times.length} 帧`);
        await extractFramesAt(inName, times, base, ext, () => {});
        for (let i = 0; i < times.length; i++) {
          const n = base + "_" + String(i).padStart(3, "0") + "." + ext;
          await saveFile(n, await ffmpeg.readFile(n));
        }
        addResult(`共 ${times.length} 帧`, "interval");
      } else if (mode === "times") {
        const times = val.split(",").map((t) => t.trim()).filter(Boolean);
        if (!times.length) throw new Error("时间点不能为空");
        const timesSec = times.map((t) => {
          const s = parseSeconds(t);
          if (isNaN(s)) throw new Error("时间格式无效: " + t);
          return s;
        });
        await extractFramesAt(inName, timesSec, base, ext, () => {});
        for (let i = 0; i < timesSec.length; i++) {
          const n = base + "_" + String(i).padStart(3, "0") + "." + ext;
          await saveFile(n, await ffmpeg.readFile(n));
        }
        addResult(`共 ${timesSec.length} 帧`, "times");
      }
      ffmpeg.deleteFile(inName);
    }
    setProgress(100);
    appendLog("抽帧完成 ✓", "ok");
  } catch (e) {
    appendLog("处理失败: " + (e.message || e), "err");
  } finally {
    setBusy(false);
  }
});

/* ---- 截取片段 ---- */
$("runClip").addEventListener("click", async () => {
  if (busy) return;
  if (!(await requireFile())) return;
  const start = $("clipStart").value.trim();
  const end = $("clipEnd").value.trim();
  const quality = $("clipQuality").value;
  if (!start || !end) {
    appendLog("请填写起止时间。", "err");
    return;
  }
  const s = parseSeconds(start);
  const e = parseSeconds(end);
  if (isNaN(s) || isNaN(e) || e <= s) {
    appendLog("时间无效或结束时间需大于开始时间。", "err");
    return;
  }
  resultsEl.innerHTML = "";
  logBox.innerHTML = "";
  appendLog(`开始截取片段 ${start} ~ ${end}`);
  setBusy(true);
  setProgress(0);
  try {
    if (backendMode) {
      await runBackendClip(start, end, quality);
    } else {
      await loadEngine();
      const suffix = mkSuffix();
      const outName = currentFile.name.replace(extOf(currentFile.name), "") + "_clip" + suffix + ".mp4";
      const inName = inputName(currentFile);
      await ffmpeg.writeFile(inName, await FFmpegUtil.fetchFile(currentFile));
      const vf = quality === "src" ? [] : ["-vf", "scale=-2:" + quality];
      const args = ["-ss", String(s), "-to", String(e), "-i", inName,
        "-c:v", "libx264", "-preset", "fast", "-crf", "23",
        "-c:a", "aac", "-b:a", "128k", ...vf, outName];
      await ffmpeg.exec(args);
      const data = await ffmpeg.readFile(outName);
      await saveFile(outName, data);
      addResult(outName, `${start} ~ ${end}`);
      ffmpeg.deleteFile(inName);
    }
    setProgress(100);
    appendLog("片段截取完成 ✓", "ok");
  } catch (e) {
    appendLog("处理失败: " + (e.message || e), "err");
  } finally {
    setBusy(false);
  }
});

/* ---- 提取字幕 ---- */
$("runSubtitle").addEventListener("click", async () => {
  if (busy) return;
  if (!(await requireFile())) return;
  const fmt = $("subFmt").value;
  resultsEl.innerHTML = "";
  logBox.innerHTML = "";
  appendLog("正在提取字幕流…");
  setBusy(true);
  setProgress(0);
  try {
    if (backendMode) {
      await runBackendSubtitle(fmt);
    } else {
      await loadEngine();
      const suffix = mkSuffix();
      const outName = currentFile.name.replace(extOf(currentFile.name), "") + "_sub" + suffix + "." + fmt;
      const inName = inputName(currentFile);
      await ffmpeg.writeFile(inName, await FFmpegUtil.fetchFile(currentFile));
      const args = ["-i", inName, "-map", "0:s:0", "-c:s", fmt, outName];
      await ffmpeg.exec(args);
      const data = await ffmpeg.readFile(outName);
      await saveFile(outName, data);
      addResult(outName, fmt.toUpperCase());
      ffmpeg.deleteFile(inName);
    }
    setProgress(100);
    appendLog("字幕提取完成 ✓", "ok");
  } catch (e) {
    appendLog("提取失败: 视频可能没有字幕流。 " + (e.message || e), "err");
  } finally {
    setBusy(false);
  }
});

/* ---- 在线下载 (仅后端模式) ---- */
$("runDownload").addEventListener("click", async () => {
  if (busy) return;
  if (!backendMode) {
    appendLog("在线下载需要 Python 后端，当前为本地模式。", "err");
    return;
  }
  const url = $("dlUrl").value.trim();
  if (!url) {
    appendLog("请填写视频链接。", "err");
    return;
  }
  const audioOnly = $("dlAudio").checked ? "1" : "0";
  const subtitles = $("dlSub").checked ? "1" : "0";
  const quality = $("dlQuality").value;
  resultsEl.innerHTML = "";
  logBox.innerHTML = "";
  appendLog(`正在下载: ${url}（请耐心等待，大视频可能较久）`);
  setBusy(true);
  setProgress(30);
  try {
    const fd = new FormData();
    fd.append("url", url);
    fd.append("audio_only", audioOnly);
    fd.append("subtitles", subtitles);
    if (quality && quality !== "best") fd.append("quality", quality);
    const resp = await fetch("/api/download", { method: "POST", body: fd });
    const ctype = resp.headers.get("Content-Type") || "";
    if (!resp.ok) {
      let msg = "下载失败";
      if (ctype.includes("application/json")) {
        try {
          const err = await resp.json();
          msg = err.error || msg;
        } catch (e2) {}
      }
      throw new Error(msg);
    }
    const blob = await resp.blob();
    const name = ctype.includes("application/zip")
      ? url.split("/").pop().slice(0, 40) + ".zip"
      : url.split("/").pop().slice(0, 60) || "video";
    downloadBlob(name, blob);
    setProgress(100);
    appendLog("下载完成 ✓", "ok");
    addResult(name, "在线下载");
  } catch (e) {
    appendLog("下载失败: " + (e.message || e), "err");
  } finally {
    setBusy(false);
  }
});

/* 页面加载: 先探测后端, 再预热 wasm 引擎 */
window.addEventListener("load", async () => {
  await detectBackend();
  if (!backendMode) {
    loadEngine().catch(() => {});
  }
});
