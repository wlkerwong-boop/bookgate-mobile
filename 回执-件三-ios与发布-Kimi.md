# Bookgate 手机版件三回执 · iOS PWA、三样本与公开发布

目标／接续件一、件二，完成 PWA 双向短译补全、EPUB／PDF／TXT 三样本实测、发布树密钥扫描及公开链接复核。  
输入／工作树 `codex/mobile-1212`；件二已实测 APK 与 Hermes 已建公开仓、Pages、Release。  
输出／`mobile/ios-pwa/` 翻译功能与离线更新修正、逐样本日志和截图、公开仓增量提交、本回执。  
验收点／公开 PWA 和 Chromium 移动端验收通过；**真实 iPhone／iOS Simulator 主屏安装与 Safari 离线未验证，不写成 iOS 三项已通过**。

## 一、发布入口

- **公开仓**：https://github.com/wlkerwong-boop/bookgate-mobile （HTTP 200）
- **PWA**：https://wlkerwong-boop.github.io/bookgate-mobile/ （HTTP 200）
- **APK 下载**：https://github.com/wlkerwong-boop/bookgate-mobile/releases/download/v0.1.0/bookgate-0.1.0-debug.apk （跟随重定向后 HTTP 200）
- **本地 APK**：`mobile/evidence/bookgate-0.1.0-debug.apk`
- **SHA-256**：`01f166b2ea1c54357584c01319b63b2cde9eb7df671467db04207c9048b39e77`

GitHub Release 云端 digest 同为上述 SHA-256，文件大小 34,780,205 字节。沿用件二已安装、已实测的调试签名 APK；任务书明确件二 APK 不重做，因此本轮不用未实测的新 Release 包替换它。公开仓主页已设置 PWA 地址。

[公开链接 HTTP 记录](mobile/evidence/public-http-check.txt) · [APK 哈希记录](mobile/evidence/apk-sha256.txt)

## 二、iOS PWA 三项口径

| 验收项 | 实际结果 |
| --- | --- |
| iPhone 主屏安装 | **未验证**。本机 `xcrun simctl` 不可用；开启 Mac Wi‑Fi 后，「iPhone 镜像」仍显示「无法连接 iPhone」，没有可操作的真机或模拟器。 |
| 离线可开 | **公开 PWA 的 Chromium 移动端实测通过，iOS Safari 未验证**。Service Worker 控制页面并缓存 13 个资源后，切换浏览器离线并重开，页面、抽取器和翻译闸门仍加载。另一次本地验收直接停止 HTTP 服务后重开也通过。 |
| 选本地文件＋抽章节＋导图 | **公开 PWA 的 Chromium 移动端实测通过，iOS Safari 未验证**。在公开页离线重开后选择 TXT，抽出 2 节并生成含 3 个矩形节点的 SVG 导图。 |

[公开 PWA 离线导图日志](mobile/evidence/public-pwa-check.txt) · [截图](mobile/evidence/public-pwa-offline-map.png) · [本地停服离线记录](mobile/evidence/pwa-chromium-offline.txt) · [iOS 环境记录](mobile/evidence/ios-environment.txt)

PWA 本轮补了英译中／中译英短段翻译、对应方向机械闸门、术语表、模型设置和译文下载。默认浏览器直连 DeepSeek；key 只在当前页面内存，不写 localStorage。也可使用本机 Ollama。导航改为网络优先、离线回退，避免更新一直被旧 HTML 缓存遮住。

## 三、三样本逐项实测

三样本均通过真实文件输入，不是只调用解析函数；笔记都实际填写项目并生成「提取 → 连接 → 转化」三段，翻译都经浏览器请求本机 Ollama 0.24.0／`qwen2.5:1.5b`，机械闸门通过后才显示结果。未使用真实 API key 或付费额度。

### EPUB

样本：`~/wuzhu-hermes/bookgate-样例-中译英-The-Art-of-War-en.epub`，40,313 字节。  
抽章：14 节、105 段；笔记三段完整；导图覆盖前 9 章。  
英→中原文取自样书连续段落：“War is a way of deception…”；输出“战争是一种欺骗的方式。因此，当可能时，展示无能……”；1 段过闸。

[抽章日志](mobile/evidence/sample-epub-chapters.txt) · [抽章截图](mobile/evidence/sample-epub-chapters.png) · [笔记日志](mobile/evidence/sample-epub-notes.txt) · [笔记截图](mobile/evidence/sample-epub-notes.png) · [翻译日志](mobile/evidence/sample-epub-translation.txt) · [翻译截图](mobile/evidence/sample-epub-translation.png) · [导图日志](mobile/evidence/sample-epub-map.txt) · [导图截图](mobile/evidence/sample-epub-map.png)

