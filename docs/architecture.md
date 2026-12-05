# 架构 / Architecture

```
                        ┌──────────────────────────────────────────┐
  paper.pdf  ───┐       │  extract.py                              │
  paper.md   ───┼──────▶│  · PDF: block 分组 → 双栏检测 → 去页眉页脚 │
  paper.txt  ───┘       │  · MD/TXT: `#` 定章节，空行定段落         │
                        │  → ExtractResult(title, sections[])      │
                        └──────────────────┬───────────────────────┘
                                           │
                                           ▼
                        ┌──────────────────────────────────────────┐
                        │  annotate.py                             │
                        │  1. 分批（≤6 段 / ≤2600 词）              │
                        │  2. BATCH_PROMPT → JSON（zh + spans + note）│
                        │  3. Cache（content hash）——重跑不花钱       │
                        │  4. locate_span：三级定位                  │
                        │  5. resolve_overlaps：几何消解             │
                        │  6. OUTLINE_PROMPT → 五段式骨架            │
                        └──────────────────┬───────────────────────┘
                                           │  Report（纯数据，可 JSON 化）
                                           ▼
                        ┌──────────────────────────────────────────┐
                        │  render.py                               │
                        │  builder 函数 → PAGE 模板 → _fill 单遍替换 │
                        │  check_html() 结构自检 / audit() 内容体检  │
                        └──────────────────┬───────────────────────┘
                                           │
                                           ▼
                                  report.html（单文件，内联 CSS/JS）
```

## 模块职责

| 模块 | 输入 | 输出 | 备注 |
| --- | --- | --- | --- |
| `schema.py` | — | `Report` / `Section` / `Paragraph` / `Span` / `Note` / `Outline` | 唯一的数据契约；`to_dict` / `from_dict` 双向，便于缓存与测试 |
| `extract.py` | 路径或字符串 | `ExtractResult` | PDF 需要 `paperlens[pdf]`；纯文本路径永远可用 |
| `llm.py` | `Provider` | JSON | 只用 `urllib`；重试 3 次，指数退避；`chat_json` 容忍 ```json 包裹 |
| `annotate.py` | `ExtractResult` + client | `Report` | 提示词、分批、定位、重叠、缓存都在这里 |
| `render.py` | `Report` | HTML 字符串 | 无模板引擎；`PAGE` 是唯一模板，占位符 17 个 |
| `cli.py` | argv | 退出码 | `build` / `demo` / `check`；`--demo` 走 `_load_demo` 绕开网络 |

## 数据流的一次具体追踪

以 `paperlens build paper.md -o r.html` 为例：

1. `cli.cmd_build` → `extract.load("paper.md")` → `ExtractResult`（N 个 `RawSection`）
2. `annotate(extracted, client, options)`：
   - 把 `RawSection.paragraphs` 拍平成 `Paragraph(id="p001"…)`，挂在 `Section` 下
   - `_batches()` 按段数与词数双阈值切批
   - 每批一次 `llm.chat_json()`；结果按 `id` 写回 `Paragraph.zh` / `.spans` / `.note`
   - 缓存键 = `content_hash(model, prompt_version, paragraph.en)`，命中则跳过请求
   - 全部段落完成后 `locate_all()` 一次性定位，`resolve_overlaps()` 消解冲突
   - 再一次请求生成 `Outline`（骨架 5 条 + thesis + strongest + weakest）
   - `_finalize()`：统计 `p.located`、把丢弃的 span 记进 `report.warnings`
3. `render(report)` → `check_html()` / `audit()` → 写文件
4. `_summarize()` 打印段落数、高亮数、命中率、分维计数、token 用量、耗时

## 失败模式与对策

| 现象 | 成因 | 这里的处理 |
| --- | --- | --- |
| 高亮切在词中间 | 用模型给的 offset | 永不采信 offset，改为程序定位（`locate_span`） |
| `<mark>` 嵌套导致 HTML 崩 | 两个 span 部分重叠 | `resolve_overlaps` 裁剪/丢弃；`check_html` 再兜一层标签配对检查 |
| 模型输出被截断 | 一批段落太多 | `--batch-size` 调小；`chat_json` 对截断 JSON 报 `LLMError` 而不是静默半份数据 |
| 图例颜色对不上卡片 | 模型自创 function 标签 | `PARAGRAPH_FUNCTIONS` 白名单 + `Note.normalized()` 降级 |
| 重跑一次又花钱 | 无缓存 | `Cache` 按 `content_hash` 落盘，模型/提示词/正文任一变化才失效 |
| 正文里出现 `{body}` 被替换 | 多遍 `str.replace` | `_fill()` 单遍正则替换 |
| 旧内核里排版塌掉 | flex `gap` / `color-mix()` | 关键间距一律用 margin；颜色用预定义 CSS 变量 |

## 性能

- 10 段论文：2 次标注请求 + 1 次大纲请求，几十秒内完成（取决于模型）。
- 渲染：10 段 ≈ 60 KB HTML，纯字符串拼接，毫秒级。
- 定位：每段 `find` 是 O(n·m)，n 为段长；一篇 40 段的论文实测 < 20 ms。
- 缓存命中时重渲染零网络请求——改 CSS 调版式不用重新标注。
