# 备考小助手（Exam Prep Assistant）

<p>
  <img src="assets/icon.png" width="88" align="right" alt="备考小助手图标">
  <strong>把零散备考资料变成私有、离线运行的本地刷题应用。</strong><br>
  一个可移植的 AI Skill + 确定性 Python 工具链，支持 PDF、DOCX、Markdown、TXT、笔记与题库数据。
</p>

[English](README.md) · [Skill 入口](SKILL.md) · [参与贡献](CONTRIBUTING.md) · [安全说明](SECURITY.md)

![Python 3.9+](https://img.shields.io/badge/Python-3.9%2B-1657c8)
![离线运行](https://img.shields.io/badge/runtime-offline-177b50)
![MIT License](https://img.shields.io/badge/license-MIT-b45309)

备考小助手会生成一个可独立运行的应用，内置题库、笔记阅读、错题本、收藏、薄弱点归纳、桌面/手机版式、启动器，以及可选的 macOS 原生 `.app` 打包能力。

项目分为两层：

- **Skill 层**（`SKILL.md` + `references/`）：告诉 AI Agent 如何生成项目、整理资料、拆分题目并完成自检。
- **确定性工具层**（`scripts/` + `template/`）：负责生成、构建、校验、运行和打包；成品运行时不依赖 AI 客户端。

生成的应用不需要账号、云服务或联网，默认本地服务只监听 `127.0.0.1`。

## 主要能力

| 模块 | 内容 |
|---|---|
| 资料输入 | PDF、DOCX、Markdown、TXT；保留页码标记；提示扫描件 / OCR |
| 题库构建 | 字段校验、选项与答案规范化、精确去重、知识点自动补全 |
| 学习功能 | 练习、错题本、收藏、薄弱点分析、本地学习记录 |
| 笔记阅读 | Markdown 章节分组、自动提纲与锚点、本地笔记索引 |
| 界面版式 | 桌面三栏布局；手机单列布局、安全区与 44px 触控目标 |
| 视觉与图标 | 6 套纯色主题、自定义主色、PNG/ICNS/ICO/SVG 图标、不使用渐变 |
| 交付方式 | 跨平台启动器、桌面快捷方式、可选 macOS WKWebView 原生 `.app` |
| 质量保障 | doctor 自检、单元测试、端到端流程测试、GitHub Actions CI |

## 工作原理

![架构图](assets/architecture.svg)

1. `scaffold.py` 把应用模板和确定性工具复制到目标目录。
2. `ingest.py` 把资料统一转换成 Markdown，并标记没有文本层的扫描 PDF。
3. AI Agent 或人工阅读转换后的 Markdown，写出 `qa.json`，并把讲解内容放入 `content/`。
4. `build_bank.py` 与 `build_notes.py` 生成题库和笔记索引。
5. `doctor.py` 检查文件、JSON、本地 HTTP 接口与首页。

语义整理阶段不允许臆造答案：原文不足或不确定的题目使用 `needs_review: true` 标记。

## 快速开始

### 环境要求

- Python **3.9+**
- 可选 PDF 解析：`python3 -m pip install pymupdf`，或安装 Poppler `pdftotext`
- 可选 macOS 原生打包：Xcode Command Line Tools（`swiftc`）与 PyInstaller
- 标准版应用运行时不依赖任何第三方 Python 包

### 一键运行示例

```bash
python3 examples/build_demo.py --dest .demo/exam-prep
python3 .demo/exam-prep/start.py
```

示例会生成 6 道题、3 篇笔记和一份资料解析清单，输出位于被 `.gitignore` 忽略的 `.demo/` 目录。

### 手动生成自己的应用

```bash
# 1. 生成独立项目
python3 scripts/scaffold.py --dest "$HOME/Desktop/我的备考" --name "我的备考" \
  --preset blue-white --mark book

# 2. 解析原始资料
python3 scripts/ingest.py "$HOME/Documents/备考资料" \
  --out "$HOME/Desktop/我的备考/extracted" --render-pages

# 3. 整理内容（交给 AI Agent 或人工完成）：
#    - 按 references/data-model.md 的格式写 qa.json
#    - 把讲解型 Markdown 放入 content/

# 4. 建库与自检
python3 "$HOME/Desktop/我的备考/tools/build_bank.py" qa.json \
  --project "$HOME/Desktop/我的备考" --title "我的题库" --stats
python3 "$HOME/Desktop/我的备考/tools/build_notes.py" \
  --content "$HOME/Desktop/我的备考/content" --stats
python3 "$HOME/Desktop/我的备考/tools/doctor.py" "$HOME/Desktop/我的备考"
```

之后运行 `python3 "$HOME/Desktop/我的备考/start.py"` 或双击生成的启动器。

## 作为 AI Skill 使用

把整个仓库目录复制到所用 Agent 的技能目录（例如 `~/.codex/skills/exam-prep-assistant`），保持 `SKILL.md`、`references/`、`scripts/`、`template/` 的相对结构不变。

示例提示词：

```text
使用 $exam-prep-assistant 把 ~/Documents/金融备考 里的 PDF 和笔记做成一个
名为“金融备考”的本地离线刷题应用。先用桌面版式，蓝白主题；
原文不清楚的答案请标成待复核，不要自行补写。
```

`SKILL.md` 只保留发现、路由和核心流程；更详细的命令与约束放在 `references/`，按需读取。当前应用界面文字为简体中文，题库和笔记内容可以使用任意语言。

## 仓库结构

```text
exam-prep-assistant/
├── SKILL.md                  # Agent 入口与核心工作流
├── README.md / README.zh-CN.md
├── template/                 # 可直接审阅的应用模板（server、web、start.py）
├── scripts/
│   ├── scaffold.py           # 复制模板，生成配置、主题、图标、启动器
│   ├── ingest.py             # PDF/DOCX/MD/TXT 转规范化 Markdown
│   ├── build_bank.py         # 校验、去重、打标并写入题库
│   ├── build_notes.py        # 生成笔记索引与标题锚点
│   ├── apply_theme.py        # 由主色派生纯色主题变量
│   ├── make_icon.py          # 生成 PNG / ICNS / ICO / SVG
│   ├── make_launcher.py      # 生成各平台启动文件与快捷方式
│   ├── package_app.py        # 打包 macOS WKWebView 原生 .app
│   ├── doctor.py             # 项目与 HTTP 自检
│   └── common.py             # 公共工具函数
├── references/               # 按需加载的 Agent 参考文档
├── examples/                 # 示例题目、笔记、原始资料与一键构建脚本
├── tests/                    # unittest 单元与端到端测试
├── assets/                   # 仓库图标与架构图
└── .github/                  # CI、Issue 模板、PR 模板
```

## 安全与隐私

- **默认仅本机**：应用服务绑定 `127.0.0.1`。
- **显式局域网模式**：`--lan` 会绑定 `0.0.0.0`，方便同一 Wi-Fi 下的手机访问；**没有登录和用户隔离**，只能在可信私有网络使用，不能暴露到公网。
- **无遥测、无上传**：构建脚本不发送数据；`config.json` 中的可选 AI 配置默认关闭。
- **浏览器防护**：导入笔记的 HTML 会在浏览器端清洗；响应携带严格 CSP、`X-Frame-Options: DENY`、`nosniff` 与 `no-referrer`。
- **输入限制**：请求体上限 1 MB；阻止静态文件路径穿越；限制 DOCX 正文 XML 体积。
- **安全覆盖策略**：非空目录、已有桌面应用、已有打包产物都要求显式 `--force`；重新生成项目不会删除已有 `data/` 学习数据。

详细威胁边界见 [SECURITY.md](SECURITY.md)。

## 可选：打包 macOS 原生应用

只有用户明确要求“单个应用窗口、不挂浏览器”时才执行：

```bash
python3 "$HOME/Desktop/我的备考/tools/package_app.py" "$HOME/Desktop/我的备考" \
  --out "$HOME/Desktop/我的备考/我的备考.app" --force --no-desktop
```

脚本会编译 Swift/AppKit + WKWebView 壳，使用 PyInstaller 内置 Python 后端，嵌入前端与题库，并默认做 ad-hoc 签名。原生版运行数据位于 `~/Library/Application Support/<app_id>/`；关闭最后一个窗口时会终止内置服务。

Windows 与 Linux 使用生成的启动文件；当前仓库不提供经过验证的 Windows/Linux 单文件原生打包器。

## 开发与测试

```bash
python3 -m unittest discover -s tests -v
```

测试覆盖：

- 示例项目生成、资料解析、建库、笔记索引与 doctor 自检；
- 题目去重与字符串标签；
- `--force` 保留已有数据；
- 用户 Logo 生成 ICNS/ICO；
- 纯色主题与 CSS 覆盖值校验；
- CSP 与静态路径穿越拦截；
- Python/JavaScript 语法与仓库卫生检查。

CI 在 Ubuntu、macOS 上使用 Python 3.10–3.13 运行。贡献流程见 [CONTRIBUTING.md](CONTRIBUTING.md)。

## 当前边界

- 应用界面目前为简体中文；内容本身支持多语言。
- 手机版是响应式网页，不生成 WXML/WXSS 微信小程序工程。
- 原生单窗口打包目前仅支持 macOS。
- PDF 文本提取依赖 PyMuPDF 或 Poppler；扫描件需要另行 OCR。
- 语义拆题由 Agent 或人工完成；确定性脚本负责校验与构建，不猜答案。

## 许可证

MIT，详见 [LICENSE](LICENSE) 与 [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md)。
