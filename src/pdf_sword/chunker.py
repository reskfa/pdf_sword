"""
PDF 章节分解器主模块
"""

from __future__ import annotations

import logging
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple, Union

from .llm_analyzer import LLMAnalyzer
from .models import Chapter, ChunkerConfig, PatternConfig, SplitResult, SplitStrategy
from .parser import PDFParser
from .patterns import DEFAULT_PATTERNS, PatternMatcher, split_by_pattern

logger = logging.getLogger(__name__)


class PDFChunker:
    """
    PDF 章节分解器

    智能将 PDF 文档按章节拆分为结构化数据，支持：
    - 预设正则模式匹配
    - LLM 智能分析生成模式
    - 自动选择最优策略
    """

    def __init__(self, config: Optional[ChunkerConfig] = None):
        """
        初始化 PDFChunker

        Args:
            config: 配置对象，None 则使用默认配置
        """
        self.config = config or ChunkerConfig()
        self.parser = PDFParser()
        self.pattern_matcher = PatternMatcher(self.config.patterns or DEFAULT_PATTERNS)
        self.llm_analyzer = LLMAnalyzer(self.config.llm)

    def chunk(
        self,
        file_path: Union[str, Path],
        strategy: Optional[SplitStrategy] = None,
    ) -> SplitResult:
        """
        将 PDF 分解为章节

        Args:
            file_path: PDF 文件路径
            strategy: 分割策略，None 则使用配置中的策略

        Returns:
            分割结果
        """
        strategy = strategy or self.config.strategy
        logger.info(f"开始处理 PDF: {file_path}, 策略: {strategy}")

        # 加载 PDF
        self.parser.load(file_path)
        text = self.parser.text

        # 根据策略执行分割
        if strategy == SplitStrategy.PATTERN:
            chapters = self._split_by_pattern(text)
            pattern_used = "auto_selected" if chapters else None

        elif strategy == SplitStrategy.LLM:
            chapters = self._split_by_llm(text)
            pattern_used = None

        else:  # AUTO
            chapters, pattern_used = self._split_auto(text)

        result = SplitResult(
            chapters=chapters,
            strategy_used=(
                strategy
                if strategy != SplitStrategy.AUTO
                else (SplitStrategy.PATTERN if pattern_used else SplitStrategy.LLM)
            ),
            pattern_used=pattern_used,
            total_chars=len(text),
        )

        logger.info(f"处理完成: {len(chapters)} 个章节, 总计 {len(text)} 字符")
        return result

    def _split_by_pattern(self, text: str) -> List[Chapter]:
        """使用预设模式分层分割"""
        # 先尝试自动选择最佳模式
        best_pattern = self.pattern_matcher.get_best_pattern(text)

        if best_pattern:
            best_config = next(
                (p for p in self.pattern_matcher.patterns if p.name == best_pattern), None
            )
            best_level = best_config.level if best_config else 1

            # 1. 先用最佳模式做顶层分割
            top_chapters = split_by_pattern(
                text,
                self.pattern_matcher,
                [best_pattern],
                self.config.min_chapter_length,
            )
            if not top_chapters:
                # 顶层分割失败，回退到单模式尝试
                top_chapters = []

            if top_chapters:
                # 2. 找到其他 patterns 作为次级分割候选
                # 注意：pattern 的固定 level 不一定对应文档实际层级，
                # 因此只要是非 best pattern 都可能成为次级结构。
                sub_patterns = [
                    p.name for p in self.pattern_matcher.patterns if p.name != best_pattern
                ]

                if not sub_patterns:
                    return top_chapters

                all_chapters: list[Chapter] = []
                for top_ch in top_chapters:
                    all_chapters.append(top_ch)

                    # 3. 在每个顶层章节内部，用下一级模式继续分割
                    sub_chapters = split_by_pattern(
                        top_ch.content,
                        self.pattern_matcher,
                        sub_patterns,
                        self.config.min_chapter_length,
                    )
                    for sub in sub_chapters:
                        # 修正位置为全文坐标
                        sub.start_pos = top_ch.start_pos + sub.start_pos
                        sub.end_pos = top_ch.start_pos + sub.end_pos
                        sub.level = best_level + 1
                        all_chapters.append(sub)

                # 按位置排序并重新编号
                all_chapters.sort(key=lambda x: x.start_pos)
                for i, ch in enumerate(all_chapters, 1):
                    ch.index = i

                logger.info(
                    f"分层分割完成: {len(top_chapters)} 个顶层章节, "
                    f"共 {len(all_chapters)} 个章节"
                )
                return all_chapters

        # 如果自动选择失败，尝试所有模式
        logger.info("尝试所有预设模式...")
        for pattern in self.pattern_matcher.patterns:
            chapters = split_by_pattern(
                text,
                self.pattern_matcher,
                [pattern.name],
                self.config.min_chapter_length,
            )
            if len(chapters) >= 2:
                logger.info(f"模式 {pattern.name} 成功分割出 {len(chapters)} 个章节")
                return chapters

        logger.warning("所有预设模式均未能有效分割")
        return []

    def _split_by_llm(self, text: str) -> List[Chapter]:
        """使用 LLM 分析分割"""
        preview = self.parser.get_preview(self.config.llm.max_preview_chars)

        # 先尝试获取 LLM 分析的正则模式
        try:
            analysis = self.llm_analyzer.analyze_structure(preview)
            confidence = analysis.get("confidence", 0)

            if confidence >= 0.7:
                logger.info(f"使用 LLM 分析的正则模式 (confidence={confidence})")
                chapters = self.llm_analyzer.split_with_pattern(text, analysis)
                if len(chapters) >= 2:
                    return chapters
        except Exception as e:
            logger.warning(f"LLM 正则模式分割失败: {e}")

        # 如果正则模式失败，使用生成代码方式
        logger.info("使用 LLM 生成的代码分割...")
        try:
            chapters = self.llm_analyzer.split_with_generated_code(text, preview)
            return chapters
        except Exception as e:
            logger.error(f"LLM 代码生成分割失败: {e}")
            raise

    def _split_auto(self, text: str) -> Tuple[List[Chapter], Optional[str]]:
        """自动选择策略分割"""
        logger.info("自动选择分割策略...")

        # 先尝试模式匹配
        chapters = self._split_by_pattern(text)
        if chapters:
            return chapters, "auto_selected"

        # 模式匹配失败，使用 LLM
        logger.info("预设模式未能匹配，切换到 LLM 分析...")
        chapters = self._split_by_llm(text)
        return chapters, None

    def test_patterns(self, file_path: Union[str, Path]) -> Dict[str, Dict[str, Any]]:
        """
        测试所有预设模式在 PDF 中的匹配情况

        Args:
            file_path: PDF 文件路径

        Returns:
            各模式的匹配结果
        """
        self.parser.load(file_path)
        preview = self.parser.get_preview(50000)  # 前 50000 字符用于测试

        results = {}
        for pattern in self.pattern_matcher.patterns:
            matches = self.pattern_matcher.test_pattern(preview, pattern.name)
            results[pattern.name] = {
                "description": pattern.description,
                "regex": pattern.regex,
                "count": len(matches),
                "matches": matches[:5],  # 只显示前 5 个
            }

        return results

    def add_pattern(self, pattern: PatternConfig) -> None:
        """添加自定义模式"""
        self.pattern_matcher.patterns.append(pattern)
        self.pattern_matcher._compile_patterns()
        logger.info(f"添加自定义模式: {pattern.name}")
