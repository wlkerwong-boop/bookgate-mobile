# Bookgate — a pocket reading companion

**Bookgate** turns a book you already own into a study companion: pick a book on your phone, and Bookgate extracts its chapters, builds structured reading notes, translates short passages both ways, and expands the whole book into a thematic mind map — with every claim traceable back to the original text.

- **Live PWA (iPhone / iPad / any browser):** https://wlkerwong-boop.github.io/bookgate-mobile/ — open in Safari, "Add to Home Screen", works offline after first load
- **Android:** [bookgate-0.1.2.apk](https://github.com/wlkerwong-boop/bookgate-mobile/releases/download/v0.1.2/bookgate-0.1.2.apk) (sideload; SHA-256 `3ac13b4020fb339eeb49c63a5b2979decbd2975fc16e67e334ea56f1056c246d`)
- **Desktop:** the full-featured Python edition lives in the companion repo `book-gate`

## Why Bookgate

Most reading apps stop at highlighting. Bookgate is built around three study moves that actually stick:

1. **Chapter extraction** — import EPUB, text-based PDF, or plain text; chapters are parsed locally on the device.
2. **Structured notes + thematic map** — one tap generates per-chapter notes and a whole-book mind map (4–7 themes) derived from the same pass, so notes and map always agree. Every generated claim links back to an exact passage you can tap to verify.
3. **Short-passage translation** — bidirectional translation for the paragraph in front of you, not the whole book.

Long books are handled with resumable, parallel processing (up to 3 lanes): pause anytime, completed segments are reused, and a built-in usage ledger shows input/output tokens and estimated cost per run.

## Screenshots

| Import a book | Structured notes | Whole-book mind map |
|---|---|---|
| ![EPUB import](mobile/evidence/02-epub-import.png) | ![Three-stage notes](mobile/evidence/04-notes-three-stages.png) | ![Mind map](mobile/evidence/05-mindmap.png) |

## Privacy & costs

- Books are parsed **locally**; nothing is uploaded for reading.
- Note/map generation and translation call a model API with **your own DeepSeek key** (bring-your-own-key). Only the selected text, chapter material, and your project notes are sent; the app warns you not to enter private content. Model charges are billed by the provider to your key.
- No accounts, no tracking, no server of ours in the loop.

## Status

- v0.1.2 (Dec 2026): shared reader core, resumable notes, exact-passage citations, usage ledger. Validated end-to-end on a 12-chapter, ~40k-character book.
- The Android build is debug-signed for community testing; broader real-device testing is in progress.
- Actively maintained: releases are cut from this repo, and the project is shared with a Chinese reading community for feedback.

## How to use

1. On the home screen, open a book source, download a book you have the right to use, then import it back into Bookgate (EPUB / text PDF / TXT).
2. In Notes, enter a project name (Chinese supported) and your DeepSeek key; generate notes + map in one pass.
3. Expand the map by theme; tap any citation to jump to the original passage. Use the Translate tab for short passages.
4. Export your notes before upgrading — older data is not migrated automatically.

## License

MIT — see [LICENSE](LICENSE).

---

# Bookgate 随身读书（手机版）

口袋里的读书工具：**从本机选一本书，抽章节、整理笔记、短段翻译、展开全书导图**。本机解析。翻译和归纳需自备 DeepSeek key，会向模型服务发送所选文字、各章材料及填写的项目，可能产生费用。

## 三种用法

| 你要什么 | 装哪个 |
|---|---|
| 安卓手机（试用） | 下载 [bookgate-0.1.2.apk](https://github.com/wlkerwong-boop/bookgate-mobile/releases/download/v0.1.2/bookgate-0.1.2.apk)，允许「安装未知来源应用」后侧载 |
| iPhone / iPad（零成本） | 用 Safari 打开 [PWA 网页版](https://wlkerwong-boop.github.io/bookgate-mobile/)，点「分享 → 添加到主屏幕」，之后像 App 一样用，断网可开 |
| 电脑 | 用桌面版（另一个仓 `book-gate`，Python 版，功能最全） |

APK SHA-256：`3ac13b4020fb339eeb49c63a5b2979decbd2975fc16e67e334ea56f1056c246d`。

## PWA 怎么装（iPhone）

1. Safari 打开 https://wlkerwong-boop.github.io/bookgate-mobile/
2. 点底部「分享」→「添加到主屏幕」
3. 首次联网打开，缓存完成后可断网阅读。旧版用户先导出笔记，再关闭所有旧页面并重新打开，确认页脚显示 0.1.2。

## 使用方法

- 首页点书站，在浏览器下载有权使用的电子书，再返回导入。支持 EPUB、文字 PDF 和纯文本。
- 在笔记页填写中文项目和自己的深度求索密钥，点一次生成笔记和导图。项目与正文会发给模型，请勿输入私密内容。
- 最多三路并行。暂停后等待已发请求完成，继续时复用已完成分段。点费用栏查看每次输入、输出与高峰价估算，实际费用以服务商账单为准。
- 切到导图展开主题，点引文查原段。引文从正文选取，模型概括和项目建议需自行核对。翻译页支持双向短译。

## 验收说明

安卓为调试签名包，安卓真机与苹果手机仍待验。旧版数据不会自动迁入，请升级前导出备份，再重新选择原书。新版保留最近阅读和本机生成记录，清除应用或网站数据可能丢失，重要笔记请另存。
