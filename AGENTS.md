# PDF Sword - 技术文档

> 本文档面向开发者/维护者，说明代码结构、模块职责、数据流和关键设计决策。

## 项目概述

`pdf-sword` 是一个智能 PDF 章节分解工具。核心目标是：给定一个 PDF 文件，输出结构化的章节列表（标题 + 内容 + 层级）。

**三种分割策略（按优先级排序）：**

1. **PDF 内置书签（Outline）** — 最准确，直接读取 PDF 的目录/书签结构
2. **预设正则模式匹配（Pattern）** — 无需 API Key，通过正则匹配章节标题
3. **LLM 智能分析（LLM）** — 最后手段，调用大模型分析文档结构

## 文件结构

```
src/pdf_sword/
├── __init__.py          # 包入口，导出公共 API
├── models.py            # 全部数据模型（Pydantic）
├── parser.py            # PDF 文本提取 + 内置书签提取
├── patterns.py          # 预设正则模式 + 模式匹配引擎
├── chunker.py           # 主调度器（PDFChunker）， orchestrate 上面所有模块
├── llm_analyzer.py      # OpenAI LLM 调用封装
└── cli.py               # 命令行接口（argparse）
```

## 模块详解

### 1. `models.py` — 数据模型

定义所有数据结构，使用 Pydantic 做校验。

| 类 | 说明 |
|---|---|
| `SplitStrategy` | 枚举：`PATTERN` / `LLM` / `AUTO` |
| `Chapter` | 章节数据：`index`, `title`, `level`, `content`, `start_pos`, `end_pos`, `metadata` |
| `PatternConfig` | 模式配置：`name`, `regex`, `level`, `description` |
| `LLMConfig` | LLM 配置：`model`, `api_key`, `base_url`, `max_preview_chars`, `temperature`, `max_tokens` |
| `ChunkerConfig` | Chunker 总配置：`strategy`, `patterns`, `llm`, `min_chapter_length`, `max_preview_pages` |
| `SplitResult` | 分割结果：`chapters`, `strategy_used`, `pattern_used`, `total_chars` |

**关键字段：**
- `Chapter.level`：1=章，2=节，3=小节。outline 和 pattern 都会填充此字段。
- `Chapter.metadata`：记录分割方式，如 `{"method": "pdf_outline"}` 或 `{"pattern": "chapter_cn_num"}`。

### 2. `parser.py` — PDF 解析器

```python
class PDFParser:
    def load(file_path) -> PDFParser    # 加载 PDF，提取文本 + outline
    @property text -> str               # 完整文本（\n 连接各页）
    @property pages -> list[str]        # 每页文本列表
    @property outlines -> list[dict]    # 书签列表 [{level, title, page_index}]
    def get_preview(max_chars) -> str   # 截断预览（用于 LLM）
    def get_pages_preview(max_pages) -> str  # 前 N 页带分页标记
```

**Outline 提取（重点）：**

PDF 内置书签的解析是本项目最近新增的核心能力。`pdfplumber` 的 `get_outlines()` 返回 `(level, title, dest, a, se)`，但 `dest` 并不直接是页码，而是一个 `PDFObjRef` 引用。需要解析为页面索引。

**页面映射的三级 fallback：**

```
dest / a → resolve1() → page dict
    │
    ├─→ 方式1：page dict 的 Contents objid 匹配
    │         （大多数国产 PDF 有效）
    │
    ├─→ 方式2：Action/D 间接引用
    │         （陆金所年报等港股 PDF 用此方式，dest=None 但 a=GoTo）
    │
    └─→ 方式3：page fingerprint（MediaBox + Resources 键比对）
              （上述两种方式都失败时的兜底）
```

实现方法：
- `_build_page_fingerprints(pdf)`：建立每页的 `(MediaBox, Resources_id)` 指纹
- `_build_page_objid_map(pdf)`：建立 `Contents_objid → page_index` 映射
- `_resolve_dest_page(dest, a)`：三级解析逻辑
- `_resources_match(res1, res2)`：轻量级 Resources 比对（比较 dict keys）

### 3. `patterns.py` — 模式匹配引擎

