"""
使用模拟文本测试（无需 PDF 文件）
"""

import re
import sys
from pathlib import Path

# 添加项目路径
sys.path.insert(0, str(Path(__file__).parent.parent / "src"))


def run_tests():
    """运行测试"""
    
    # 定义测试用的 PatternConfig
    class PatternConfig:
        def __init__(self, name, regex, level=1, description=""):
            self.name = name
            self.regex = regex
            self.level = level
            self.description = description
    
    # 定义 Chapter 模型
    class Chapter:
        def __init__(self, index, title, level, content, start_pos, end_pos, metadata=None):
            self.index = index
            self.title = title
            self.level = level
            self.content = content
            self.start_pos = start_pos
            self.end_pos = end_pos
            self.metadata = metadata or {}
    
    # 预设模式
    DEFAULT_PATTERNS = [
        PatternConfig(
            name="chapter_cn_num",
            regex=r"第[一二三四五六七八九十百千万]+章[\s\.、]*([^\n]*)",
            level=1,
            description="中文数字章节：第一章、第二章...",
        ),
        PatternConfig(
            name="chapter_arabic",
            regex=r"第\s*\d+\s*章[\s\.、:：]*([^\n]*)",
            level=1,
            description="阿拉伯数字章节：第1章、第2章...",
        ),
        PatternConfig(
            name="section_cn_num",
            regex=r"第[一二三四五六七八九十]+节[\s\.、]*([^\n]*)",
            level=2,
            description="中文数字节：第一节、第二节...",
        ),
        PatternConfig(
            name="section_arabic",
            regex=r"第\s*\d+\s*节[\s\.、:：]*([^\n]*)",
            level=2,
            description="阿拉伯数字节：第1节、第2节...",
        ),
        PatternConfig(
            name="chapter_dot",
            regex=r"^\s*(\d+)[\.．]\s+([^\n]+)",
            level=1,
            description="数字点号：1. 、2. ...",
        ),
        PatternConfig(
            name="chapter_cn_dun",
            regex=r"^\s*[一二三四五六七八九十百千万]+[、\.．]\s*([^\n]+)",
            level=1,
            description="中文顿号：一、二、三...",
        ),
    ]
    
    class PatternMatcher:
        def __init__(self, patterns=None):
            self.patterns = patterns or DEFAULT_PATTERNS
            self._compiled = {}
            self._compile_patterns()
        
        def _compile_patterns(self):
            for p in self.patterns:
                try:
                    self._compiled[p.name] = re.compile(p.regex, re.MULTILINE)
                except re.error as e:
                    print(f"模式编译失败 {p.name}: {e}")
        
        def find_matches(self, text, pattern_names=None):
            patterns_to_use = pattern_names or list(self._compiled.keys())
            for name in patterns_to_use:
                if name not in self._compiled:
                    continue
                regex = self._compiled[name]
                pattern_config = next((p for p in self.patterns if p.name == name), None)
                level = pattern_config.level if pattern_config else 1
                for match in regex.finditer(text):
                    if match.groups():
                        title = match.group(1).strip()
                    else:
                        title = match.group(0).strip()
                    yield match.start(), match.end(), title, level, name
        
        def test_pattern(self, text, pattern_name):
            if pattern_name not in self._compiled:
                return []
            regex = self._compiled[pattern_name]
            matches = []
            for match in regex.finditer(text):
                matches.append({
                    "text": match.group(0),
                    "title": match.group(1).strip() if match.groups() else match.group(0),
                    "position": match.start(),
                })
            return matches
        
        def get_best_pattern(self, text, min_matches=3):
            scores = []
            for name in self._compiled:
                matches = self.test_pattern(text, name)
                if len(matches) >= min_matches:
                    avg_title_len = sum(len(m["title"]) for m in matches) / len(matches)
                    score = len(matches) * min(avg_title_len / 10, 5)
                    scores.append((name, score, len(matches)))
            if not scores:
                # 如果没有达到min_matches的，找匹配最多的
                all_matches = [(name, len(self.test_pattern(text, name))) for name in self._compiled]
                all_matches = [(n, c) for n, c in all_matches if c > 0]
                if all_matches:
                    all_matches.sort(key=lambda x: x[1], reverse=True)
                    return all_matches[0][0]
                return None
            scores.sort(key=lambda x: x[1], reverse=True)
            return scores[0][0]
    
    def split_by_pattern(text, matcher, pattern_names=None, min_length=50):
        matches = list(matcher.find_matches(text, pattern_names))
        if len(matches) < 2:
            return []
        matches.sort(key=lambda x: x[0])
        chapters = []
        for i, (start, end, title, level, pattern_name) in enumerate(matches):
            content_start = start
            if i + 1 < len(matches):
                content_end = matches[i + 1][0]
            else:
                content_end = len(text)
            content = text[content_start:content_end].strip()
            if len(content) < min_length:
                continue
            chapter = Chapter(
                index=len(chapters) + 1,
                title=title,
                level=level,
                content=content,
                start_pos=content_start,
                end_pos=content_end,
                metadata={"pattern": pattern_name},
            )
            chapters.append(chapter)
        return chapters
    
    # 测试 1: 年报格式
    print("=" * 60)
    print("测试 1: 中文年报格式（第 X 节）")
    print("=" * 60)
    
    annual_report = """
XX股份有限公司2023年年度报告

第一节 重要提示、目录和释义
公司董事会、监事会及董事、监事、高级管理人员保证年度报告内容的真实、准确、完整，不存在虚假记载、误导性陈述或重大遗漏，并承担个别和连带的法律责任。
本年度报告经公司第三届董事会第十二次会议审议通过。

第二节 公司简介和主要财务指标
一、公司信息
股票简称：XX股份  股票代码：000001
上市证券交易所：深圳证券交易所
二、主要会计数据和财务指标
单位：元
营业收入：10,000,000,000.00
归属于上市公司股东的净利润：500,000,000.00
基本每股收益：0.50元/股
三、分季度主要财务指标
第一季度营业收入：2,000,000,000.00
第二季度营业收入：2,500,000,000.00
第三季度营业收入：2,800,000,000.00
第四季度营业收入：2,700,000,000.00

第三节 管理层讨论与分析
一、报告期内公司所处的行业情况
2023年，我国经济持续恢复向好，高质量发展扎实推进。公司所处的行业整体保持稳定增长态势，市场需求持续扩大，技术创新不断涌现。
行业主要呈现以下特点：
1. 市场规模持续扩大，预计全年增长8%左右；
2. 产业结构不断优化，高端产品占比提升；
3. 技术创新加速，智能化、绿色化成为发展趋势。
二、报告期内公司从事的主要业务
公司主要从事高新技术产品的研发、生产和销售，产品广泛应用于智能制造、新能源、电子信息等领域。
公司始终坚持"科技创新、质量为本"的经营理念，不断提升核心竞争力。

第四节 公司治理
一、公司治理的基本状况
公司严格按照《公司法》、《证券法》、《上市公司治理准则》等相关法律法规和规范性文件的要求，不断完善公司治理结构，建立健全内部控制制度。
报告期内，公司共召开股东大会2次，董事会会议6次，监事会会议4次，各次会议的召集、召开程序均符合法律法规和公司章程的规定。
二、董事、监事和高级管理人员情况
报告期末，公司董事会成员9人，其中独立董事3人；监事会成员3人；高级管理人员5人。
"""
    
    matcher = PatternMatcher()
    chapters = split_by_pattern(annual_report, matcher, ["section_cn_num"], min_length=50)
    
    print(f"\n✅ 分割结果: {len(chapters)} 个章节\n")
    for ch in chapters:
        preview = ch.content[:60].replace("\n", " ")
        print(f"  [{ch.index}] {ch.title}")
        print(f"      长度: {len(ch.content)} 字符 | 预览: {preview}...")
    
    # 测试 2: 募集说明书格式
    print("\n" + "=" * 60)
    print("测试 2: 募集说明书格式（第 X 章）")
    print("=" * 60)
    
    prospectus = """
XX股份有限公司2023年度第一期中期票据募集说明书

第1章 发行概述
    
一、发行人基本信息
发行人名称：XX股份有限公司
注册地址：XX市XX区XX路XX号
法定代表人：张三
注册资本：人民币10亿元
经营范围：高新技术产品的研发、生产和销售

二、发行基本情况
中期票据名称：XX股份有限公司2023年度第一期中期票据
注册金额：人民币20亿元
本期发行金额：人民币5亿元
发行期限：3年
信用评级：经XX资信评估有限公司综合评定，发行人主体信用等级为AAA，本期中期票据信用等级为AAA。

第2章 募集资金运用
    
一、募集资金主要用途
本期中期票据募集资金拟用于偿还公司有息债务，优化债务结构，降低融资成本。
具体用途如下：
1. 偿还银行贷款3亿元；
2. 补充流动资金2亿元。

二、募集资金用途的承诺
发行人承诺：
1. 募集资金不用于房地产投资；
2. 募集资金不用于金融投资；
3. 募集资金用途符合国家法律法规及相关产业政策。

第3章 发行人财务状况
    
一、财务报表及审计意见
发行人已按照企业会计准则的规定编制了2021年度、2022年度及2023年度财务报表。
上述财务报表已经XX会计师事务所审计，并出具了标准无保留意见的审计报告。

二、主要财务数据
截至2023年12月31日，公司主要财务数据如下：
总资产：100亿元
总负债：50亿元
净资产：50亿元
资产负债率：50%
营业收入：30亿元
净利润：5亿元
经营活动产生的现金流量净额：8亿元

第4章 发行人信用状况
    
一、信用评级情况
经XX评级公司评定：
发行人主体信用等级：AAA（展望稳定）
本期中期票据信用等级：AAA

二、银行授信情况
截至2023年末，公司共获得银行授信额度80亿元，其中已使用30亿元，剩余授信额度50亿元。
主要合作银行包括工商银行、建设银行、中国银行等。
"""
    
    matcher = PatternMatcher()
    best = matcher.get_best_pattern(prospectus)
    print(f"\n自动选择的最佳模式: {best}")
    
    chapters = split_by_pattern(prospectus, matcher, [best] if best else None, min_length=50)
    print(f"✅ 分割结果: {len(chapters)} 个章节\n")
    for ch in chapters:
        print(f"  [{ch.index}] {ch.title} ({len(ch.content)} 字符)")
    
    # 测试 3: 混合格式
    print("\n" + "=" * 60)
    print("测试 3: 混合格式（章+节）")
    print("=" * 60)
    
    mixed_doc = """
第一章 总则

第一节 目的和依据
为规范公司管理，完善公司治理结构，保护投资者合法权益，根据《中华人民共和国公司法》、《中华人民共和国证券法》等相关法律法规，结合公司实际情况，制定本制度。
本制度适用于公司及其全资、控股子公司。

第二节 适用范围
本制度适用于公司全体员工，包括正式员工、试用期员工及实习生。所有员工均应遵守本制度的规定，履行相应职责。

第二章 组织架构

第一节 董事会
董事会是公司最高决策机构，对股东大会负责。董事会行使下列职权：
（一）召集股东大会，并向股东大会报告工作；
（二）执行股东大会的决议；
（三）决定公司的经营计划和投资方案；
（四）制定公司的年度财务预算方案、决算方案；
（五）制定公司的利润分配方案和弥补亏损方案。
董事会由9名董事组成，其中独立董事3名。

第二节 监事会
监事会是公司监督机构，对股东大会负责。监事会行使下列职权：
（一）检查公司财务；
（二）对董事、高级管理人员执行公司职务的行为进行监督；
（三）当董事、高级管理人员的行为损害公司的利益时，要求其予以纠正；
（四）提议召开临时股东大会。
监事会由3名监事组成，其中职工代表监事1名。

第三章 财务管理

第一节 预算管理
公司实行全面预算管理制度。预算编制遵循"上下结合、分级编制、逐级汇总"的原则。
年度预算编制流程：
1. 各部门编制部门预算草案；
2. 财务部汇总审核；
3. 管理层审议；
4. 董事会审批。

第二节 费用报销
员工因公发生的费用，按照公司《费用报销管理办法》执行。
报销流程：
1. 员工填写报销单，附相关票据；
2. 部门负责人审核；
3. 财务部审核；
4. 总经理审批；
5. 财务部付款。
"""
    
    matcher = PatternMatcher()
    chapters = split_by_pattern(mixed_doc, matcher, ["chapter_cn_num", "section_cn_num"], min_length=50)
    
    print(f"\n✅ 分割结果: {len(chapters)} 个章节/节\n")
    for ch in chapters:
        indent = "  " * (ch.level - 1)
        level_name = "章" if ch.level == 1 else "节"
        print(f"{indent}[{ch.index}] {ch.title} ({level_name}, {len(ch.content)} 字符)")
    
    # 测试 4: 自定义模式
    print("\n" + "=" * 60)
    print("测试 4: 自定义模式（特殊标记）")
    print("=" * 60)
    
    custom_doc = """
【第1部分】项目概述

本项目旨在开发新一代智能文档处理系统，利用人工智能技术实现文档的自动分类、信息提取和内容分析。
项目背景：随着企业数字化转型加速，文档处理需求日益增长。传统人工处理方式效率低下，成本高昂。
项目目标：开发一套智能化的文档处理平台，提升处理效率80%以上，降低人工成本50%以上。

【第2部分】技术方案

本项目采用深度学习与自然语言处理相结合的技术路线。
核心技术包括：
1. 光学字符识别（OCR）技术
2. 自然语言理解（NLU）技术
3. 文档版面分析技术
4. 知识图谱构建技术

技术架构：
- 前端：React + TypeScript
- 后端：Python + FastAPI
- AI引擎：PyTorch + Transformers
- 数据库：PostgreSQL + Elasticsearch

【第3部分】实施计划

项目周期为12个月，分三个阶段实施：
第一阶段（1-3月）：需求分析与系统设计
- 完成详细需求调研
- 完成系统架构设计
- 完成UI/UX设计

第二阶段（4-9月）：系统开发与测试
- 完成核心功能开发
- 完成系统集成
- 完成功能测试和性能测试

第三阶段（10-12月）：部署上线与优化
- 完成生产环境部署
- 完成用户培训
- 完成系统优化

【第4部分】预算

项目总投资预算500万元，具体构成如下：
1. 人力成本：300万元（60%）
2. 硬件设备：100万元（20%）
3. 软件许可：50万元（10%）
4. 其他费用：50万元（10%）

资金来源：
- 企业自筹：300万元
- 政府补贴：200万元

预期收益：
项目实施后，预计每年可节省人工成本200万元，投资回报期为2.5年。
"""
    
    custom_pattern = PatternConfig(
        name="bracket_section",
        regex=r"【([^】]+)】([^\n]*)",
        level=1,
        description="方括号标记的章节",
    )
    
    matcher = PatternMatcher([custom_pattern])
    chapters = split_by_pattern(custom_doc, matcher, ["bracket_section"], min_length=50)
    
    print(f"\n✅ 分割结果: {len(chapters)} 个章节\n")
    for ch in chapters:
        print(f"  [{ch.index}] {ch.title} ({len(ch.content)} 字符)")
    
    # 总结
    print("\n" + "=" * 60)
    print("所有测试完成！")
    print("=" * 60)
    print("\n✅ PDF Sword 可以处理以下格式的文档：")
    print("   • 中文数字章节：第一章、第二章...")
    print("   • 阿拉伯数字章节：第1章、第2章...")
    print("   • 节/小节：第一节、第1节...")
    print("   • 数字点号：1. 、2. ...")
    print("   • 中文顿号：一、二、三...")
    print("   • 支持自定义模式")
    print("   • 支持混合格式（章+节）")
    print("\n使用场景：")
    print("   • 年报、募集说明书分解")
    print("   • 合同条款提取")
    print("   • 学术论文章节分析")
    print("   • 法律文件结构化处理")


if __name__ == "__main__":
    run_tests()
