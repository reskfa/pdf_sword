"""
LLM 智能分析模块
"""

from __future__ import annotations

import json
import logging
import re
from typing import Any, Dict, Optional, Union

import tiktoken
from openai import AsyncOpenAI, OpenAI

from .models import Chapter, LLMConfig

logger = logging.getLogger(__name__)

SYSTEM_PROMPT = """你是一个 PDF 文档分析专家。你的任务是分析文档的章节结构，找出章节标题的匹配模式。

请分析用户提供的文档片段，完成以下任务：

1. **识别章节模式**：找出文档中章节标题的规律（如"第一章"、"第1节"、"1. "等）
2. **编写正则表达式**：编写一个 Python 正则表达式来匹配这些章节标题
3. **返回 JSON 格式**：严格按以下格式返回结果

返回格式：
```json
{
    "pattern": "正则表达式字符串（Python re 格式，多行模式）",
    "level": 1,
    "description": "模式描述，如：第X章（中文数字）",
    "examples": ["第一章", "第二章"],
    "confidence": 0.95
}
```

注意事项：
- 正则表达式应该使用 re.MULTILINE 模式
- pattern 只需匹配标题行，不需要捕获正文
- level 表示章节层级：1=章，2=节，3=小节
- confidence 表示你对模式的信心（0-1）
- 如果没有明显章节结构，confidence 设为 0
"""

GENERATE_SPLITTER_PROMPT = """你是一个 Python 代码生成专家。根据文档的章节结构，"
"编写一个函数来分割文本。\n\n"
"请分析用户提供的文档片段，生成一个 Python 函数 `split_chapters(text)`，"
"该函数接收完整文本，返回章节列表。

函数要求：
1. 准确识别所有章节标题
2. 返回 list[tuple[title, content]] 格式
3. 处理边缘情况（如引言、附录等）
4. 添加适当的注释

返回格式（必须是可执行的 Python 代码）：
```python
def split_chapters(text: str) -> list[tuple[str, str]]:
    \"\"\"
    将文本按章节分割

    Args:
        text: 完整文本

    Returns:
        [(章节标题, 章节内容), ...]
    \"\"\"
    import re

    chapters = []
    # 你的代码...

    return chapters
```

只返回函数代码，不要有其他说明。
"""


