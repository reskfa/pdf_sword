"""
预设章节模式定义
"""

from __future__ import annotations

import logging
import re
from typing import Any, Dict, Iterator, Optional

from .models import Chapter, PatternConfig

logger = logging.getLogger(__name__)


# 预设章节模式（适用于中文金融/法律文档）
DEFAULT_PATTERNS: list[PatternConfig] = [
    # 第一章、第二章...
    PatternConfig(
        name="chapter_cn_num",
        regex=r"^\s*第[一二三四五六七八九十百千万]+章[\s\.、]+([^\n]*)",
        level=1,
        description="中文数字章节：第一章、第二章...",
    ),
    # 第1章、第2章...
    PatternConfig(
        name="chapter_arabic",
        regex=r"^\s*第\s*\d+\s*章[\s\.、:：]*([^\n]*)",
        level=1,
        description="阿拉伯数字章节：第1章、第2章...",
    ),
    # 第一节、第二节...
    PatternConfig(
        name="section_cn_num",
        regex=r"^\s*第[一二三四五六七八九十]+节[\s\.、]*([^\n]*)",
        level=2,
        description="中文数字节：第一节、第二节...",
    ),
    # 第1节、第2节...
    PatternConfig(
        name="section_arabic",
        regex=r"^\s*第\s*\d+\s*节[\s\.、:：]*([^\n]*)",
        level=2,
        description="阿拉伯数字节：第1节、第2节...",
    ),
    # 1. 、2. （章节）
    PatternConfig(
        name="chapter_dot",
        regex=r"^\s*(?:\d+)[\.．]\s+([^\n]+)",
        level=1,
        description="数字点号：1. 、2. ...",
    ),
    # 1.1 、1.2 （小节）
    PatternConfig(
        name="subsection_dot",
        regex=r"^\s*(?:\d+\.\d+)[\.．]?\s+([^\n]+)",
        level=2,
        description="多级数字：1.1 、1.2 ...",
    ),
    # 一、二、三...
    PatternConfig(
        name="chapter_cn_dun",
        regex=r"^\s*[一二三四五六七八九十百千万]+[、\.．]\s*([^\n]+)",
        level=1,
        description="中文顿号：一、二、三...",
    ),
    # （一）、（二）...
    PatternConfig(
        name="section_cn_paren",
        regex=r"^\s*（[一二三四五六七八九十]+）[、\.．]?\s*([^\n]*)",
        level=2,
        description="中文括号：（一）、（二）...",
    ),
    # Part I, Part II...
    PatternConfig(
        name="part_roman",
        regex=r"(?i)^\s*Part\s+[IVX]+[\.\s:]*([^\n]*)",
        level=1,
        description="英文 Part：Part I、Part II...",
    ),
    # Chapter 1, Chapter 2...
    PatternConfig(
        name="chapter_en",
        regex=r"(?i)^\s*Chapter\s+\d+[\.\s:]*([^\n]*)",
        level=1,
        description="英文 Chapter：Chapter 1、Chapter 2...",
    ),
]


# 目录行检测正则（行中包含连续点号/分隔符且以页码数字结尾）
_TOC_RE = re.compile(r"[\.·‥…．。]{3,}\s*\d+\s*$")