```python
# 10 个预设模式
DEFAULT_PATTERNS = [
    PatternConfig(name="chapter_cn_num",   regex=r"^\s*第[一二...]+章...", level=1),
    PatternConfig(name="chapter_arabic",   regex=r"^\s*第\s*\d+\s*章...",  level=1),
    PatternConfig(name="section_cn_num",   regex=r"^\s*第[一二...]+节...", level=2),
    PatternConfig(name="section_arabic",   regex=r"^\s*第\s*\d+\s*节...",  level=2),
    PatternConfig(name="chapter_dot",      regex=r"^\s*(?:\d+)[\.．]\s+...", level=1),
    PatternConfig(name="subsection_dot",   regex=r"^\s*(?:\d+\.\d+)...",    level=2),
    PatternConfig(name="chapter_cn_dun",   regex=r"^\s*[一二...]+[、\.．]...", level=1),
    PatternConfig(name="section_cn_paren", regex=r"^\s*（[一二...]+）...",   level=2),
    PatternConfig(name="part_roman",       regex=r"(?i)^\s*Part\s+[IVX]+...", level=1),
    PatternConfig(name="chapter_en",       regex=r"(?i)^\s*Chapter\s+\d+...", level=1),
]
```

**关键类：**

```python
class PatternMatcher:
    def find_matches(text, pattern_names=None) -> Iterator[(start, end, title, level, name)]
    def test_pattern(text, pattern_name) -> list[dict]      # 测试单个模式
    def get_best_pattern(text) -> Optional[str]             # 自动选择最佳模式
```

**匹配过滤（`find_matches` 内部调用 `_iter_filtered_matches`）：**

1. **目录行过滤**：匹配所在行包含 `... 2` / `··· 2` 等连续点号+页码格式 → 跳过
2. **中文检测**：标题不含中文字符 → 跳过
3. **长度过滤**：标题 < 2 字符 → 跳过
4. **中文数量过滤**：中文字符 < 2 个 → 跳过
5. **中文比例过滤**：中文字符 / 总长度 < 0.3 → 跳过（过滤表格数据行）

**最佳模式选择（`get_best_pattern`）：**

1. 对每个模式执行 `test_pattern()`，过滤掉匹配数 < `min_matches` 的
2. **实际分割验证**：用 `split_by_pattern()` 真正分割，过滤掉：
   - 章节数 < 2 的
   - 章节数 > `max_chapters`（默认 20）的 → 过于碎片化
   - 平均章节长度 < `min_avg_length`（默认 50）的 → 可能是表格/目录
3. **得分计算**：`base_score = 匹配数 × min(平均标题长度/10, 5)`
4. **层级权重**：level=1 的 pattern 得分 ×1.5，level=2 ×1.0
5. **显式章节优先**：`第X章`、`第X节` 等带"第"前缀的模式优先

**分层分割（`chunker.py` 中 `_split_by_pattern` 调用）：**

```
文本 → 最佳模式（如 chapter_cn_num, level=1）→ 顶层章节
    → 每个顶层章节内部 → 其他所有模式 → 次级章节
    → 合并、排序、重新编号
```

`split_by_pattern(text, matcher, pattern_names, min_length)`：
- 收集所有匹配点 → 按位置排序 → 两两之间切分 → 过滤过短章节

### 4. `chunker.py` — 主调度器

```python
class PDFChunker:
    def __init__(self, config=None)
    def chunk(file_path, strategy=None) -> SplitResult
    def test_patterns(file_path) -> dict          # CLI 测试用
    def add_pattern(pattern) -> None              # 添加自定义模式

    # 内部方法
    def _split_by_outline(text) -> list[Chapter]
    def _split_by_pattern(text) -> list[Chapter]
    def _split_by_llm(text) -> list[Chapter]
    def _split_auto(text) -> (list[Chapter], str)
```

**`chunk()` 的执行流程：**

```
chunk(file_path, strategy)
    │
    ├─→ parser.load(file_path)          # 提取文本 + outline
    │
    ├─→ _split_by_outline(text)         # 【无条件优先尝试】
    │   ├─ 过滤 page_index=None 的书签
    │   ├─ 按 page_index 排序
    │   ├─ 同一 page_index 去重（保留 level 最小）
    │   ├─ 按 page 切分文本
    │   └─ 过滤过短章节 (< min_chapter_length)
    │   → 成功则返回，pattern_used="pdf_outline"
    │
    ├─→ strategy == PATTERN?
    │   └─→ _split_by_pattern(text)
    │
    ├─→ strategy == LLM?
    │   └─→ _split_by_llm(text)
    │
    └─→ strategy == AUTO?
        └─→ _split_auto(text)
            ├─→ _split_by_pattern()     # 先 pattern
            └─→ _split_by_llm()         # 失败则 LLM
```

