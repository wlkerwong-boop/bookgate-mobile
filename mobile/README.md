# Bookgate · Android 与 PWA

Android 在 WebView 中加载 `mobile/ios-pwa/`，通过系统文件选择器和 Python 导入书籍。GitHub Pages 发布 `docs/`，浏览器使用 JavaScript 在本机解析。修改共享页面、脚本或样式时同步两处，并更新 Service Worker 的缓存版本。

## 安装与使用

- Android 7.0（API 24）及以上，支持 arm64-v8a 和 x86_64。下载[调试签名 APK](https://github.com/wlkerwong-boop/bookgate-mobile/releases/download/v0.1.2/bookgate-0.1.2.apk)，按系统提示允许安装未知来源应用。校验值见[仓库首页](../README.md)。
- iPhone / iPad 用 Safari 打开 [PWA](https://wlkerwong-boop.github.io/bookgate-mobile/)，点「分享 → 添加到主屏幕」。首次联网打开并完成缓存后可离线阅读。
- 导入无 DRM 的 EPUB、文字版 PDF 或 UTF-8 TXT。Android 文件上限 64 MiB，EPUB 解压内容上限 256 MiB。PWA 文件上限 32 MiB。
- 「笔记」和「导图」共用一次生成结果，填写中文项目后开始。可暂停并复用完成的分段。点导图引文查看原段，在笔记页导出文本。
- 短段翻译支持英译中和中译英，手动粘贴原文，可按每行 `原词=译词` 填写术语表。单次最多 5,500 字符、40 段、1,800 个计数单位（汉字和匹配的英文单词）。

生成和翻译需联网，使用自己的 DeepSeek 密钥，按服务商用量计费。生成会分段发送正文，并发送章名、要点和项目，翻译会发送原文和术语表。PWA 仅在当前页面保留密钥，Android 可选择用 Keystore 加密保存。最近导入的书和生成记录使用 IndexedDB，清除网站或应用数据前请导出重要笔记。

## 本地运行 PWA

从仓库根目录运行，浏览器访问本机回环地址。Service Worker 和 Web Crypto 需要安全上下文，手机访问局域网普通 HTTP 地址可能无法使用。

```sh
python3 -m http.server 8765 --bind 127.0.0.1 --directory mobile/ios-pwa
```

## 离线测试

在仓库根目录使用 Node.js 24，直接运行以下命令。测试使用合成输入和模拟响应。

```sh
node mobile/tests/study-v012.cjs
node --test mobile/tests/offline.test.cjs
```

使用 Python 3.13 从仓库根目录运行 `python3 -B -m unittest discover -s mobile/tests`。

## Android 本地构建

使用 JDK 17、Gradle 8.10.2、Android SDK Platform 35、Build Tools 35 和 Python 3.13。设置 ANDROID_HOME 并将工具加入 PATH。首次构建需要联网下载依赖。

根目录 `bookgate/` 的 14 个 Python 文件取自[本仓 v0.1.2 APK](https://github.com/wlkerwong-boop/bookgate-mobile/releases/download/v0.1.2/bookgate-0.1.2.apk) 内 `assets/chaquopy/app.imy` 的同名目录，内部版本 0.5.0。Git 提交锁定源码。更新时先按[首页](../README.md)核对对应发布物的 SHA-256，再同步源码、版本记录和 [Gradle 模块清单](app/build.gradle)，运行下列检查。缺少任一必需文件时构建失败。

从仓库根目录构建并逐文件对比 APK 中的共享包和移动端适配器。

```sh
gradle -p mobile clean :app:assembleDebug
python3 -I mobile/tests/check_apk.py mobile/app/build/outputs/apk/debug/app-debug.apk
```

启动兼容的模拟器（CI 使用 API 30 x86_64）或连接测试设备后运行 `gradle -p mobile :app:connectedDebugAndroidTest`。仪器测试用 AndroidPlatform 初始化 Python，导入共享包、延迟加载模块和 mobile_core，调用 reader_import 并检查 TXT 正文。
