# Bookgate · Android

三个独立入口都可通过 Android 系统文件选择器导入本机 EPUB。首版支持可抽取文字的无 DRM EPUB，有 64 MB 文件与 256 MB 解压内容上限。

- **找书**显示渠道类型、登录和格式提示，并在设备中接收已有文件。
- **读书笔记**先导入 EPUB，再填写自己的项目（一行一条）并切分任务。每章任务保留提取、连接、转化三段，可在应用中阅读、复制。笔记骨架和导图大纲任务也可打开。导图编辑框初始取自章节顺序，可贴入完成的大纲后重新绘图。双指缩放、按按钮缩放和拖动查看。
- **双向翻译**选择方向，粘贴短段原文，或从 EPUB 导入并带入首个正文段落。可填术语表。保存自己的 DeepSeek key 后，设备直接向 DeepSeek 发起翻译请求。输出必须经过桌面版的对应方向闸门。

## 本地构建

需要 JDK 17、Gradle 8.10.2、Android SDK Platform 35、Build Tools 35、调试安装时需 adb。应用最低 API 24，构建包含 arm64-v8a 和 x86_64。Gradle 从同一工作树的 bookgate/ 同步所需 Python 源码到构建目录，不需要安装桌面工具。

```sh
gradle -p mobile :app:assembleDebug
adb install -r mobile/app/build/outputs/apk/debug/app-debug.apk
python3 -m unittest discover -s mobile/tests
```

普通 APK 见 [evidence/bookgate-0.1.0-debug.apk](evidence/bookgate-0.1.0-debug.apk)。

## 零费用复核双向翻译

模拟器验证版用 Gradle 参数 `-PbookgateLocalEngine=true` 编译，在翻译页增加「本机模型 · 验证用」。验证时在宿主机启动只监听 `127.0.0.1:11452` 的 Ollama，安装 `qwen2.5:1.5b`，用 `adb reverse tcp:11452 tcp:11452` 接到模拟器。验证版和普通版使用同一规则、逐段闸门与结果界面。测试模型仅额外提示目标语言。截图与实际输出在 [evidence](evidence/)。

两本测试 EPUB 是本项目自写内容，可重新生成。

```sh
python3 mobile/tests/fixture.py mobile/evidence/Library-notes.epub
python3 mobile/tests/fixture.py mobile/evidence/Library-notes-ZH.epub zh
```

## iOS / 通用 PWA

公开入口：https://wlkerwong-boop.github.io/bookgate-mobile/ 。首次用 Safari 联网打开，等显示「离线可用」，再从分享菜单选「添加到主屏幕」。EPUB、文字 PDF、TXT 的抽章、笔记和 SVG 导图在本机完成；Service Worker 缓存应用壳，不缓存用户选入的书。

短段翻译支持英译中和中译英，默认由浏览器直连 DeepSeek。API key 只保留在当前页面内存，不写入 localStorage。也可填写 OpenAI 兼容的本机 Ollama 接口，例如 `http://127.0.0.1:11434/v1` 和 `qwen2.5:1.5b`；模型翻译需要联网或本机服务，未通过机械闸门的输出不会显示为成功。

本地运行：

```sh
python3 -m http.server 8765 --directory mobile/ios-pwa
```

## 实现边界

设备端沿用桌面版 EPUB 抽章、笔记任务模板、双向翻译规则与机械闸门、横向 SVG。单次翻译最多 5,500 字符、40 段、1,800 词。文风改写后的机械和语义守门属于桌面版重写阶段，本轮到初译过闸为止。整本翻译、出书、后台断点续跑和 PNG 导出在首版范围之外。Android Keystore 加密的凭据和所有导入资料走应用私有存储，禁用应用备份。