**注意：** Outline 在 `chunk()` 中是**无条件优先**的，即使用户指定了 `PATTERN` 或 `LLM` 策略，只要有有效的内置书签，就会使用 outline。这是因为 outline 是 PDF 作者明确标注的章节结构，比任何启发式方法都准确。

### 5. `llm_analyzer.py` — LLM 分析器

```python
class LLMAnalyzer:
    def analyze_structure(preview_text) -> dict     # 分析结构，返回 {pattern, level, confidence}
    def generate_splitter_code(preview_text) -> str # 生成 Python 分割函数
    def split_with_pattern(text, pattern_result) -> list[Chapter]
    def split_with_generated_code(full_text, preview_text) -> list[Chapter]
```

**延迟初始化：** OpenAI client 不在 `__init__` 中创建，而在首次调用 `_call_llm()` 时通过 `@property client` 延迟初始化。这样没有 `OPENAI_API_KEY` 时也能正常导入和使用其他功能。

**两种 LLM 分割方式：**

1. **正则模式方式**：
   - LLM 分析预览文本，返回正则表达式 + 层级
   - 用该正则直接分割全文
   - 要求 `confidence >= 0.7`

2. **代码生成方式**（fallback）：
   - LLM 生成 `split_chapters(text) -> list[tuple[title, content]]` 函数
   - `exec()` 执行生成的代码
   - 将结果包装为 `Chapter` 列表

### 6. `cli.py` — 命令行接口

入口：`pdf-sword`

```bash
pdf-sword split input.pdf -o output.json          # 分割
pdf-sword split input.pdf --strategy llm           # 强制 LLM
pdf-sword test input.pdf                           # 测试模式匹配
```

## 数据流示例

以陆金所控股年报（262页，16个书签）为例：

```
input.pdf
    │
    ▼
PDFParser.load()
    ├─→ pdfplumber 提取 262 页文本 → pages[]
    ├─→ pdf.doc.get_outlines() → 16 个书签
    │   └─→ _resolve_dest_page() → 14 个成功映射到 page_index
    │       （封面/封底 dest=None 被过滤）
    │
    ▼
PDFChunker._split_by_outline()
    ├─→ 过滤 page_index=None → 14 个有效
    ├─→ 按 page_index 排序
    ├─→ 去重（无重复 page）
    ├─→ 按 page 切分文本
    │   如：page=4 → page=35 之间的文本 = "管理層討論及分析" 章节
    └─→ 过滤 <100 字符 → 14 个章节全部保留
    │
    ▼
SplitResult
    chapters=[14 个 Chapter 对象]
    strategy_used=PATTERN
    pattern_used="pdf_outline"
```

## 测试

```bash
pytest tests/test_patterns.py -v    # 11 个单元测试
```

测试覆盖：
- 各预设模式的正则匹配
- `split_by_pattern` 基本分割、内容保留、长度过滤
- `get_best_pattern` 自动选择、无匹配回退
- 自定义模式添加

**测试数据：** `tests/` 目录下有 4 个真实 PDF：
- `1225275482.pdf` — 陆金所控股 2025年报（港股），262页，16书签
- `1225284028.pdf` — 先河环保 2025年报（A股），170页，422书签
- `1225286814.pdf` — 伟测科技 可转债预案，31页，81书签
- `1225287608.pdf` — 信息发展 董事会决议，2页，3书签

## 已知问题与注意事项

1. **Outline 无条件优先**：即使指定 `--strategy pattern`，只要有有效 outline 就会用 outline。如需严格按策略执行，需修改 `chunk()` 逻辑。

2. **陆金所年报的特殊处理**：其 outline 的 `dest=None`，但通过 `A` (Action) → `D` (Destination) 间接引用页面。这是 `_resolve_dest_page` 中 `elif a is not None` 分支处理的情况。

3. **同一页多个 outline**：去重时只保留 level 最小的一个。对于 2 页的公告类文档，可能导致多个标题的内容被合并到一个章节中。

4. **Pattern 的 `chapter_cn_dun` 误匹配**：`一、二、三...` 模式可能匹配到列表项（如"发行人声明"下的声明列表）。`is_heading_quality()` 的过滤对此帮助有限。目前未完全解决。

5. **LLM 未测试**：没有 `OPENAI_API_KEY`，LLM 分割路径未实际测试。但延迟初始化确保无 Key 时不会崩溃。

6. **短文本自动放宽阈值**：`get_best_pattern` 中 `effective_min_length = min(100, max(5, len(text)//50))`，短文本（如 2 页公告）会降低匹配门槛。
