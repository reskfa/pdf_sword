"""
测试章节模式匹配
"""

import pytest

from pdf_sword.models import PatternConfig
from pdf_sword.patterns import PatternMatcher, split_by_pattern


class TestPatternMatcher:
    """测试模式匹配器"""
    
    def test_chapter_cn_num(self):
        """测试中文数字章节模式"""
        text = """
第一章 总则
第一条 为了规范...
第二条 本条例适用于...

第二章 组织架构
第三条 公司设立...
第四条 董事会职责...
"""
        matcher = PatternMatcher()
        matches = list(matcher.find_matches(text, ["chapter_cn_num"]))
        
        assert len(matches) == 2
        assert matches[0][2] == "总则"
        assert matches[1][2] == "组织架构"
    
    def test_chapter_arabic(self):
        """测试阿拉伯数字章节模式"""
        text = """
第1章 引言
本文研究了...

第2章 文献综述
相关研究表明...

第3章 方法论
我们采用...
"""
        matcher = PatternMatcher()
        matches = list(matcher.find_matches(text, ["chapter_arabic"]))
        
        assert len(matches) == 3
        assert "引言" in matches[0][2]
    
    def test_section_cn_num(self):
        """测试中文数字节模式"""
        text = """
第一节 背景
第二节 目的
第三节 方法
"""
        matcher = PatternMatcher()
        matches = list(matcher.find_matches(text, ["section_cn_num"]))
        
        assert len(matches) == 3
    
    def test_dot_notation(self):
        """测试数字点号模式"""
        text = """
1. 概述
这是概述内容

2. 详细说明
这是详细内容

3. 结论
这是结论
"""
        matcher = PatternMatcher()
        matches = list(matcher.find_matches(text, ["chapter_dot"]))
        
        assert len(matches) == 3
        assert "概述" in matches[0][2]
    
    def test_subsection_dot(self):
        """测试多级数字模式"""
        text = """
1.1 小节标题
内容...

1.2 另一小节
内容...

2.1 第二章第一节
内容...
"""
        matcher = PatternMatcher()
        matches = list(matcher.find_matches(text, ["subsection_dot"]))
        
        assert len(matches) == 3


class TestSplitByPattern:
    """测试按模式分割"""
    
    def test_basic_split(self):
        """测试基本分割功能"""
        text = """
第一章 总则
第一条 为了规范...
第二条 本条例适用于...

第二章 组织架构
第三条 公司设立...
第四条 董事会职责...

第三章 财务管理
第五条 财务报表...
"""
        matcher = PatternMatcher()
        chapters = split_by_pattern(text, matcher, ["chapter_cn_num"])
        
        assert len(chapters) == 3
        assert chapters[0].title == "总则"
        assert chapters[1].title == "组织架构"
        assert chapters[2].title == "财务管理"
        assert chapters[0].level == 1
    
    def test_with_content(self):
        """测试内容分割正确性"""
        text = """
第一章 标题
这是第一章的内容
有多行

第二章 另一个标题
这是第二章的内容
"""
        matcher = PatternMatcher()
        chapters = split_by_pattern(text, matcher, ["chapter_cn_num"])
        
        assert len(chapters) == 2
        assert "这是第一章的内容" in chapters[0].content
        assert "有多行" in chapters[0].content
        assert "这是第二章的内容" in chapters[1].content
    
    def test_min_length_filter(self):
        """测试最小长度过滤"""
        text = """
第一章 短章
短

第二章 长章
这是很长的内容...
这是很长的内容...
这是很长的内容...
"""
        matcher = PatternMatcher()
        chapters = split_by_pattern(text, matcher, ["chapter_cn_num"], min_length=50)
        
        # 第一章太短被过滤
        assert len(chapters) == 1
        assert chapters[0].title == "长章"


class TestBestPatternSelection:
    """测试最佳模式选择"""
    
    def test_select_best(self):
        """测试自动选择最佳模式"""
        text = """
第1章 标题1
内容...

第2章 标题2
内容...

第3章 标题3
内容...

第4章 标题4
内容...
"""
        matcher = PatternMatcher()
        best = matcher.get_best_pattern(text, min_matches=3)
        
        # 应该选中 chapter_arabic
        assert best == "chapter_arabic"
    
    def test_no_match(self):
        """测试无匹配情况"""
        text = "没有任何章节标题的普通文本"
        matcher = PatternMatcher()
        best = matcher.get_best_pattern(text)
        
        assert best is None


class TestCustomPattern:
    """测试自定义模式"""
    
    def test_custom_pattern(self):
        """测试添加自定义模式"""
        custom = PatternConfig(
            name="custom_test",
            regex=r"【(\d+)】([^\n]*)",
            level=1,
        )
        
        text = """
【1】第一部分
内容...

【2】第二部分
内容...
"""
        matcher = PatternMatcher([custom])
        matches = list(matcher.find_matches(text, ["custom_test"]))
        
        assert len(matches) == 2
        assert matches[0][2] == "第一部分"
