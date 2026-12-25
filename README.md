# Bookgate — a pocket reading companion

**Bookgate** turns a book you already own into a study companion: pick a book on your phone, and Bookgate extracts its chapters, builds structured reading notes, translates short passages both ways, and expands the whole book into a thematic mind map — with source passages for chapter summaries.

- **Live PWA (iPhone / iPad / modern browsers):** https://wlkerwong-boop.github.io/bookgate-mobile/ — open in Safari, "Add to Home Screen", offline reading after the app finishes caching
- **Android:** [bookgate-0.1.2.apk](https://github.com/wlkerwong-boop/bookgate-mobile/releases/download/v0.1.2/bookgate-0.1.2.apk) (sideload; SHA-256 `3ac13b4020fb339eeb49c63a5b2979decbd2975fc16e67e334ea56f1056c246d`)
- **Desktop:** the full-featured Python edition lives in the companion repo `book-gate`

## Why Bookgate

Most reading apps stop at highlighting. Bookgate is built around three study moves that actually stick:

1. **Chapter extraction** — import EPUB, text-based PDF, or plain text; chapters are parsed locally on the device.
2. **Structured notes + thematic map** — one tap generates per-chapter notes and a whole-book mind map (4–7 themes) derived from the same pass, so notes and map always agree. Tap a quote on the map to read its source paragraph. Check summaries and project suggestions yourself.
3. **Short-passage translation** — bidirectional translation for the paragraph in front of you, not the whole book.

Long books are handled with resumable, parallel processing (up to 3 lanes): pause anytime, completed segments are reused, and a built-in usage ledger shows input/output tokens and estimated cost per request in the current session.

## Earlier Android screenshots

| Import a book | Structured notes | Whole-book mind map |
|---|---|---|
| ![EPUB import](mobile/evidence/02-epub-import.png) | ![Three-stage notes](mobile/evidence/04-notes-three-stages.png) | ![Mind map](mobile/evidence/05-mindmap.png) |

## Privacy & costs

- Books are parsed **locally**; nothing is uploaded for reading.
- Note/map generation and translation call a model API with **your own DeepSeek key** (bring-your-own-key). Translation sends the passage and glossary. Study requests can send the entire extracted text in segments, chapter titles, summaries and your project; the app warns you not to enter private content. Model charges are billed by the provider to your key.
- No accounts, no tracking, no server of ours in the loop.

## Status

- v0.1.2 (Dec 2026): shared reader core, resumable notes, exact-passage citations, usage ledger.
- The Android build is debug-signed for community testing; broader real-device testing is in progress.
- **A clean checkout cannot build a fully working Android app.** The root `bookgate/` Python package is missing. Gradle skips missing modules, so an APK may still be produced but book import will fail. The PWA runs independently.
- [CI](.github/workflows/ci.yml) runs the [Node and Python tests](mobile/README.md). Python tests temporarily load shared modules from the SHA-256-verified v0.1.2 APK. See the [distribution options](#android-共享包分发方案) below.

## How to use

1. Import a local file directly or use a listed source to download a book you have the right to use (EPUB / text PDF / TXT).
2. Open the model settings and enter your DeepSeek key. In Notes, enter a project in Chinese (up to 100 characters, no Latin letters) and generate notes + map in one pass.
3. Expand the map by theme; tap a quote to view the original paragraph. Use the Translate tab for short passages.
4. Export your notes before upgrading — older data is not migrated automatically.

## License

MIT — see [LICENSE](LICENSE).

---

# Bookgate 随身读书（手机版）

口袋里的读书工具：**从本机选一本书，抽章节、整理笔记、短段翻译、展开全书导图**。本机解析。翻译和归纳需自备 DeepSeek key，会向模型服务发送翻译原文与术语表，或分段发送全书正文、章名、归纳要点及填写的项目，可能产生费用。

## 三种用法

| 你要什么 | 装哪个 |
|---|---|
| 安卓手机（试用） | 下载 [bookgate-0.1.2.apk](https://github.com/wlkerwong-boop/bookgate-mobile/releases/download/v0.1.2/bookgate-0.1.2.apk)，允许「安装未知来源应用」后侧载 |
| iPhone / iPad（阅读免费） | 用 Safari 打开 [PWA 网页版](https://wlkerwong-boop.github.io/bookgate-mobile/)，点「分享 → 添加到主屏幕」，之后像 App 一样用，断网可开 |
| 电脑 | 用桌面版（另一个仓 `book-gate`，Python 版，功能最全） |

APK SHA-256：`3ac13b4020fb339eeb49c63a5b2979decbd2975fc16e67e334ea56f1056c246d`。

## PWA 怎么装（iPhone）

1. Safari 打开 https://wlkerwong-boop.github.io/bookgate-mobile/
2. 点底部「分享」→「添加到主屏幕」
3. 首次联网打开，缓存完成后可断网阅读。旧版用户先导出笔记，再关闭所有旧页面并重新打开，确认页脚显示 0.1.2。

## 使用方法

- 直接导入本机文件，或从首页书站下载有权使用的电子书后再导入。支持 EPUB、文字 PDF 和纯文本。
- 展开「模型密钥与费用说明」填写自己的深度求索密钥，在笔记页填写中文项目（最多 100 字符，不含英文字母），点一次生成笔记和导图。项目与正文会发给模型，请勿输入私密内容。
- 最多三路并行。暂停后等待已发请求完成，继续时复用已完成分段。点费用栏查看每次输入、输出与高峰价估算，实际费用以服务商账单为准。
- 切到导图展开主题，点引文查原段。引文从正文选取，模型概括和项目建议需自行核对。翻译页支持双向短译。

## Android 构建现状与测试

**干净检出目前无法构建功能完整的 Android 应用。** 仓库根目录缺少 Python 共享包 `bookgate/`。[Gradle 同步任务](mobile/app/build.gradle)会跳过缺失的模块，即使生成了 APK，[移动端适配器](mobile/app/src/main/python/mobile_core.py)也会因无法加载共享模块而导致书籍导入失败。PWA 可独立运行。

[GitHub Actions](.github/workflows/ci.yml) 在 PR 和推送到 `main` 时运行 Node.js 24 与 Python 3.13 测试。Python 任务下载官方 v0.1.2 APK，核对 SHA-256 后，仅在测试进程中通过 `PYTHONPATH` 加载其中的 Python 归档，测试对象是当前检出的适配器。此步骤依赖发布附件可用，无法补齐 Android 构建所需的源码。复现命令见[移动端说明](mobile/README.md)。

## Android 共享包分发方案

以下两种方案均待选。成本按维护工作量比较，具体工时和托管费用未核实。

| 方案 | 优点 | 缺点与维护成本 | 适用条件 |
|---|---|---|---|
| 将匹配版本的源码随仓库提交到 `bookgate/` | 普通克隆即有源码，可离线使用，变更能与适配器一起审查 | 仓库保留重复源码，每次升级需同步上游、记录来源版本并回归测试，副本可能逐渐分叉 | 允许再分发源码、更新较少，且希望一次检出就备齐共享包 |
| 独立发布带版本的源码归档，构建前按固定版本和 SHA-256 校验后解压到 `bookgate/` | 多个客户端可复用同一发布物，移动端可独立选择升级时机 | 需维护打包、发布、校验和旧版本留存，首次获取依赖网络，离线构建需预先缓存 | 多端频繁共享更新，且有稳定的发布渠道和版本维护者 |

## 验收说明

安卓为调试签名包，安卓真机与苹果手机仍待验。旧版数据不会自动迁入，请升级前导出备份，再重新选择原书。新版保留最近阅读和本机生成记录，清除应用或网站数据可能丢失，重要笔记请另存。
