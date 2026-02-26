"""
命令行接口
"""

import json
import logging
import os
import sys
from pathlib import Path

from .chunker import PDFChunker
from .models import ChunkerConfig, LLMConfig, PatternConfig, SplitStrategy

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
)
logger = logging.getLogger(__name__)


def main():
    """主入口"""
    import argparse
    
    parser = argparse.ArgumentParser(
        description="PDF Sword - 智能 PDF 章节分解工具",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
示例:
  pdf-sword split input.pdf -o output.json
  pdf-sword split input.pdf --strategy llm -o chapters/
  pdf-sword test input.pdf
  
环境变量:
  OPENAI_API_KEY    OpenAI API Key
  OPENAI_BASE_URL   自定义 API Base URL
        """,
    )
    
    subparsers = parser.add_subparsers(dest="command", help="可用命令")
    
    # split 命令
    split_parser = subparsers.add_parser("split", help="分割 PDF 章节")
    split_parser.add_argument("input", help="输入 PDF 文件路径")
    split_parser.add_argument("-o", "--output", help="输出路径（文件或目录）")
    split_parser.add_argument(
        "--strategy",
        choices=["auto", "pattern", "llm"],
        default="auto",
        help="分割策略 (默认: auto)",
    )
    split_parser.add_argument(
        "--model",
        default="gpt-4o-mini",
        help="LLM 模型 (默认: gpt-4o-mini)",
    )
    split_parser.add_argument(
        "--max-chars",
        type=int,
        default=10000,
        help="LLM 预览最大字符数 (默认: 10000)",
    )
    split_parser.add_argument(
        "--format",
        choices=["json", "txt", "md"],
        default="json",
        help="输出格式 (默认: json)",
    )
    
    # test 命令
    test_parser = subparsers.add_parser("test", help="测试预设模式匹配情况")
    test_parser.add_argument("input", help="输入 PDF 文件路径")
    
    args = parser.parse_args()
    
    if not args.command:
        parser.print_help()
        sys.exit(1)
    
    if args.command == "split":
        cmd_split(args)
    elif args.command == "test":
        cmd_test(args)


def cmd_split(args):
    """执行分割命令"""
    input_path = Path(args.input)
    if not input_path.exists():
        logger.error(f"文件不存在: {input_path}")
        sys.exit(1)
    
    # 构建配置
    llm_config = LLMConfig(
        model=args.model,
        api_key=os.getenv("OPENAI_API_KEY"),
        base_url=os.getenv("OPENAI_BASE_URL"),
        max_preview_chars=args.max_chars,
    )
    
    config = ChunkerConfig(
        strategy=SplitStrategy(args.strategy),
        llm=llm_config,
    )
    
    chunker = PDFChunker(config)
    
    try:
        result = chunker.chunk(input_path)
    except Exception as e:
        logger.error(f"分割失败: {e}")
        sys.exit(1)
    
    # 输出结果
    if args.output:
        output_path = Path(args.output)
        save_result(result, output_path, args.format)
    else:
        # 打印摘要
        print_summary(result)


def cmd_test(args):
    """执行测试命令"""
    input_path = Path(args.input)
    if not input_path.exists():
        logger.error(f"文件不存在: {input_path}")
        sys.exit(1)
    
    chunker = PDFChunker()
    results = chunker.test_patterns(input_path)
    
    print(f"\n📄 文件: {input_path}")
    print("=" * 60)
    
    for name, data in sorted(results.items(), key=lambda x: -x[1]["count"]):
        status = "✓" if data["count"] > 0 else "✗"
        print(f"\n{status} {name}")
        print(f"  描述: {data['description']}")
        print(f"  匹配: {data['count']} 个")
        
        if data["matches"]:
            print("  示例:")
            for m in data["matches"][:3]:
                print(f"    - {m['text'][:60]}...")


def save_result(result, output_path: Path, format_type: str):
    """保存分割结果"""
    if output_path.suffix == "":
        # 是目录
        output_path.mkdir(parents=True, exist_ok=True)
    
    if format_type == "json":
        if output_path.is_dir():
            output_path = output_path / "chapters.json"
        
        data = {
            "strategy": result.strategy_used.value,
            "pattern_used": result.pattern_used,
            "total_chars": result.total_chars,
            "chapter_count": len(result.chapters),
            "chapters": [
                {
                    "index": ch.index,
                    "title": ch.title,
                    "level": ch.level,
                    "content": ch.content,
                    "metadata": ch.metadata,
                }
                for ch in result.chapters
            ],
        }
        
        with open(output_path, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, indent=2)
        
        logger.info(f"结果已保存: {output_path}")
    
    elif format_type == "txt":
        if output_path.is_dir():
            # 每个章节一个文件
            for ch in result.chapters:
                safe_title = "".join(c if c.isalnum() else "_" for c in ch.title)[:50]
                file_path = output_path / f"{ch.index:03d}_{safe_title}.txt"
                with open(file_path, "w", encoding="utf-8") as f:
                    f.write(f"{ch.title}\n")
                    f.write("=" * 60 + "\n\n")
                    f.write(ch.content)
            logger.info(f"已保存 {len(result.chapters)} 个文件到: {output_path}")
        else:
            # 单个文件
            with open(output_path, "w", encoding="utf-8") as f:
                for ch in result.chapters:
                    f.write(f"\n{'='*60}\n")
                    f.write(f"[{ch.index}] {ch.title}\n")
                    f.write(f"{'='*60}\n\n")
                    f.write(ch.content)
                    f.write("\n")
            logger.info(f"结果已保存: {output_path}")
    
    elif format_type == "md":
        if output_path.is_dir():
            output_path = output_path / "chapters.md"
        
        with open(output_path, "w", encoding="utf-8") as f:
            f.write(f"# PDF 章节分解结果\n\n")
            f.write(f"- 策略: {result.strategy_used.value}\n")
            f.write(f"- 总字符数: {result.total_chars}\n")
            f.write(f"- 章节数: {len(result.chapters)}\n\n")
            f.write("---\n\n")
            
            for ch in result.chapters:
                heading = "#" * min(ch.level + 1, 6)
                f.write(f"{heading} {ch.title}\n\n")
                f.write(ch.content)
                f.write("\n\n---\n\n")
        
        logger.info(f"结果已保存: {output_path}")


def print_summary(result):
    """打印结果摘要"""
    print(f"\n✅ 分割完成")
    print(f"策略: {result.strategy_used.value}")
    print(f"模式: {result.pattern_used or 'N/A'}")
    print(f"总字符数: {result.total_chars}")
    print(f"章节数: {len(result.chapters)}")
    print("\n章节列表:")
    print("-" * 60)
    
    for ch in result.chapters:
        level_indent = "  " * (ch.level - 1)
        preview = ch.content[:50].replace("\n", " ")
        if len(ch.content) > 50:
            preview += "..."
        print(f"{level_indent}[{ch.index}] {ch.title}")
        print(f"{level_indent}    {len(ch.content)} 字符 | {preview}")


if __name__ == "__main__":
    main()
