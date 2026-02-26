"""
预设章节模式定义
"""

import logging
import re
from typing import Iterator

from .models import Chapter, PatternConfig

logger = logging.getLogger(__name__)


# 预设章节模式（适用于中文金融/法律文档）
DEFAULT_PATTERNS: list[PatternConfig] = [
    # 第一章、第二章...
    PatternConfig(
        name="chapter_cn_num",
        regex=r"第[一二三四五六七八九十百千万]+章[\s\.、]*([^\n]*)",
        level=1,
        description="中文数字章节：第一章、第二章...",
    ),
    # 第1章、第2章...
    PatternConfig(
        name="chapter_arabic",
        regex=r"第\s*\d+\s*章[\s\.、:：]*([^\n]*)",
        level=1,
        description="阿拉伯数字章节：第1章、第2章...",
    ),
    # 第一节、第二节...
    PatternConfig(
        name="section_cn_num",
        regex=r"第[一二三四五六七八九十]+节[\s\.、]*([^\n]*)",
        level=2,
        description="中文数字节：第一节、第二节...",
    ),
    # 第1节、第2节...
    PatternConfig(
        name="section_arabic",
        regex=r"第\s*\d+\s*节[\s\.、:：]*([^\n]*)",
        level=2,
        description="阿拉伯数字节：第1节、第2节...",
    ),
    # 1. 、2. （章节）
    PatternConfig(
        name="chapter_dot",
        regex=r"^\s*(\d+)[\.．]\s+([^\n]+)",
        level=1,
        description="数字点号：1. 、2. ...",
    ),
    # 1.1 、1.2 （小节）
    PatternConfig(
        name="subsection_dot",
        regex=r"^\s*(\d+\.\d+)[\.．]?\s+([^\n]+)",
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
        regex=r"(?i)Part\s+[IVX]+[\.\s:]*([^\n]*)",
        level=1,
        description="英文 Part：Part I、Part II...",
    ),
    # Chapter 1, Chapter 2...
    PatternConfig(
        name="chapter_en",
        regex=r"(?i)Chapter\s+\d+[\.\s:]*([^\n]*)",
        level=1,
        description="英文 Chapter：Chapter 1、Chapter 2...",
    ),
]


class PatternMatcher:
    """模式匹配器"""
    
    def __init__(self, patterns: list[PatternConfig] | None = None):
        self.patterns = patterns or DEFAULT_PATTERNS
        self._compiled: dict[str, re.Pattern] = {}
        self._compile_patterns()
    
    def _compile_patterns(self) -> None:
        """编译正则表达式"""
        for p in self.patterns:
            try:
                self._compiled[p.name] = re.compile(p.regex, re.MULTILINE)
            except re.error as e:
                logger.warning(f"模式编译失败 {p.name}: {e}")
    
    def find_matches(
        self, 
        text: str, 
        pattern_names: list[str] | None = None
    ) -> Iterator[tuple[int, int, str, int, str]]:
        """
        查找所有匹配的章节
        
        Returns:
            迭代器，返回 (start, end, title, level, pattern_name)
        """
        patterns_to_use = pattern_names or list(self._compiled.keys())
        
        for name in patterns_to_use:
            if name not in self._compiled:
                continue
            
            regex = self._compiled[name]
            pattern_config = next((p for p in self.patterns if p.name == name), None)
            level = pattern_config.level if pattern_config else 1
            
            for match in regex.finditer(text):
                # 提取标题
                if match.groups():
                    title = match.group(1).strip()
                else:
                    title = match.group(0).strip()
                
                yield match.start(), match.end(), title, level, name
    
    def test_pattern(self, text: str, pattern_name: str) -> list[dict]:
        """
        测试某个模式在文本中的匹配情况
        
        Returns:
            匹配结果列表
        """
        if pattern_name not in self._compiled:
            return []
        
        regex = self._compiled[pattern_name]
        matches = []
        
        for match in regex.finditer(text):
            matches.append({
                "text": match.group(0),
                "title": match.group(1).strip() if match.groups() else match.group(0),
                "position": match.start(),
            })
        
        return matches
    
    def get_best_pattern(
        self, 
        text: str, 
        min_matches: int = 3
    ) -> str | None:
        """
        自动选择最佳匹配模式
        
        Args:
            text: 文本内容
            min_matches: 最少匹配次数阈值
            
        Returns:
            最佳模式名称，若无则返回 None
        """
        scores = []
        
        for name in self._compiled:
            matches = list(self.test_pattern(text, name))
            if len(matches) >= min_matches:
                # 计算得分：匹配数量 * 平均标题长度因子
                avg_title_len = sum(len(m["title"]) for m in matches) / len(matches)
                score = len(matches) * min(avg_title_len / 10, 5)  # 标题长度因子上限为 5
                scores.append((name, score, len(matches)))
                logger.debug(f"模式 {name}: {len(matches)} 匹配, 得分 {score:.2f}")
        
        if not scores:
            return None
        
        # 按得分排序
        scores.sort(key=lambda x: x[1], reverse=True)
        best = scores[0]
        logger.info(f"最佳匹配模式: {best[0]} ({best[2]} 个匹配, 得分 {best[1]:.2f})")
        
        return best[0]


def split_by_pattern(
    text: str, 
    matcher: PatternMatcher,
    pattern_names: list[str] | None = None,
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
    
    chapters = []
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
