# PaperLens · 文献阅读助手

**丢进去一篇论文，得到一个 HTML 文件：英中双语对照 + 逐段中文批注 + 论证结构总览。**

PaperLens 读一篇学术论文，然后产出一个自包含的 `.html` 页面：每一段英文原文旁边就是它的中文意译，再往右是一张中文批注卡；句子里真正承担论证分量的部分，按"它在论证里干的活"着色。

它就是按精读作业的真实流程做的：先读英文，拗口的从句看下面的译文，再往右看这一段在整篇论证里到底在做什么。

![PaperLens 报告：导航栏、五色图例、sticky 章节导航、英中双栏正文](examples/shot-desktop.png)

![底部论证结构总览：五段式骨架 + 核心主张 / 最强处 / 最弱处](examples/shot-outline.png)

---

## 产出什么

一个 HTML 文件。不用构建、不用框架、不用服务器，断网也能打开。

| 区块 | 内容 |
| --- | --- |
| **顶部导航栏** | 论文标题、课程信息、作者/来源行，四个计数（段落数、高亮数、章节数、定位命中率） |
| **五色图例** | 五个分析维度，点一下可以隐藏该类高亮，带各类计数 |
| **sticky 章节导航** | 跳转任意章节 +「总览 ↓」，并高亮当前所在章节 |
| **左栏（英文）** | Lora 衬线的英文原文，按五维高亮；下方紧接中文意译，浅米色块 + 左侧细竖线 |
| **左栏（中文译文）** | 意译为主，读起来像中文学术论文，不逐字直译，不加高亮 |
| **右栏（批注）** | 逐段对应：**段落功能** → **逻辑角色** → **论证技巧 / 潜在漏洞** → 一行强度判断 |
| **底部总览** | 五段式骨架（问题 → 论点 → 证据 → 反驳 → 结论）+ 一句话核心主张 + 论证最强处 / 最弱处各一条 |
| **响应式** | ≥1080px 双栏，窄屏单栏；附打印样式，可直接当作业交 |

五个维度：

| 颜色 | 维度 | 标什么 |
| --- | --- | --- |
| 黄 | 核心论点 / thesis | 这一段存在的理由：它想立起来的主张 |
| 红 | 关键概念 / term | 论证依赖其定义的术语（定义被偷换，论证就塌） |
| 蓝 | 实证证据 / evidence | 数字、数据集、实验结果 |
| 绿 | 让步 / 反驳处理 / concession | 主动提出并处理的反对意见、承认的适用边界 |
| 紫 | 方法论说明 / method | 研究怎么做的、测了什么、怎么算的 |

---

## 快速开始

```bash
git clone https://github.com/jimihua1014/paperlens.git
cd paperlens
pip install -e .            # 核心：只用标准库
pip install -e ".[pdf]"     # 需要读 PDF 时再加 PyMuPDF

# 1）先看成品：不需要 API key，不联网
paperlens demo -o demo-report.html

# 2）标注真实论文
export PAPERLENS_API_KEY=sk-...
paperlens build paper.pdf -o report.html --course "学术写作 · 第 6 周"

# 3）校验产物
paperlens check report.html
```

`paperlens demo` 会用内置的 10 段样例论文渲染一份完整报告，所以刚 clone 下来、什么都没配，也能先看到东西。

---

## 模型接入

任何 OpenAI 兼容的 `/chat/completions` 端点都能用。内置预设：

| `--provider` | Base URL | 默认模型 | Key 来源 |
| --- | --- | --- | --- |
| `deepseek`（默认） | `https://api.deepseek.com/v1` | `deepseek-chat` | `DEEPSEEK_API_KEY` |
| `openai` | `https://api.openai.com/v1` | `gpt-4o-mini` | `OPENAI_API_KEY` |
| `moonshot` | `https://api.moonshot.cn/v1` | `moonshot-v1-32k` | `MOONSHOT_API_KEY` |
| `zhipu` | `https://open.bigmodel.cn/api/paas/v4` | `glm-4-plus` | `ZHIPU_API_KEY` |
| `ollama` | `http://localhost:11434/v1` | `qwen2.5:14b-instruct` | 本地，免 key |
| `lmstudio` | `http://localhost:1234/v1` | `local-model` | 本地，免 key |

自建网关：`--base-url https://your-gateway/v1 --model your-model`。

环境变量：`PAPERLENS_API_KEY`、`PAPERLENS_PROVIDER`、`PAPERLENS_MODEL`。

```bash
# 全离线：用本地模型标注
paperlens build paper.pdf --provider ollama --model qwen2.5:14b-instruct
```

一篇 10 段的论文大约几个请求（每 ~6 段一个请求，外加一个生成总览的请求），token 消耗在几万量级。

---

## 命令行

```
paperlens build <input> [-o report.html] [options]
paperlens demo  [-o report.html]        # 等价于 build --demo
paperlens check <report.html>           # 结构自检
```

| 参数 | 含义 |
| --- | --- |
| `-o, --output` | 输出路径，默认 `report.html` |
| `--course` | 显示在导航栏的课程信息 |
| `--title` | 覆盖自动识别的论文标题 |
| `--provider / --model / --base-url / --api-key` | 模型解析，命令行优先于环境变量 |
| `--batch-size` | 每次请求几段，默认 6；模型输出被截断就调小 |
| `--cache-dir / --no-cache` | 标注缓存，默认 `~/.cache/paperlens` |
| `--demo` | 渲染内置样例，忽略输入文件 |
| `--open` | 生成后打开浏览器 |
| `-q, --quiet` | 少打日志 |

