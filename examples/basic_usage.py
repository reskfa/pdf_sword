"""
基本使用示例
"""

import os
from pathlib import Path

# 添加项目到路径
import sys
sys.path.insert(0, str(Path(__file__).parent.parent / "src"))

from pdf_sword import PDFChunker
from pdf_sword.models import ChunkerConfig, LLMConfig, SplitStrategy


def example_basic():
    """基本使用示例"""
    print("=" * 60)
    print("示例 1: 基本使用")
    print("=" * 60)
    
    chunker = PDFChunker()
    
    # 假设有一个测试 PDF
    pdf_path = "test.pdf"
    
    if not os.path.exists(pdf_path):
        print(f"请准备一个测试 PDF 文件: {pdf_path}")
        return
    
    result = chunker.chunk(pdf_path)
    
    print(f"\n✅ 处理完成")
    print(f"策略: {result.strategy_used.value}")
    print(f"章节数: {len(result.chapters)}")
    
    for ch in result.chapters:
        print(f"\n[{ch.index}] {ch.title}")
        print(f"  层级: {ch.level}")
        print(f"  字符数: {len(ch.content)}")
        print(f"  预览: {ch.content[:100]}...")


def example_with_llm():
    """使用 LLM 的示例"""
    print("\n" + "=" * 60)
    print("示例 2: 使用 LLM 分析")
    print("=" * 60)
    
    api_key = os.getenv("OPENAI_API_KEY")
    if not api_key:
        print("请先设置 OPENAI_API_KEY 环境变量")
        return
    
    config = ChunkerConfig(
        strategy=SplitStrategy.AUTO,
        llm=LLMConfig(
            model="gpt-4o-mini",
            api_key=api_key,
            max_preview_chars=8000,
        ),
    )
    
    chunker = PDFChunker(config)
    
    pdf_path = "test.pdf"
    if not os.path.exists(pdf_path):
        print(f"请准备一个测试 PDF 文件: {pdf_path}")
        return
    
    result = chunker.chunk(pdf_path)
    
    print(f"\n✅ 处理完成")
    print(f"实际使用策略: {result.strategy_used.value}")
    print(f"章节数: {len(result.chapters)}")


def example_test_patterns():
    """测试模式匹配示例"""
    print("\n" + "=" * 60)
    print("示例 3: 测试预设模式")
    print("=" * 60)
    
    pdf_path = "test.pdf"
    if not os.path.exists(pdf_path):
        print(f"请准备一个测试 PDF 文件: {pdf_path}")
        return
    
    chunker = PDFChunker()
    results = chunker.test_patterns(pdf_path)
    
    print("\n模式匹配结果:")
    print("-" * 40)
    
    for name, data in sorted(results.items(), key=lambda x: -x[1]["count"]):
        status = "✓" if data["count"] > 0 else "✗"
        print(f"\n{status} {name}: {data['count']} 个匹配")
        if data["matches"]:
            print(f"  示例: {data['matches'][0]['text'][:50]}...")


def example_custom_pattern():
    """添加自定义模式示例"""
    print("\n" + "=" * 60)
    print("示例 4: 自定义模式")
    print("=" * 60)
    
    from pdf_sword.models import PatternConfig
    
    chunker = PDFChunker()
    
    # 添加自定义模式 - 匹配 "Part I:"、"Part II:" 格式
    chunker.add_pattern(PatternConfig(
        name="part_roman_colon",
        regex=r"Part\s+([IVX]+):\s*([^\n]*)",
        level=1,
        description="英文 Part 带冒号：Part I:、Part II:...",
    ))
    
    pdf_path = "test.pdf"
    if not os.path.exists(pdf_path):
        print(f"请准备一个测试 PDF 文件: {pdf_path}")
        return
    
    # 测试自定义模式
    results = chunker.test_patterns(pdf_path)
    if "part_roman_colon" in results:
        data = results["part_roman_colon"]
        print(f"自定义模式匹配: {data['count']} 个")


if __name__ == "__main__":
    # 运行示例（需要准备测试 PDF）
    example_basic()
    # example_with_llm()
    # example_test_patterns()
    # example_custom_pattern()
