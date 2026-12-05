# 设计说明 / Design notes

这份文档记录 PaperLens 的三条主线决策：为什么高亮位置不由模型给、为什么批注要与段落"同行不同栏"、以及为什么整个项目不引第三方运行时依赖。想改行为的人先读这里，再动代码。

---

## 1. 为什么不让模型输出字符偏移

最直观的实现是让模型返回 `{"text": "...", "start": 12, "end": 45}`。它在短段落上能跑，在长段落上会漂：模型数不准字符，尤其是句子里有引号、连字符、缩写的时候。偏移一错，`<mark>` 就切在词中间，页面看起来像被虫蛀过，而且是"静默错误"——没有任何报错，你得一段一段肉眼查。

所以契约改成：**模型只负责挑句子，程序负责定位**。

```json
{"text": "retrieval reduces unsupported claims by more than half", "type": "evidence"}
```

`annotate.locate_span()` 分三级：

| 级别 | 做什么 | 解决的失败模式 |
| --- | --- | --- |
| 1 · 精确 | `paragraph.find(quote)` | 模型原样摘抄（大多数情况） |
| 2 · 规范化 | NFKC + 小写 + 引号/破折号折叠，配一张索引映射表 | 弯引号 vs 直引号、`—` vs `-`、不换行空格、大小写改动 |
| 3 · 截断 | 从尾部逐词丢弃，直到命中（最少保留 4 个词） | 模型在句尾多写/改写了一个词 |

三级都失败就丢弃这条 span，并在 `audit()` 里报告比例。**宁可少一条高亮，也不要错的偏移。**

索引映射是第 2 级的关键：规范化会改变字符串长度（丢掉标点和重复空格），所以 `haystack.find()` 得到的下标不能直接用。`_normalize()` 同时返回 `idx: list[int]`，记录每个规范化字符来自原串的哪个位置，命中后 `start = idx[pos]`、`end = idx[pos + len - 1] + 1` 就能映射回去。

## 2. 为什么批注与段落"同一行、不同栏"

双栏最容易踩的坑是用两套独立的列表（左栏一堆段落、右栏一堆批注），靠 JS 量高度对齐。窗口一缩放、字体一加载、某条批注长了两行，整页就错位。

PaperLens 的做法是**每段输出两个 grid 子元素**：

```html
<article class="para" data-pid="p003">…</article>
<aside class="note" data-color="yellow" data-pid="p003">…</aside>
```

```css
.paper-grid { display: grid; grid-template-columns: minmax(0, 1.62fr) minmax(320px, 1fr); gap: 34px; }
.section-head { grid-column: 1 / -1; }
```

于是对齐是布局引擎的责任：同一行的两个子元素天然等高起点，不需要一行 JS。窄屏把 `grid-template-columns` 改成单列，顺序自然是"英文 → 中文 → 批注"，不需要重排 DOM。`data-pid` 同时被 report.js 用来做 hover 联动（悬停段落时右边对应卡片描边）。

## 3. 为什么零运行时依赖

`pip install paperlens` 应该在一台装不了 `openai`、`httpx`、`jinja2` 的机器上也能成功——校园网、内网镜像、锁死的实验环境都是真实场景。

- **HTTP**：`urllib.request` 一个 POST + 指数退避重试，够用，且不引入版本冲突。
- **模板**：手写 builder 函数（`render_section` / `render_note` / …），最后用**单遍正则替换**填充占位符。单遍很重要：如果分多遍 `str.replace`，用户正文里恰好出现 `{body}` 这样的字符串就会被二次替换。`_fill()` 用 `_PLACEHOLDER_RE.sub(lambda …)` 一次性完成。
- **PDF**：唯一的重依赖，做成 optional extra `paperlens[pdf]`。不装也能跑 `.md` / `.txt` 和 `--demo`。

## 4. 提示词的三个约束

写在 `annotate.py` 的 `BATCH_PROMPT` 里，每条都对应一个已经踩过的坑：

1. **`zh` 要意译，不要逐字**。逐字译出来的中文在学术长句上不可读，读者会直接跳过译文——那这一步就白做了。提示词明确要求"读起来像中文期刊论文"，并禁止翻译腔的"被…所…"结构。
2. **`spans.text` 必须是原文逐字引用，2–14 个词**。太长的高亮没有信息量（整段发黄），太短的会撞词（"the"、"model"）。上限 14 词同时控制了第 3 级截断兜底的命中率。
3. **`function` 必须从固定枚举里选**。否则模型会发明"Introduction-ish"这类标签，图例和配色表就对不上了。`Note.normalized()` 再把非法值降级成 `Transition`，双保险。

术语一致性靠 `glossary` 传递：第一批里模型定下 `anchoring = 锚定`，后续批次的 prompt 里会带上这份对照表，避免同一篇里"锚定/扎根/锚固"三种译法。

## 5. 分色到卡片的映射

右栏卡片左侧那条 4px 色边不是随便配的，它来自段落的**功能**而不是高亮维度：

```
Providing evidence → blue    Rebuttal / Conceding → green
Stating the thesis → yellow  Methodology → purple
```

于是从上往下滚动时，右栏颜色本身就编码了论证节奏：黄（立论）→ 蓝（证据）→ 绿（让步）→ 黄（收束）。这是免费的信息层，不需要额外的图标或标题。

## 6. 想扩展的话

| 想做的事 | 改哪里 |
| --- | --- |
| 换目标语言（日 / 德） | `annotate.SYSTEM_PROMPT`、`BATCH_PROMPT` 的语言指令，`schema.FUNCTION_ZH` 增加对应标签，`render` 里 `.zh` 的 class 改名（或参数化） |
| 增加第六个维度 | `schema.DIMENSIONS` + `DIMENSION_ORDER` + `templates/report.css` 的 `--hl-*` / `--hi-*` 变量 + 图例（自动渲染，不需要改 HTML） |
| 自定义学院模板 | 复制 `templates/report.css`，改 `--navy` / `--paper` 与字体栈；CSS 内联进产物，产物仍是单文件 |
| 接入新模型厂商 | `llm.PRESETS` 加一行（base_url, 默认模型, 环境变量名），其余不用动 |
| 输出 docx / pdf | 不要改 `render.py`，而是加 `export.py`，从 `Report` 走另一条渲染路径——`Report` 已经是完全 JSON 化的中间表示 |