前两次模型输出分别因英文回显、数字 `5` 未按规则保留而被闸门拒绝，未显示为成功；保留[第一次](mobile/evidence/sample-epub-translation-attempt1.txt)和[第二次](mobile/evidence/sample-epub-translation-attempt2.txt)记录。

### PDF

样本：`~/wuzhu-hermes/2026-12-11-重排版样张-五页.pdf`，973,509 字节，有文字层。  
抽取：1 节、158 段；笔记三段完整；生成 1 章 SVG 导图。  
中→英原文“把力气留给清楚的任务，给重要回应留出时间。”；输出 “Focus your energy on clear tasks and allocate time for important responses.”；1 段过闸。

[抽章日志](mobile/evidence/sample-pdf-chapters.txt) · [抽章截图](mobile/evidence/sample-pdf-chapters.png) · [笔记日志](mobile/evidence/sample-pdf-notes.txt) · [笔记截图](mobile/evidence/sample-pdf-notes.png) · [翻译日志](mobile/evidence/sample-pdf-translation.txt) · [翻译截图](mobile/evidence/sample-pdf-translation.png) · [导图日志](mobile/evidence/sample-pdf-map.txt) · [导图截图](mobile/evidence/sample-pdf-map.png)

### TXT

样本：`~/wuzhu-hermes/bookgate-样例-中译英-孙子兵法节选.txt`，6,506 字节。  
抽取：2 节、25 段；笔记三段完整；生成 2 章 SVG 导图。  
中→英原文“孫子曰：兵者，國之大事，死生之地，存亡之道，不可不察也。”；输出 “The general says: War is of great importance, a matter of life and death, survival or destruction, and cannot be overlooked.”；1 段过闸。

[抽章日志](mobile/evidence/sample-txt-chapters.txt) · [抽章截图](mobile/evidence/sample-txt-chapters.png) · [笔记日志](mobile/evidence/sample-txt-notes.txt) · [笔记截图](mobile/evidence/sample-txt-notes.png) · [翻译日志](mobile/evidence/sample-txt-translation.txt) · [翻译截图](mobile/evidence/sample-txt-translation.png) · [导图日志](mobile/evidence/sample-txt-map.txt) · [导图截图](mobile/evidence/sample-txt-map.png)

## 四、发布树密钥扫描

在独立发布 worktree `mobile/.toolchain/public-release` 对将要推送的 `HEAD` 执行。代码提交 `4e038e4` 和加入回执后的最终提交均按同一口径复核。

```sh
git ls-tree -r --name-only HEAD | grep -iE "adbkey|keystore|\.env"
```

```text
（无输出）
grep_exit=1
```

实际执行任务书原命令。下面仅在书写时用相邻引号拼接该 JWT 前缀，避免回执文件自身形成命中；shell 拼接后的正则与任务书完全一致：

```sh
git grep -nE "sk-[A-Za-z0-9]{20,}|eyJh''bGci|BEGIN [A-Z ]*PRIVATE KEY|AKIA[0-9A-Z]{16}" HEAD
```

```text
（无输出）
grep_exit=1
```

两个退出码 1 都表示 grep 未找到匹配，两条检查通过。全树此前发现的 `mobile/.toolchain/android-home/adbkey` 仍保持原状；它由 `mobile/.gitignore` 第 1 行 `.toolchain/` 忽略，不在发布树，不再作为停线理由。未清理或改写 Git 历史，未强推。

## 五、测试与未验证项

- `python3 -m unittest discover -s mobile/tests`：6 项通过。[日志](mobile/evidence/mobile-tests-kimi.txt)
- JavaScript／Python 闸门对照：双向放行、数字缺失、段数错误共 4 组结果完全一致。[日志](mobile/evidence/pwa-gate-parity.txt)
- `node --check`：`translate.js`、`reader.js`、`extract.js`、`sw.js` 通过；manifest JSON、`git diff --check`、`docs/` 与 `mobile/ios-pwa/` 一致性检查通过。
- 公开 Pages 构建完成后，真实浏览器加载翻译模块、离线重开、选 TXT 和生成导图通过；仓、PWA、manifest、翻译模块和 APK 的 HTTP 复核见[记录](mobile/evidence/public-http-check.txt)。
- 整仓 `python3 -m pytest`：117 通过、1 失败。失败仍是 `tests/test_wizard.py::test_extract_book_normalizes_epub` 缺少未提交基线 `samples/aesop-smoke.epub`，与件二记录相同，不是本轮 PWA 改动引入，未越权修无关测试。[日志](mobile/evidence/python-suite-kimi.txt)
- **未验证**：真实 iPhone 主屏安装、iOS Safari 离线、iOS 文件选择器；DeepSeek 实网与真实 key；物理 Android 手机。翻译实测仅证明本机小模型端到端与机械闸门，不等于人工语义审校通过。

全程未购买 Apple 开发者账号或付费 key，未读写信箱；只推送公开仓 `bookgate-mobile`，未推送桌面仓或私有生产仓。