class LLMAnalyzer:
    """LLM 分析器"""

    def __init__(self, config: Optional[LLMConfig] = None):
        self.config = config or LLMConfig()
        self._client: Optional[OpenAI] = None
        self._async_client: Optional[AsyncOpenAI] = None
        self._tokenizer = tiktoken.encoding_for_model("gpt-4")

    @property
    def client(self) -> OpenAI:
        if self._client is None:
            self._client = OpenAI(
                api_key=self.config.api_key,
                base_url=self.config.base_url,
            )
        return self._client

    @property
    def async_client(self) -> AsyncOpenAI:
        if self._async_client is None:
            self._async_client = AsyncOpenAI(
                api_key=self.config.api_key,
                base_url=self.config.base_url,
            )
        return self._async_client

    def _count_tokens(self, text: str) -> int:
        """计算 token 数量"""
        return len(self._tokenizer.encode(text))

    def _call_llm(
        self,
        prompt: str,
        system_prompt: str = SYSTEM_PROMPT,
        expect_json: bool = True,
    ) -> Union[Dict[str, Any], str]:
        """调用 LLM"""
        logger.info(f"调用 LLM (model={self.config.model}, tokens={self._count_tokens(prompt)})")

        messages = [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": prompt},
        ]

        try:
            response = self.client.chat.completions.create(
                model=self.config.model,
                messages=messages,  # type: ignore[arg-type]
                temperature=self.config.temperature,
                max_tokens=self.config.max_tokens,
            )
            content: Optional[str] = response.choices[0].message.content
            if content is None:
                raise ValueError("LLM 返回空内容")

            if expect_json:
                result: Union[Dict[str, Any], str] = self._extract_json(content)
                return result
            return content

        except Exception as e:
            logger.error(f"LLM 调用失败: {e}")
            raise

    def _extract_json(self, text: Optional[str]) -> Dict[str, Any]:
        """从文本中提取 JSON"""
        if text is None:
            return {"raw": "", "error": "empty_content"}

        # 尝试直接解析
        try:
            result: Dict[str, Any] = json.loads(text)
            return result
        except json.JSONDecodeError:
            pass

        # 尝试提取代码块
        patterns = [
            r"```json\s*([\s\S]*?)```",
            r"```\s*([\s\S]*?)```",
        ]

        for pattern in patterns:
            matches = re.findall(pattern, text)
            for match in matches:
                try:
                    result = json.loads(match.strip())
                    return result
                except json.JSONDecodeError:
                    continue

        logger.warning("无法提取 JSON，返回原始文本")
        return {"raw": text, "error": "json_parse_failed"}

    def analyze_structure(self, preview_text: str) -> dict[str, Any]:
        """
        分析文档结构，返回章节模式

        Args:
            preview_text: 文档预览文本

        Returns:
            包含 pattern、level、description、confidence 的字典
        """
        prompt = f"""请分析以下文档片段的章节结构：

--- 文档开始 ---
{preview_text}
--- 文档结束 ---

请按系统指令返回 JSON 格式的分析结果。"""

        raw_result = self._call_llm(prompt)
        # 确保返回的是 dict
        result: Dict[str, Any]
        if isinstance(raw_result, dict):
            result = raw_result
        else:
            result = {"raw": raw_result, "error": "not_a_dict"}

        logger.info(
            f"LLM 分析结果: {result.get('description', 'N/A')} "
            f"(confidence={result.get('confidence', 0)})"
        )

        return result

    def generate_splitter_code(self, preview_text: str) -> str:
        """
        生成章节分割代码

        Args:
            preview_text: 文档预览文本

        Returns:
            Python 代码字符串
        """
        prompt = f"""请根据以下文档片段，生成章节分割函数：

--- 文档开始 ---
{preview_text}
--- 文档结束 ---

请按系统指令返回 Python 函数代码。"""

        raw_code = self._call_llm(
            prompt,
            system_prompt=GENERATE_SPLITTER_PROMPT,
            expect_json=False,
        )

        # 确保返回的是字符串
        if isinstance(raw_code, dict):
            code = str(raw_code)
        else:
            code = raw_code

        # 提取代码块
        if "```python" in code:
            code = code.split("```python")[1].split("```")[0].strip()
        elif "```" in code:
            code = code.split("```")[1].split("```")[0].strip()

        return code

    def split_with_generated_code(
        self,
        full_text: str,
        preview_text: Optional[str] = None,
    ) -> list[Chapter]:
        """
        使用 LLM 生成的代码分割章节

        Args:
            full_text: 完整文本
            preview_text: 预览文本（None 则使用完整文本的前缀）

        Returns:
            章节列表
        """
        preview = preview_text or full_text[: self.config.max_preview_chars]

        # 生成代码
        code = self.generate_splitter_code(preview)
        logger.info(f"生成的分割代码:\n{code[:500]}...")

        # 执行代码
        local_ns: Dict[str, Any] = {}
        try:
            exec(code, local_ns)
            split_chapters = local_ns.get("split_chapters")

            if not callable(split_chapters):
                raise ValueError("生成的代码中没有找到 split_chapters 函数")

            raw_chapters = split_chapters(full_text)

            chapters = []
            for i, (title, content) in enumerate(raw_chapters, 1):
                # 查找位置
                start_pos = full_text.find(content)
                if start_pos == -1:
                    start_pos = 0

                chapter = Chapter(
                    index=i,
                    title=title,
                    level=1,  # LLM 生成代码时默认为 1
                    content=content,
                    start_pos=start_pos,
                    end_pos=start_pos + len(content),
                    metadata={"method": "llm_generated_code"},
                )
                chapters.append(chapter)

            logger.info(f"LLM 代码分割完成: {len(chapters)} 个章节")
            return chapters

        except Exception as e:
            logger.error(f"执行生成的代码失败: {e}")
            raise

    def split_with_pattern(
        self,
        text: str,
        pattern_result: Dict[str, Any],
    ) -> list[Chapter]:
        """
        使用 LLM 分析出的正则模式分割章节

        Args:
            text: 完整文本
            pattern_result: analyze_structure 的结果

        Returns:
            章节列表
        """
        pattern = pattern_result.get("pattern", "")
        level = pattern_result.get("level", 1)

        if not pattern:
            raise ValueError("LLM 未返回有效的正则模式")

        try:
            regex = re.compile(pattern, re.MULTILINE)
        except re.error as e:
            raise ValueError(f"LLM 返回的正则表达式无效: {e}")

        matches = list(regex.finditer(text))
        if len(matches) < 2:
            raise ValueError(f"使用 LLM 模式只找到 {len(matches)} 个匹配点")

        chapters = []
        for i, match in enumerate(matches):
            title = match.group(1).strip() if match.groups() else match.group(0).strip()
            start_pos = match.start()

            if i + 1 < len(matches):
                end_pos = matches[i + 1].start()
            else:
                end_pos = len(text)

            content = text[start_pos:end_pos].strip()

            chapter = Chapter(
                index=i + 1,
                title=title,
                level=level,
                content=content,
                start_pos=start_pos,
                end_pos=end_pos,
                metadata={
                    "method": "llm_pattern",
                    "pattern": pattern,
                },
            )
            chapters.append(chapter)

        logger.info(f"LLM 模式分割完成: {len(chapters)} 个章节")
        return chapters
