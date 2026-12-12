# Bookgate 随身读书（手机版）

口袋里的读书工具：**从本机选一本书，抽章节、整理笔记、短段翻译、展开全书导图**。文件只在你手机上读，不上传服务器。

## 三种用法

| 你要什么 | 装哪个 |
|---|---|
| 安卓手机（最省事） | 下载 [bookgate-0.1.0-debug.apk](https://github.com/wlkerwong-boop/bookgate-mobile/releases/download/v0.1.0/bookgate-0.1.0-debug.apk)，允许「安装未知来源应用」后侧载 |
| iPhone / iPad（零成本） | 用 Safari 打开 [PWA 网页版](https://wlkerwong-boop.github.io/bookgate-mobile/)，点「分享 → 添加到主屏幕」，之后像 App 一样用，断网可开 |
| 电脑 | 用桌面版（另一个仓 `book-gate`，Python 版，功能最全） |

APK SHA-256：`01f166b2ea1c54357584c01319b63b2cde9eb7df671467db04207c9048b39e77`。

## PWA 怎么装（iPhone）

1. Safari 打开 https://wlkerwong-boop.github.io/bookgate-mobile/
2. 点底部「分享」→「添加到主屏幕」
3. 第一次联网打开后，右上角变「离线可用」；以后断网也能开、也能选本机文件

## 能做什么

- **章节**：EPUB 按 spine 抽章、文字版 PDF 按页抽段、TXT 按标题切节
- **笔记**：按「提取 → 连接 → 转化」三段生成骨架；**必须填一个项目名**（和桌面版同一条规矩），判断留给你自己
- **短段翻译**：英译中／中译英，最多 5,500 字符、40 段、1,800 词；模型输出通过对应方向的机械闸门后才显示为成功
- **导图**：按章节画一张横向 SVG，跟手缩放、可横向滑

不支持：扫描版 PDF（没有文字层）、DRM 电子书、超过 32 MiB 的文件。

## 自己编译安卓版

见 `mobile/README.md`。APK 不随仓库分发（`.gitignore` 已排除），构建后会出现在 `mobile/app/build/outputs/apk/`。

## 隐私

选的文件只在浏览器／手机的本地内存里解析，不发往 Bookgate 服务器。翻译需要联网，由浏览器直连你填写的 OpenAI 兼容模型接口；PWA 的 API key 只保留在当前页面内存，不写入存储，本仓不含任何 key。也可使用本机 Ollama，不需要 key。

## 许可

MIT
