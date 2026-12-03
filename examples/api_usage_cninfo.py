#!/usr/bin/env python3
"""
巨潮资讯公告抓取 API 使用示例

直接通过 Python 代码调用，不经过命令行。
"""

import sys
from pathlib import Path

# 把项目 src 目录加入路径（如果在项目外运行，需要这句）
sys.path.insert(0, str(Path(__file__).parent.parent / "src"))

from pdf_sword import fetch_announcements, filter_announcements


# ───────────────────────────────────────────────
# 示例 1：抓取单只股票指定日期的公告
# ───────────────────────────────────────────────
print("=" * 60)
print("示例 1：抓取伟测科技 688372 在 2026-05-08 的公告")
print("=" * 60)

anns = fetch_announcements(
    stock_code="688372",
    start_date="2026-05-08",
    end_date="2026-05-09",
)

print(f"共抓取到 {len(anns)} 条公告\n")
for ann in anns:
    print(f"日期: {ann.date}")
    print(f"代码: {ann.stock_code}  简称: {ann.stock_name}")
    print(f"标题: {ann.title}")
    print(f"PDF:  {ann.pdf_url}")
    print("-" * 40)


# ───────────────────────────────────────────────
# 示例 2：抓取 + 关键词筛选
# ───────────────────────────────────────────────
print("\n" + "=" * 60)
print("示例 2：抓取后用关键词表筛选重要公告")
print("=" * 60)

keyword_csv = Path(__file__).parent.parent / "announcement_keywords.csv"
result = filter_announcements(anns, keyword_csv)

print(f"\n✅ 重要公告 (positive): {len(result.positive)} 条")
for ann in result.positive:
    print(f"   [{ann.date}] {ann.title}")
    # 这里可以直接下载 PDF 或做进一步分析
    # pdf_url = ann.pdf_url

print(f"\n❌ 可排除 (negative): {len(result.negative)} 条")
for ann in result.negative:
    print(f"   [{ann.date}] {ann.title}")

print(f"\n⚪ 未匹配 (neutral): {len(result.neutral)} 条")
for ann in result.neutral:
    print(f"   [{ann.date}] {ann.title}")


# ───────────────────────────────────────────────
# 示例 3：批量抓取多只股票
# ───────────────────────────────────────────────
print("\n" + "=" * 60)
print("示例 3：批量抓取多只股票当日公告")
print("=" * 60)

from pdf_sword import fetch_announcements_multi

all_anns = fetch_announcements_multi(
    stock_codes=["688372", "300469"],
    start_date="2026-05-08",
    end_date="2026-05-09",
)
print(f"两只股票共 {len(all_anns)} 条公告")
for ann in all_anns:
    print(f"  [{ann.stock_code}] {ann.date} | {ann.title}")


# ───────────────────────────────────────────────
# 示例 4：仅提取重要公告的 PDF 链接用于下载
# ───────────────────────────────────────────────
print("\n" + "=" * 60)
print("示例 4：提取 positive 公告的 PDF 链接")
print("=" * 60)

positive_pdfs = [
    {"title": ann.title, "pdf_url": ann.pdf_url, "date": ann.date}
    for ann in result.positive
]
print(f"共 {len(positive_pdfs)} 个 PDF 待下载:")
for item in positive_pdfs:
    print(f"  {item['date']} | {item['title'][:40]}... | {item['pdf_url']}")


# ───────────────────────────────────────────────
# 示例 5：自定义筛选逻辑（不用 CSV，直接代码判断）
# ───────────────────────────────────────────────
print("\n" + "=" * 60)
print("示例 5：完全自定义关键词，不用 CSV 文件")
print("=" * 60)

# 定义自己的关键词
my_positive = ["可转债", "下修", "强赎", "回售", "转股价格调整"]
my_negative = ["法律意见书", "核查意见", "内部控制"]

for ann in anns:
    title = ann.title
    if any(kw in title for kw in my_positive):
        tag = "positive"
    elif any(kw in title for kw in my_negative):
        tag = "negative"
    else:
        tag = "neutral"
    print(f"[{tag:8s}] {title}")
