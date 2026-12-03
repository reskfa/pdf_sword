"""
公告重要性筛选模块

根据关键词 CSV 配置表，对公告列表进行 positive / negative 分类。
"""

from __future__ import annotations

import csv
import logging
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Optional

from .cninfo_spider import Announcement

logger = logging.getLogger(__name__)


@dataclass
class FilterResult:
    """筛选结果"""

    positive: list[Announcement]  # 重要公告
    negative: list[Announcement]  # 可排除公告
    neutral: list[Announcement]  # 未匹配到任何关键词


def load_keywords(csv_path: str | Path) -> tuple[list[str], list[str]]:
    """
    从 CSV 文件加载关键词

    Args:
        csv_path: 关键词 CSV 文件路径

    Returns:
        (positive_keywords, negative_keywords)
    """
    positive: list[str] = []
    negative: list[str] = []

    path = Path(csv_path)
    if not path.exists():
        raise FileNotFoundError(f"关键词文件不存在: {csv_path}")

    with open(path, "r", encoding="utf-8") as f:
        reader = csv.DictReader(f)
        for row in reader:
            keyword = row.get("keyword", "").strip()
            polarity = row.get("polarity", "").strip().lower()
            if not keyword:
                continue
            if polarity == "positive":
                positive.append(keyword)
            elif polarity == "negative":
                negative.append(keyword)

    logger.info(
        f"加载关键词: positive={len(positive)}, negative={len(negative)}"
    )
    return positive, negative


def filter_announcements(
    announcements: list[Announcement],
    keyword_csv: str | Path,
) -> FilterResult:
    """
    根据关键词表筛选公告

    匹配规则：
    - 标题包含任意 negative 关键词 → 归入 negative
    - 标题包含任意 positive 关键词 → 归入 positive
    - 同时包含 positive 和 negative 时，positive 优先
    - 都不包含 → 归入 neutral

    Args:
        announcements: 公告列表
        keyword_csv: 关键词 CSV 路径

    Returns:
        FilterResult
    """
    positive_keywords, negative_keywords = load_keywords(keyword_csv)

    pos_list: list[Announcement] = []
    neg_list: list[Announcement] = []
    neu_list: list[Announcement] = []

    for ann in announcements:
        title = ann.title
        has_positive = any(kw in title for kw in positive_keywords)
        has_negative = any(kw in title for kw in negative_keywords)

        if has_positive:
            pos_list.append(ann)
        elif has_negative:
            neg_list.append(ann)
        else:
            neu_list.append(ann)

    logger.info(
        f"筛选结果: positive={len(pos_list)}, "
        f"negative={len(neg_list)}, neutral={len(neu_list)}"
    )
    return FilterResult(
        positive=pos_list,
        negative=neg_list,
        neutral=neu_list,
    )


def print_filter_summary(result: FilterResult) -> None:
    """打印筛选结果摘要"""
    print(f"\n{'='*60}")
    print("筛选结果")
    print(f"{'='*60}")
    print(f"✅ 重要公告 (positive): {len(result.positive)} 条")
    for ann in result.positive:
        print(f"   [{ann.date}] {ann.title}")

    print(f"\n❌ 可排除 (negative): {len(result.negative)} 条")
    for ann in result.negative:
        print(f"   [{ann.date}] {ann.title}")

    if result.neutral:
        print(f"\n⚪ 未匹配 (neutral): {len(result.neutral)} 条")
        for ann in result.neutral:
            print(f"   [{ann.date}] {ann.title}")
