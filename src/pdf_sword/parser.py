"""
PDF 文本提取模块
"""

import logging
from pathlib import Path

import pdfplumber

logger = logging.getLogger(__name__)


class PDFParser:
    """PDF 文本解析器"""
    
    def __init__(self):
        self._text: str | None = None
        self._pages: list[str] = []
        self._page_count: int = 0
        self._file_path: Path | None = None
    
    def load(self, file_path: str | Path) -> "PDFParser":
        """
        加载 PDF 文件
        
        Args:
            file_path: PDF 文件路径
            
        Returns:
            self
        """
        self._file_path = Path(file_path)
        if not self._file_path.exists():
            raise FileNotFoundError(f"PDF 文件不存在: {file_path}")
        
        logger.info(f"正在解析 PDF: {file_path}")
        
        self._pages = []
        with pdfplumber.open(self._file_path) as pdf:
            self._page_count = len(pdf.pages)
            for i, page in enumerate(pdf.pages):
                text = page.extract_text()
                if text:
                    self._pages.append(text)
                else:
                    logger.warning(f"第 {i+1} 页未能提取到文本")
        
        self._text = "\n".join(self._pages)
        logger.info(f"解析完成: {self._page_count} 页, {len(self._text)} 字符")
        
        return self
    
    @property
    def text(self) -> str:
        """获取完整文本"""
        if self._text is None:
            raise ValueError("请先调用 load() 加载 PDF")
        return self._text
    
    @property
    def pages(self) -> list[str]:
        """获取每页文本列表"""
        return self._pages
    
    @property
    def page_count(self) -> int:
        """获取页数"""
        return self._page_count
    
    @property
    def file_path(self) -> Path | None:
        """获取文件路径"""
        return self._file_path
    
    def get_preview(self, max_chars: int = 10000) -> str:
        """
        获取文本预览（用于 LLM 分析）
        
        Args:
            max_chars: 最大字符数
            
        Returns:
            预览文本
        """
        text = self.text
        if len(text) <= max_chars:
            return text
        
        # 尝试在段落边界截断
        truncated = text[:max_chars]
        last_newline = truncated.rfind("\n")
        if last_newline > max_chars * 0.8:
            return truncated[:last_newline]
        return truncated
    
    def get_pages_preview(self, max_pages: int = 10) -> str:
        """
        获取前几页文本预览
        
        Args:
            max_pages: 最大页数
            
        Returns:
            预览文本
        """
        pages = self._pages[:max_pages]
        return "\n\n--- Page Break ---\n\n".join(pages)
