"""
巨潮资讯网（cninfo.com.cn）公告列表抓取模块

支持按股票代码和日期范围抓取公告列表，返回标题、日期、PDF 链接等信息。
"""

from __future__ import annotations

import logging
from dataclasses import dataclass
from datetime import date, datetime
from typing import Optional

import requests

logger = logging.getLogger(__name__)

# 巨潮资讯网 API 基地址
BASE_URL = "http://www.cninfo.com.cn"
ANNOUNCEMENT_URL = f"{BASE_URL}/new/hisAnnouncement/query"
PDF_BASE_URL = "http://static.cninfo.com.cn"

# 请求头（模拟浏览器）
DEFAULT_HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/125.0.0.0 Safari/537.36"
    ),
}


@dataclass
class Announcement:
    """公告条目"""

    date: str  # 公告日期 YYYY-MM-DD
    stock_code: str  # 6 位股票代码
    stock_name: str  # 股票简称
    title: str  # 公告标题
    pdf_url: str  # PDF 下载链接
    announcement_id: str  # 公告 ID
    adjunct_url: str  # 原始 adjunctUrl


def _detect_market(stock_code: str) -> str:
    """
    根据股票代码判断所属交易所 column 参数

    Returns:
        column 值: sse / szse / bse
    """
    code = stock_code.strip()
    first_char = code[0]

    if first_char == "6":
        return "sse"  # 上交所（含主板、科创板）
    elif first_char in ("0", "2", "3"):
        return "szse"  # 深交所（含主板、创业板）
    elif first_char in ("4", "8"):
        return "bse"  # 北交所
    else:
        return "szse"  # 默认按深交所处理


def _parse_timestamp(ts) -> str:
    """将毫秒时间戳转为 YYYY-MM-DD"""
    if isinstance(ts, (int, float)) and ts > 0:
        try:
            dt = datetime.fromtimestamp(ts / 1000)
            return dt.strftime("%Y-%m-%d")
        except Exception:
            pass
    # fallback: 尝试按字符串拆分
    if isinstance(ts, str) and " " in ts:
        return ts.split()[0]
    return str(ts) if ts else ""


def _clean_title(title: str) -> str:
    """去除巨潮返回的高亮标签"""
    return title.replace("<em>", "").replace("</em>", "")


def fetch_announcements(
    stock_code: str,
    start_date: Optional[str] = None,
    end_date: Optional[str] = None,
    max_pages: int = 100,
) -> list[Announcement]:
    """
    抓取指定股票在日期范围内的公告列表

    Args:
        stock_code: 6 位股票代码，如 "600519"
        start_date: 开始日期，格式 YYYY-MM-DD，默认当日
        end_date: 结束日期，格式 YYYY-MM-DD，默认当日
        max_pages: 最大抓取页数，防止无限循环

    Returns:
        Announcement 列表
    """
    stock_code = stock_code.strip()
    if len(stock_code) != 6 or not stock_code.isdigit():
        raise ValueError(f"股票代码应为 6 位数字: {stock_code}")

    # 默认当日
    today = date.today().strftime("%Y-%m-%d")
    start = start_date or today
    end = end_date or today

    column = _detect_market(stock_code)

    logger.info(
        f"抓取公告: {stock_code}, 交易所={column}, 日期: {start} ~ {end}"
    )

    all_announcements: list[Announcement] = []
    page_num = 1

    while page_num <= max_pages:
        payload = {
            "pageNum": page_num,
            "pageSize": 30,
            "tabName": "fulltext",
            "column": column,
            "stock": "",
            "searchkey": stock_code,
            "secid": "",
            "category": "",
            "trade": "",
            "seDate": f"{start}~{end}",
            "sortName": "",
            "sortType": "",
            "isHLtitle": "true",
        }

        try:
            resp = requests.post(
                ANNOUNCEMENT_URL,
                data=payload,
                headers=DEFAULT_HEADERS,
                timeout=15,
            )
            resp.raise_for_status()
            data = resp.json()
        except Exception as e:
            logger.error(f"请求第 {page_num} 页失败: {e}")
            break

        # 解析公告列表
        announcements = data.get("announcements") or []
        if not announcements:
            logger.info(f"第 {page_num} 页无数据，结束抓取")
            break

        for item in announcements:
            title = _clean_title(item.get("announcementTitle", "").strip())
            if not title:
                continue

            ann_date = _parse_timestamp(item.get("announcementTime"))
            adjunct_url = item.get("adjunctUrl", "")
            pdf_url = f"{PDF_BASE_URL}/{adjunct_url}" if adjunct_url else ""
            stock_name = _clean_title(item.get("secName", ""))

            all_announcements.append(
                Announcement(
                    date=ann_date,
                    stock_code=stock_code,
                    stock_name=stock_name,
                    title=title,
                    pdf_url=pdf_url,
                    announcement_id=str(item.get("announcementId", "")),
                    adjunct_url=adjunct_url,
                )
            )

        # 检查是否还有下一页
        total_records = data.get("totalRecordNum", 0) or 0
        total_pages = data.get("totalpages") or data.get("totalPages", 1) or 1
        logger.info(
            f"第 {page_num} 页: 本页 {len(announcements)} 条, "
            f"累计 {len(all_announcements)} 条, 总计 {total_records} 条"
        )

        if page_num >= total_pages:
            break
        page_num += 1

    logger.info(
        f"抓取完成: {stock_code} 共 {len(all_announcements)} 条公告"
    )
    return all_announcements


def fetch_announcements_multi(
    stock_codes: list[str],
    start_date: Optional[str] = None,
    end_date: Optional[str] = None,
) -> list[Announcement]:
    """
    批量抓取多个股票的公告

    Args:
        stock_codes: 股票代码列表
        start_date: 开始日期 YYYY-MM-DD
        end_date: 结束日期 YYYY-MM-DD

    Returns:
        合并后的 Announcement 列表
    """
    results: list[Announcement] = []
    for code in stock_codes:
        try:
            anns = fetch_announcements(code, start_date, end_date)
            results.extend(anns)
        except Exception as e:
            logger.error(f"抓取 {code} 失败: {e}")
    return results
