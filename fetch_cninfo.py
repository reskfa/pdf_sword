#!/usr/bin/env python3
"""
巨潮资讯网公告抓取 + 重要性筛选 CLI 工具

用法示例:
    # 抓取单只股票当日公告
    python fetch_cninfo.py --code 688372

    # 抓取指定日期范围
    python fetch_cninfo.py --code 688372 --start 2026-05-08 --end 2026-05-09

    # 抓取多只股票
    python fetch_cninfo.py --code 688372,300469,600519 --start 2026-05-01 --end 2026-05-10

    # 带关键词筛选，输出为 CSV
    python fetch_cninfo.py --code 688372 --keywords announcement_keywords.csv --output results.csv

    # 仅输出重要公告（positive）
    python fetch_cninfo.py --code 688372 --keywords announcement_keywords.csv --only-positive
"""

from __future__ import annotations

import argparse
import csv
import json
import logging
import sys
from pathlib import Path

# 把 src 加入路径
sys.path.insert(0, str(Path(__file__).parent / "src"))

from pdf_sword.cninfo_spider import fetch_announcements_multi
from pdf_sword.announcement_filter import filter_announcements

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s - %(levelname)s - %(message)s",
)
logger = logging.getLogger(__name__)


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="巨潮资讯网公告抓取与筛选工具",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
示例:
  python fetch_cninfo.py --code 688372
  python fetch_cninfo.py --code 688372,300469 --start 2026-05-01 --end 2026-05-10
  python fetch_cninfo.py --code 688372 --keywords announcement_keywords.csv --output out.csv
        """,
    )
    parser.add_argument(
        "--code",
        required=True,
        help="6 位股票代码，多个用逗号分隔，如 '688372,300469'",
    )
    parser.add_argument(
        "--start",
        default=None,
        help="开始日期 YYYY-MM-DD，默认当日",
    )
    parser.add_argument(
        "--end",
        default=None,
        help="结束日期 YYYY-MM-DD，默认当日",
    )
    parser.add_argument(
        "--keywords",
        default="announcement_keywords.csv",
        help="关键词 CSV 文件路径 (默认: announcement_keywords.csv)",
    )
    parser.add_argument(
        "--output",
        default=None,
        help="输出文件路径 (csv/json)，不填则打印到终端",
    )
    parser.add_argument(
        "--only-positive",
        action="store_true",
        help="仅输出标记为 important 的公告",
    )
    parser.add_argument(
        "--max-pages",
        type=int,
        default=100,
        help="每只股票最大抓取页数 (默认: 100)",
    )
    return parser.parse_args()


def save_to_csv(
    announcements: list,
    filepath: str,
) -> None:
    """保存为 CSV"""
    with open(filepath, "w", newline="", encoding="utf-8-sig") as f:
        writer = csv.writer(f)
        writer.writerow(["date", "stock_code", "stock_name", "title", "pdf_url", "polarity"])
        for ann in announcements:
            writer.writerow([
                ann.date,
                ann.stock_code,
                ann.stock_name,
                ann.title,
                ann.pdf_url,
                getattr(ann, "polarity", ""),
            ])
    logger.info(f"结果已保存: {filepath}")


def save_to_json(
    announcements: list,
    filepath: str,
) -> None:
    """保存为 JSON"""
    data = [
        {
            "date": ann.date,
            "stock_code": ann.stock_code,
            "stock_name": ann.stock_name,
            "title": ann.title,
            "pdf_url": ann.pdf_url,
            "polarity": getattr(ann, "polarity", ""),
        }
        for ann in announcements
    ]
    with open(filepath, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)
    logger.info(f"结果已保存: {filepath}")


def main() -> None:
    args = parse_args()

    stock_codes = [c.strip() for c in args.code.split(",")]
    keyword_path = Path(args.keywords)

    # 1. 抓取公告
    logger.info(f"开始抓取 {len(stock_codes)} 只股票: {stock_codes}")
    all_announcements = fetch_announcements_multi(
        stock_codes,
        start_date=args.start,
        end_date=args.end,
    )
    logger.info(f"共抓取到 {len(all_announcements)} 条公告")

    if not all_announcements:
        print("未抓取到任何公告")
        return

    # 2. 关键词筛选（如果提供了关键词文件）
    results = []
    if keyword_path.exists():
        logger.info(f"使用关键词表筛选: {keyword_path}")
        filter_result = filter_announcements(all_announcements, keyword_path)

        # 给每条公告打上 polarity 标记
        for ann in filter_result.positive:
            ann.polarity = "positive"
            results.append(ann)
        for ann in filter_result.negative:
            ann.polarity = "negative"
            if not args.only_positive:
                results.append(ann)
        for ann in filter_result.neutral:
            ann.polarity = "neutral"
            if not args.only_positive:
                results.append(ann)

        # 终端摘要
        print(f"\n{'='*60}")
        print(f"筛选结果")
        print(f"{'='*60}")
        print(f"✅ 重要 (positive):   {len(filter_result.positive)} 条")
        print(f"❌ 排除 (negative):   {len(filter_result.negative)} 条")
        print(f"⚪ 未匹配 (neutral):  {len(filter_result.neutral)} 条")
        print(f"{'='*60}\n")
    else:
        logger.warning(f"关键词文件不存在，跳过筛选: {keyword_path}")
        for ann in all_announcements:
            ann.polarity = ""
        results = all_announcements

    # 3. 输出
    if args.output:
        if args.output.endswith(".csv"):
            save_to_csv(results, args.output)
        elif args.output.endswith(".json"):
            save_to_json(results, args.output)
        else:
            save_to_csv(results, args.output + ".csv")
    else:
        # 打印到终端
        for ann in results:
            tag = f"[{ann.polarity}]" if ann.polarity else ""
            print(f"{ann.date} | {ann.stock_code} | {tag:12s} | {ann.title}")
            if ann.pdf_url:
                print(f"  PDF: {ann.pdf_url}")


if __name__ == "__main__":
    main()
