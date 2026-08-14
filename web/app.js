/* 全局状态 */
const CORE_BASE = "https://unpkg.com/@ffmpeg/core@0.12.6/dist/umd";
const MAX_WARN_SIZE = 200 * 1024 * 1024; // 200MB 提醒

let ffmpeg = null;
let engineLoaded = false;
let busy = false;

const $ = (id) => document.getElementById(id);
const logBox = $("logBox");
const statusEl = $("engineStatus");
const progressBar = $("progressBar");
const resultsEl = $("results");

/* ---------- 初始化引擎 ---------- */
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
    appendLog("⚠ 视频较大，手机处理可能较慢，请耐心等待。", "err");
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

/* ---------- 通用工具 ---------- */
function extOf(name) {
  const i = name.lastIndexOf(".");
  return i < 0 ? "" : name.slice(i);
}

function inputName(file) {
  // ffmpeg 需要知道容器类型，保留扩展名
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

async function saveFile(name, data) {
  const bytes = data instanceof Uint8Array ? data : new Uint8Array(data);
  const blob = new Blob([bytes.buffer], { type: "application/octet-stream" });
  const url = URL.createObjectURL(blob);
  const a = document.createElement("a");
  a.href = url;
  a.download = name;
  document.body.appendChild(a);
  a.click();
  a.remove();
  setTimeout(() => URL.revokeObjectURL(url), 5000);
}

function addResult(name, extra) {
  const item = document.createElement("div");
  item.className = "result-item";
  const span = document.createElement("span");
  span.className = "fname";
  span.textContent = (extra ? extra + " · " : "") + name;
  const a = document.createElement("a");
  a.href = "#";
  a.textContent = "下载";
  a.addEventListener("click", async (e) => {
    e.preventDefault();
    try {
      const data = await ffmpeg.readFile(name);
      await saveFile(name, data);
    } catch (err) {
      appendLog("下载失败: " + err.message, "err");
    }
  });
  item.appendChild(span);
  item.appendChild(a);
  resultsEl.appendChild(item);
}

/* ---------- 处理逻辑 ---------- */
async function requireFile() {
  if (!currentFile) {
    appendLog("请先选择视频文件。", "err");
    return false;
  }
  return true;
}

function setBusy(v) {
  busy = v;
  $("runAudio").disabled = v;
  $("runFrame").disabled = v;
  $("runClip").disabled = v;
  $("runSubtitle").disabled = v;
  $("pickBtn").disabled = v;
}

window.addEventListener("unhandledrejection", (e) => {
  appendLog("[未捕获错误] " + (e.reason && e.reason.message || e.reason), "err");
});

function mkSuffix() {
  return "_" + new Date().getTime();
}

/* 探测视频时长(秒): 无输出运行让 ffmpeg 打印 Duration, 从日志解析 */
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
  } catch (e) {
    /* 无输出文件, 期望报错, 只需 Duration 行 */
  }
  ffmpeg.off("log", handler);
  return dur;
}

/* 按时间戳逐帧抽取 (用 -ss 输入寻址, 兼容性最好) */
async function extractFramesAt(inName, times, base, ext, onFrame) {
  const names = [];
  for (let i = 0; i < times.length; i++) {
    const outName = base + "_" + String(i).padStart(3, "0") + "." + ext;
    await ffmpeg.exec(["-ss", String(times[i]), "-i", inName, "-frames:v", "1", outName]);
    const data = await ffmpeg.readFile(outName);
    names.push(outName);
    onFrame(outName, times[i], data);
  }
  return names;
}

