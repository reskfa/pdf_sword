"""
PDF Sword - 智能 PDF 章节分解工具

将 PDF 文档按章节拆分为结构化数据，支持预设模式匹配和 LLM 智能分析。
"""

from .chunker import PDFChunker
from .models import Chapter, SplitStrategy
from .parser import PDFParser
from .cninfo_spider import fetch_announcements, fetch_announcements_multi, Announcement
from .announcement_filter import filter_announcements, FilterResult

__version__ = "0.1.0"
__all__ = [
    "PDFChunker",
    "Chapter",
    "SplitStrategy",
    "PDFParser",
    "fetch_announcements",
    "fetch_announcements_multi",
    "Announcement",
    "filter_announcements",
    "FilterResult",
]