退出码：`0` 正常 · `1` 模型/IO 错误 · `2` 参数错误 · `130` 中断。

---

## 实现要点

```
PDF / Markdown / 文本
        │  extract.py   版面感知解析 → Section[] → Paragraph[]
        ▼
   分批 + 提示词         annotate.py   ← 每 ~6 段一个请求
        │                             ← 严格 JSON 输出，术语表向后传递
        ▼
   高亮定位               "引文" → 精确偏移，程序算，不靠模型数数
        │
        ▼
   Report 数据类          schema.py  （可 JSON 序列化 → 缓存、测试）
        │
        ▼
   单文件 HTML            render.py  （手写 builder，没有模板引擎）
```

两个决定撑起了整个设计：

**一、高亮位置由程序定位，而不是让模型报偏移量。** 让 LLM 给出字符 offset，在长段落上必然会漂几个字，页面就悄悄错位了。PaperLens 改要"这一段里哪些词原样属于这个维度"，然后三级定位：先精确 `str.find`；失败则做 NFKC 规范化后匹配，并用索引映射回原文（弯引号、连字、不换行空格都能对上）；再失败则按截断的词序列重试（模型轻微改写的情况）。仍然定位不到的会被丢弃并在页脚报告——宁可少一条，也不出错位。内置样例的命中率是 **100%**。

**二、重叠按几何关系消解。** 按起点排序，任何从已接受区间内部开始的 span 直接丢弃，于是 `<mark>` 永远不会嵌套，HTML 永远合法。

其余的都很朴素：`urllib` 发请求（不引 `openai`、不引 `httpx`），手写 builder 而不上 Jinja（半夜不会栽在模板语法上），单遍正则填充占位符（注入的正文不会被二次替换）。

---

## 设计取舍

- **一个 grid 装两栏。** 每段输出两个 grid 子元素（左边 article、右边 aside），批注天然和它的段落同一行，不需要 JS 量高度。章节标题用 `grid-column: 1 / -1` 横跨。
- **能打印。** 打印样式去掉导航和图例、拆掉网格、给段与批注加 `break-inside: avoid`——报告可以直接当作业交。
- **CSS 走广兼容。** 关键的间距不用 flex `gap`（改 margin），不碰 `color-mix()`、`:is()`，这样在旧内核（微信 webview、Chrome 83 时代的嵌入式浏览器）里不会塌。
- **字体不阻塞渲染。** Lora + IBM Plex Sans + Noto Serif SC 异步加载；离线时回落到系统衬线/无衬线，版式不散。

---

## 目录结构

```
paperlens/
├── src/paperlens/
│   ├── schema.py       # 数据类 + 维度/功能枚举，JSON 往返
│   ├── extract.py      # PDF（PyMuPDF）、Markdown、纯文本解析
│   ├── llm.py          # 标准库实现的 OpenAI 兼容客户端、预设、重试
│   ├── annotate.py     # 提示词、分批、高亮定位、重叠消解、缓存
│   ├── render.py       # HTML builder、页面模板、结构自检
│   ├── cli.py          # build / demo / check
│   ├── templates/      # report.css、report.js（内联进产物）
│   └── fixtures/       # demo_paper.md + demo_annotations.json
├── tests/              # 标准库 unittest 套件（离线）
├── tools/              # snapshot.py、check_drift.py、check_wheel.py
├── examples/           # demo-report.html 与参考截图
└── docs/               # design.md、architecture.md
```

---

## 测试

```bash
make test        # python -m unittest discover -s tests -v
make check       # 重新生成 demo 并校验 HTML 结构
make shot        # 刷新 examples/shot-*.png（需要 Chrome 或 Edge）
python tools/check_drift.py --strict   # 对比已提交的 demo 与最新构建
```

覆盖：数据结构往返、高亮定位（含规范化与截断两条兜底路径）、重叠消解、HTML 结构合法性、CLI 端到端（`demo` → `check` → 退出码）。全部离线，不需要网络。

`tools/check_drift.py` 只比较 `<main>` 之后的内容（导航栏里的生成时间天然不同），保证仓库里那份 demo 不会悄悄过期；`tools/check_wheel.py` 打开构建出的 wheel，断言 CSS、JS 与 fixture 都在包里。

---

## 已知限制

- **复杂双栏 + 浮动图的 PDF** 可能丢失阅读顺序。纯文本 / Markdown 输入永远可靠；PDF 版面太脏时，先转成文本。
- **译文与批注质量跟着模型走。** 大模型对充满让步与引用的学术腔明显更好；7B 级本地模型容易漏掉反讽和让步动作。
- **不解读图表。** 公式只以文本形式保留。
- **长文更贵。** 每 6 段一个请求是刻意的取舍（局部连贯性 vs. 请求数），用 `--batch-size` 和 `--cache-dir` 调。
- **目前只做英译中。** 提示词层就是一个字典，换语言对改动不大（见 `docs/design.md`）。

---

## Roadmap

- [ ] `--dry-run`：只导出批注 JSON，人工改完再渲染
- [ ] 第二种目标语言（日 / 德），`--target-lang`
- [ ] 图表标题单独成块批注
- [ ] 整份书单的静态站点（首页 + 每篇导航）
- [ ] HTML golden-file 快照测试

---

## 许可

MIT，见 [LICENSE](LICENSE)。

内置样例论文（`src/paperlens/fixtures/demo_paper.md`）为本项目虚构，其中的数字只用于演示版式，不代表任何真实研究结论。