class PatternMatcher:
    """模式匹配器"""

    def __init__(self, patterns: Optional[list[PatternConfig]] = None):
        self.patterns = patterns or DEFAULT_PATTERNS
        self._compiled: Dict[str, re.Pattern[str]] = {}
        self._compile_patterns()

    def _compile_patterns(self) -> None:
        """编译正则表达式"""
        for p in self.patterns:
            try:
                self._compiled[p.name] = re.compile(p.regex, re.MULTILINE)
            except re.error as e:
                logger.warning(f"模式编译失败 {p.name}: {e}")

    @staticmethod
    def _is_toc_line(text: str, match_start: int, match_end: int) -> bool:
        """判断匹配所在行是否为目录行"""
        line_start = text.rfind("\n", 0, match_start) + 1
        line_end = text.find("\n", match_start)
        if line_end == -1:
            line_end = len(text)
        line = text[line_start:line_end]
        return bool(_TOC_RE.search(line))

    @staticmethod
    def _has_chinese(text: str) -> bool:
        """判断是否包含中文字符"""
        return bool(re.search(r"[\u4e00-\u9fff]", text))

    @staticmethod
    def _count_chinese(text: str) -> int:
        """统计中文字符数量"""
        return len(re.findall(r"[\u4e00-\u9fff]", text))

    def _iter_filtered_matches(
        self,
        text: str,
        pattern_names: Optional[list[str]] = None,
        filter_toc: bool = True,
        require_chinese: bool = True,
    ) -> Iterator[tuple[int, int, str, int, str]]:
        """遍历过滤后的匹配"""
        patterns_to_use = pattern_names or list(self._compiled.keys())

        for name in patterns_to_use:
            if name not in self._compiled:
                continue

            regex = self._compiled[name]
            pattern_config = next((p for p in self.patterns if p.name == name), None)
            level = pattern_config.level if pattern_config else 1

            for match in regex.finditer(text):
                if match.groups():
                    title = match.group(1).strip()
                else:
                    title = match.group(0).strip()

                if not title:
                    continue

                if filter_toc and self._is_toc_line(text, match.start(), match.end()):
                    continue

                if require_chinese and not self._has_chinese(title):
                    continue

                # 过滤过短的标题（1 字符的标题几乎不可能是真正的章节标题）
                if len(title) < 2:
                    continue

                # 过滤中文字符过少的标题（如 "9.26 结 8.41" 中只有 1 个中文）
                if self._count_chinese(title) < 2:
                    continue

                # 过滤中文比例过低的标题（如表格数据行）
                chinese_ratio = self._count_chinese(title) / len(title)
                if chinese_ratio < 0.3:
                    continue

                yield match.start(), match.end(), title, level, name

    def find_matches(
        self,
        text: str,
        pattern_names: Optional[list[str]] = None,
        filter_toc: bool = True,
        require_chinese: bool = True,
    ) -> Iterator[tuple[int, int, str, int, str]]:
        """
        查找所有匹配的章节

        Returns:
            迭代器，返回 (start, end, title, level, pattern_name)
        """
        yield from self._iter_filtered_matches(
            text, pattern_names, filter_toc=filter_toc, require_chinese=require_chinese
        )

    def test_pattern(
        self,
        text: str,
        pattern_name: str,
        filter_toc: bool = True,
        require_chinese: bool = True,
    ) -> list[Dict[str, Any]]:
        """
        测试某个模式在文本中的匹配情况

        Returns:
            匹配结果列表
        """
        if pattern_name not in self._compiled:
            return []

        matches = []
        for start, end, title, level, name in self._iter_filtered_matches(
            text, [pattern_name], filter_toc=filter_toc, require_chinese=require_chinese
        ):
            matches.append(
                {
                    "text": text[start:end],
                    "title": title,
                    "position": start,
                }
            )

        return matches

    def get_best_pattern(
        self,
        text: str,
        min_matches: int = 3,
        filter_toc: bool = True,
        require_chinese: bool = True,
        max_chapters: int = 20,
        min_avg_length: int = 50,
    ) -> Optional[str]:
        """
        自动选择最佳匹配模式

        策略：
        1. 先过滤掉匹配数不足的模式
        2. 对每个模式尝试实际分割，过滤掉产生过多碎片或章节过短的模式
        3. 综合匹配数量、标题长度、章节层级计算得分，优先选择宏观结构

        Args:
            text: 文本内容
            min_matches: 最少匹配次数阈值
            max_chapters: 最大可接受章节数，超过则认为碎片化
            min_avg_length: 最小平均章节长度

        Returns:
            最佳模式名称，若无则返回 None
        """
        candidates = []

        for name in self._compiled:
            matches = self.test_pattern(text, name, filter_toc=filter_toc, require_chinese=require_chinese)
            if len(matches) < min_matches:
                continue

            # 尝试实际分割，检查碎片化程度
            # 对短文本放宽 min_length 限制
            effective_min_length = min(100, max(5, len(text) // 50))
            chapters = split_by_pattern(text, self, [name], min_length=effective_min_length)
            if len(chapters) < 2:
                continue
            if len(chapters) > max_chapters:
                logger.debug(f"模式 {name}: 分割出 {len(chapters)} 个章节，过于碎片化，跳过")
                continue

            avg_len = sum(len(ch.content) for ch in chapters) / len(chapters)
            effective_min_avg = min(min_avg_length, max(5, len(text) // 20))
            if avg_len < effective_min_avg:
                logger.debug(f"模式 {name}: 平均章节长度 {avg_len:.0f} 过短，跳过")
                continue

            # 计算得分
            avg_title_len = sum(len(m["title"]) for m in matches) / len(matches)
            base_score = len(matches) * min(avg_title_len / 10, 5)

            # 层级权重：越宏观（level 越小）的 pattern 越有优势
            pattern_config = next((p for p in self.patterns if p.name == name), None)
            level = pattern_config.level if pattern_config else 1
            level_bonus = {1: 1.5, 2: 1.0, 3: 0.8}.get(level, 0.7)

            score = base_score * level_bonus
            candidates.append((name, score, len(matches), len(chapters), avg_len, level))
            logger.debug(
                f"模式 {name}: {len(matches)} 匹配, {len(chapters)} 章节, "
                f"均长 {avg_len:.0f}, 得分 {score:.2f}"
            )

        if not candidates:
            return None

        # 优先选择带有"第"前缀的显式章节标记（如"第 X 章/节"）
        # 这类模式在中文金融文档中通常是顶层结构
        explicit_names = {
            "chapter_cn_num",
            "chapter_arabic",
            "section_cn_num",
            "section_arabic",
        }
        explicit_candidates = [c for c in candidates if c[0] in explicit_names]

        if explicit_candidates:
            explicit_candidates.sort(key=lambda x: x[1], reverse=True)
            best = explicit_candidates[0]
            logger.info(
                f"最佳匹配模式(显式章节): {best[0]} (level={best[5]}, {best[2]} 个匹配, "
                f"{best[3]} 章节, 均长 {best[4]:.0f}, 得分 {best[1]:.2f})"
            )
            return best[0]

        # 按得分排序
        candidates.sort(key=lambda x: x[1], reverse=True)
        best = candidates[0]
        logger.info(
            f"最佳匹配模式: {best[0]} (level={best[5]}, {best[2]} 个匹配, "
            f"{best[3]} 章节, 均长 {best[4]:.0f}, 得分 {best[1]:.2f})"
        )

        return best[0]


def split_by_pattern(
    text: str,
    matcher: PatternMatcher,
    pattern_names: Optional[list[str]] = None,
    min_length: int = 100,
) -> list[Chapter]:
    """
    使用模式分割文本

    Args:
        text: 完整文本
        matcher: 模式匹配器
        pattern_names: 指定模式（None 则使用所有）
        min_length: 最小章节长度

    Returns:
        章节列表
    """
    # 收集所有匹配点
    matches = list(matcher.find_matches(text, pattern_names))

    if len(matches) < 2:
        logger.warning(f"匹配点不足: {len(matches)} 个")
        return []

    # 按位置排序
    matches.sort(key=lambda x: x[0])

    chapters: list[Chapter] = []
    for i, (start, end, title, level, pattern_name) in enumerate(matches):
        # 确定章节内容范围
        content_start = start
        if i + 1 < len(matches):
            content_end = matches[i + 1][0]
        else:
            content_end = len(text)

        content = text[content_start:content_end].strip()

        # 过滤过短的章节
        if len(content) < min_length:
            logger.debug(f"跳过过短章节: {title} ({len(content)} 字符)")
            continue

        chapter = Chapter(
            index=len(chapters) + 1,
            title=title,
            level=level,
            content=content,
            start_pos=content_start,
            end_pos=content_end,
            metadata={"pattern": pattern_name},
        )
        chapters.append(chapter)

    logger.info(f"成功分割为 {len(chapters)} 个章节")
    return chapters
