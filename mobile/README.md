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

Python 测试需要额外的共享包 `bookgate/`。当前仓库缺少该目录，直接运行会报 `ModuleNotFoundError`。如果已在仓库根目录准备好匹配版本的共享包，运行 `python3 -B -m unittest discover -s mobile/tests`。

也可使用已下载的官方 v0.1.2 APK 临时提供测试依赖。以下 Linux 命令假设 APK 在当前目录，先核对 SHA-256，再将其中的 Python 归档加入本次测试的搜索路径。测试加载仓库中的移动端适配器。

```sh
(
  set -eu
  echo '3ac13b4020fb339eeb49c63a5b2979decbd2975fc16e67e334ea56f1056c246d  bookgate-0.1.2.apk' | sha256sum -c -
  work=$(mktemp -d)
  trap 'rm -f "$work/shared.zip" && rmdir "$work"' EXIT
  unzip -p bookgate-0.1.2.apk assets/chaquopy/app.imy > "$work/shared.zip"
  PYTHONPATH="$work/shared.zip" python3 -B -m unittest discover -s mobile/tests
)
```

## Android 本地构建

需要 JDK 17、Gradle 8.10.2、Android SDK Platform 35、Build Tools 35、Python 3.13，以及仓库根目录下与发布版本匹配的 `bookgate/` 源码。具体模块见 [Gradle 配置](app/build.gradle) 中的 `sharedPythonModules`。构建任务会跳过缺失的文件，缺包时即使能生成 APK，运行时导入书籍也会失败。上面的临时测试路径只对 Python 测试生效。

准备好依赖后，从仓库根目录构建。安装到设备还需 adb 和兼容的签名。

```sh
gradle -p mobile :app:assembleDebug
adb install -r mobile/app/build/outputs/apk/debug/app-debug.apk
```
