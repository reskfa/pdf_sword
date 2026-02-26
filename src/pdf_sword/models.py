"""
数据模型定义
"""

from enum import Enum
from typing import Any

from pydantic import BaseModel, Field


class SplitStrategy(str, Enum):
    """分割策略"""
    
    PATTERN = "pattern"      # 使用预设正则模式
    LLM = "llm"              # 使用 LLM 分析
    AUTO = "auto"            # 自动选择（先尝试 pattern，失败则使用 llm）


class Chapter(BaseModel):
    """章节数据模型"""
    
    index: int = Field(description="章节序号")
    title: str = Field(description="章节标题")
    level: int = Field(default=1, description="章节层级（1=章，2=节，3=小节...）")
    content: str = Field(description="章节内容")
    start_pos: int = Field(description="在原文中的起始位置")
    end_pos: int = Field(description="在原文中的结束位置")
    metadata: dict[str, Any] = Field(default_factory=dict, description="额外元数据")
    
    def __str__(self) -> str:
        preview = self.content[:100].replace("\n", " ")
        if len(self.content) > 100:
            preview += "..."
        return f"Chapter({self.index}): {self.title} [{len(self.content)} chars] - {preview}"


class PatternConfig(BaseModel):
    """章节模式配置"""
    
    name: str = Field(description="模式名称")
    regex: str = Field(description="匹配正则表达式")
    level: int = Field(default=1, description="此模式对应的章节层级")
    description: str = Field(default="", description="模式描述")


class LLMConfig(BaseModel):
    """LLM 配置"""
    
    model: str = Field(default="gpt-4o-mini", description="使用的模型")
    api_key: str | None = Field(default=None, description="API Key")
    base_url: str | None = Field(default=None, description="API Base URL")
    max_preview_chars: int = Field(default=10000, description="预览字符数")
    temperature: float = Field(default=0.1, description="采样温度")
    max_tokens: int = Field(default=2000, description="最大生成 token 数")


class ChunkerConfig(BaseModel):
    """PDFChunker 配置"""
    
    strategy: SplitStrategy = Field(default=SplitStrategy.AUTO)
    patterns: list[PatternConfig] = Field(default_factory=list)
    llm: LLMConfig = Field(default_factory=LLMConfig)
    min_chapter_length: int = Field(default=100, description="最小章节长度")
    max_preview_pages: int = Field(default=10, description="LLM 预览最大页数")


class SplitResult(BaseModel):
    """分割结果"""
    
    chapters: list[Chapter]
    strategy_used: SplitStrategy
    pattern_used: str | None = None
    total_chars: int
    
    def to_dict(self) -> dict[str, str]:
        """转换为字典格式"""
        return {ch.title: ch.content for ch in self.chapters}
    
    def get_chapter(self, title: str) -> Chapter | None:
        """通过标题获取章节"""
        for ch in self.chapters:
            if ch.title == title or title in ch.title:
                return ch
        return None
