# vendor/

前端自托管的第三方库文件（本地化以避免浏览器跨域限制）：

- `ffmpeg.js` + `814.ffmpeg.js` — 来自 [@ffmpeg/ffmpeg](https://github.com/ffmpegwasm/ffmpeg.wasm) v0.12.10，MIT License
- `util.js` — 来自 [@ffmpeg/util](https://github.com/ffmpegwasm/ffmpeg.wasm) v0.12.1，MIT License

ffmpeg 核心（`ffmpeg-core.js`/`.wasm`）运行时从 unpkg CDN 按需加载，
版权归 [ffmpeg.wasm](https://ffmpeg.wasm.org) 项目所有。

升级方式: 替换为 unpkg 上对应版本的文件并保持文件名一致。
