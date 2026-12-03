"""
PDF 文本提取模块
"""

from __future__ import annotations

import logging
from pathlib import Path
from typing import Optional

import pdfplumber

logger = logging.getLogger(__name__)


class PDFParser:
    """PDF 文本解析器"""

    def __init__(self) -> None:
        self._text: Optional[str] = None
        self._pages: list[str] = []
        self._page_count: int = 0
        self._file_path: Optional[Path] = None
        self._outlines: list[dict[str, Any]] = []
        self._page_objid_map: dict[int, int] = {}

    def _build_page_fingerprints(self, pdf) -> None:
        """建立 PDF 页面指纹（MediaBox + Resources）到页面索引的映射"""
        self._page_fingerprints: list[tuple[int, tuple]] = []
        for i, page in enumerate(pdf.pages):
            attrs = page.page_obj.attrs
            # 使用 MediaBox 和 Resources 作为页面指纹
            fingerprint = (
                tuple(attrs.get("MediaBox", [])) if attrs.get("MediaBox") else None,
                # Resources 可能很大，用 id 做指纹
                id(attrs.get("Resources")),
            )
            self._page_fingerprints.append((i, fingerprint))

    def _build_page_objid_map(self, pdf) -> None:
        """建立 PDF 页面对象的 Contents objid -> 页面索引的映射"""
        # 用 Contents 的 objid 精确匹配页面
        contents_to_page: dict[int, int] = {}
        for i, page in enumerate(pdf.pages):
            page_contents = page.page_obj.attrs.get("Contents")
            page_contents_objid = (
                page_contents.objid if hasattr(page_contents, "objid") else None
            )
            if page_contents_objid is not None:
                contents_to_page[page_contents_objid] = i

        self._page_objid_map = contents_to_page

    def _resolve_dest_page(self, dest: Any, a: Any = None) -> Optional[int]:
        """从 PDF dest 对象解析页码索引"""
        if dest is None and a is None:
            return None

        from pdfminer.pdftypes import resolve1

        try:
            # 有些 outline 的 dest 为 None，但 A (Action) 中有 D (Destination)
            resolved = None
            if dest is not None:
                resolved = resolve1(dest)
            elif a is not None:
                resolved_a = resolve1(a)
                if isinstance(resolved_a, dict):
                    d = resolved_a.get("D")
                    if d is not None:
                        resolved = resolve1(d)

            if resolved is None:
                return None

            if isinstance(resolved, list) and len(resolved) > 0:
                first = resolve1(resolved[0])
                # resolved page dict -> get its Contents objid
                if isinstance(first, dict):
                    contents = first.get("Contents")
                    contents_objid = contents.objid if hasattr(contents, "objid") else None
                    if contents_objid is not None and contents_objid in self._page_objid_map:
                        return self._page_objid_map[contents_objid]
                    # Fallback: match by page fingerprint (MediaBox + Resources)
                    first_mediabox = tuple(first.get("MediaBox", [])) if first.get("MediaBox") else None
                    for i, fingerprint in self._page_fingerprints:
                        fp_mediabox, _ = fingerprint
                        if fp_mediabox == first_mediabox:
                            # Also check Resources match by comparing key structure
                            page_attrs = pdf.pages[i].page_obj.attrs
                            page_res = page_attrs.get("Resources")
                            first_res = first.get("Resources")
                            if self._resources_match(page_res, first_res):
                                return i
                elif hasattr(first, "objid") and first.objid in self._page_objid_map:
                    return self._page_objid_map[first.objid]
            elif hasattr(resolved, "objid") and resolved.objid in self._page_objid_map:
                return self._page_objid_map[resolved.objid]
        except Exception:
            pass
        return None

    def _resources_match(self, res1: Any, res2: Any) -> bool:
        """比较两个 Resources 对象是否匹配（轻量级）"""
        if res1 is None and res2 is None:
            return True
        if res1 is None or res2 is None:
            return False
        # Try to compare by resolved dict keys
        from pdfminer.pdftypes import resolve1
        try:
            r1 = resolve1(res1)
            r2 = resolve1(res2)
            if isinstance(r1, dict) and isinstance(r2, dict):
                return set(r1.keys()) == set(r2.keys())
        except Exception:
            pass
        # Fallback: compare by object identity or string representation
        return str(res1) == str(res2)

    def _extract_outlines(self, pdf) -> list[dict[str, Any]]:
        """提取 PDF 内置书签（Outline）"""
        outlines: list[dict[str, Any]] = []
        try:
            for item in pdf.doc.get_outlines():
                # pdfplumber 的 get_outlines 返回 (level, title, dest, None, None)
                level, title, dest, a, se = item + (None,) * (5 - len(item))
                page_index = self._resolve_dest_page(dest, a)
                outlines.append({
                    "level": level,
                    "title": title,
                    "page_index": page_index,
                })
        except Exception as e:
            logger.warning(f"提取 outline 失败: {e}")
        return outlines

    def load(self, file_path: str | Path) -> PDFParser:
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
        self._outlines = []
        self._page_objid_map = {}
        with pdfplumber.open(self._file_path) as pdf:
            self._page_count = len(pdf.pages)
            for i, page in enumerate(pdf.pages):
                text = page.extract_text()
                if text:
                    self._pages.append(text)
                else:
                    logger.warning(f"第 {i+1} 页未能提取到文本")

            # 提取内置书签
            self._build_page_fingerprints(pdf)
            self._build_page_objid_map(pdf)
            self._outlines = self._extract_outlines(pdf)

        self._text = "\n".join(self._pages)
        logger.info(f"解析完成: {self._page_count} 页, {len(self._text)} 字符")
        if self._outlines:
            logger.info(f"提取到 {len(self._outlines)} 个 PDF 内置书签")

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
    def file_path(self) -> Optional[Path]:
        """获取文件路径"""
        return self._file_path

    @property
    def outlines(self) -> list[dict[str, Any]]:
        """获取 PDF 内置书签列表"""
        return self._outlines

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