/* ---- 音频 ---- */
$("runAudio").addEventListener("click", async () => {
  if (busy) return;
  if (!(await requireFile())) return;
  await loadEngine();
  const fmt = $("audioFmt").value;
  const start = $("audioStart").value.trim();
  const end = $("audioEnd").value.trim();
  const outName = currentFile.name.replace(extOf(currentFile.name), "") + "_audio_" + fmt + "." + fmt;
  resultsEl.innerHTML = "";
  logBox.innerHTML = "";
  appendLog(`开始提取音频 → ${fmt.toUpperCase()}` + (start || end ? ` (${start || "开头"} ~ ${end || "结尾"})` : ""));
  setBusy(true);
  setProgress(0);
  try {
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
    setProgress(100);
    appendLog("音频提取完成 ✓", "ok");
    addResult(outName);
    await saveFile(outName, data);
    ffmpeg.deleteFile(inName);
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
  await loadEngine();
  const mode = $("frameMode").value;
  const val = $("frameVal").value.trim();
  const ext = $("frameExt").value;
  resultsEl.innerHTML = "";
  logBox.innerHTML = "";
  setBusy(true);
  setProgress(0);
  const suffix = mkSuffix();
  const base = currentFile.name.replace(extOf(currentFile.name), "") + "_frame" + suffix;
  try {
    const inName = inputName(currentFile);
    await ffmpeg.writeFile(inName, await FFmpegUtil.fetchFile(currentFile));

    if (mode === "single") {
      const t = parseSeconds(val);
      if (isNaN(t)) throw new Error("时间格式无效: " + val);
      const outName = base + "." + ext;
      await ffmpeg.exec(["-ss", String(t), "-i", inName, "-frames:v", "1", outName]);
      const data = await ffmpeg.readFile(outName);
      appendLog("抽帧完成 ✓ " + outName, "ok");
      addResult(outName, "@" + val);
      await saveFile(outName, data);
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
      await extractFramesAt(inName, times, base, ext, (n, ts, data) => {
        appendLog(`帧 ${n} @ ${ts.toFixed(1)}s ✓`, "ok");
        addResult(n, "@" + ts.toFixed(1) + "s");
      });
      appendLog(`抽帧完成 ✓ 共 ${times.length} 帧`, "ok");
      for (const n of times.map((_, i) => base + "_" + String(i).padStart(3, "0") + "." + ext)) {
        const data = await ffmpeg.readFile(n);
        await saveFile(n, data);
      }
    } else if (mode === "times") {
      const times = val.split(",").map((t) => t.trim()).filter(Boolean);
      if (!times.length) throw new Error("时间点不能为空");
      const timesSec = times.map((t) => {
        const s = parseSeconds(t);
        if (isNaN(s)) throw new Error("时间格式无效: " + t);
        return s;
      });
      await extractFramesAt(inName, timesSec, base, ext, (n, ts, data) => {
        appendLog(`帧 ${n} @ ${times[timesSec.indexOf(ts)]} ✓`, "ok");
        addResult(n);
      });
      for (const n of timesSec.map((_, i) => base + "_" + String(i).padStart(3, "0") + "." + ext)) {
        const data = await ffmpeg.readFile(n);
        await saveFile(n, data);
      }
    }
    setProgress(100);
    ffmpeg.deleteFile(inName);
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
  await loadEngine();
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
  const suffix = mkSuffix();
  const outName = currentFile.name.replace(extOf(currentFile.name), "") + "_clip" + suffix + ".mp4";
  resultsEl.innerHTML = "";
  logBox.innerHTML = "";
  appendLog(`开始截取片段 ${start} ~ ${end}`);
  setBusy(true);
  setProgress(0);
  try {
    const inName = inputName(currentFile);
    await ffmpeg.writeFile(inName, await FFmpegUtil.fetchFile(currentFile));
    const vf = quality === "src" ? [] : ["-vf", "scale=-2:" + quality];
    const args = ["-ss", String(s), "-to", String(e), "-i", inName,
      "-c:v", "libx264", "-preset", "fast", "-crf", "23",
      "-c:a", "aac", "-b:a", "128k", ...vf, outName];
    await ffmpeg.exec(args);
    const data = await ffmpeg.readFile(outName);
    setProgress(100);
    appendLog("片段截取完成 ✓", "ok");
    addResult(outName, `${start} ~ ${end}`);
    await saveFile(outName, data);
    ffmpeg.deleteFile(inName);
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
  await loadEngine();
  const fmt = $("subFmt").value;
  const suffix = mkSuffix();
  const outName = currentFile.name.replace(extOf(currentFile.name), "") + "_sub" + suffix + "." + fmt;
  resultsEl.innerHTML = "";
  logBox.innerHTML = "";
  appendLog("正在提取字幕流…");
  setBusy(true);
  setProgress(0);
  try {
    const inName = inputName(currentFile);
    await ffmpeg.writeFile(inName, await FFmpegUtil.fetchFile(currentFile));
    const args = ["-i", inName, "-map", "0:s:0", "-c:s", fmt, outName];
    await ffmpeg.exec(args);
    const data = await ffmpeg.readFile(outName);
    setProgress(100);
    appendLog("字幕提取完成 ✓", "ok");
    addResult(outName, fmt.toUpperCase());
    await saveFile(outName, data);
    ffmpeg.deleteFile(inName);
  } catch (e) {
    appendLog("提取失败: 视频可能没有字幕流。 " + (e.message || e), "err");
  } finally {
    setBusy(false);
  }
});

/* 页面加载即预热引擎 */
window.addEventListener("load", () => {
  loadEngine().catch(() => {});
});
