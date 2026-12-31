# -*- coding: utf-8 -*-
"""语音识别文本 -> 逐字稿段落定位单元测试（TextMatcher）。"""
import unittest

from speech.text_matcher import MatchResult, TextMatcher, normalize_text

_TOPICS = [
    "开场问候", "项目背景", "整体目标", "用户需求", "核心功能", "界面设计", "交互流程",
    "数据结构", "配置管理", "快捷键", "悬浮窗口", "文字编辑", "排版样式", "字体设置",
    "行距调节", "段距调节", "字距调节", "透明度", "背景颜色", "文字颜色", "窗口置顶",
    "位置记忆", "最近文件", "自动保存", "撤销重做", "语音识别", "麦克风采集", "模型加载",
    "文本匹配", "段落定位", "平滑滚动", "速度控制", "鼠标穿透", "录制隐藏", "屏幕捕获",
    "阅读位置", "性能优化", "内存占用", "异常处理", "测试验收",
]


def _paragraphs(n: int = 40) -> list[str]:
    return [
        f"第{i + 1}段，{_TOPICS[i % len(_TOPICS)]}，这一部分我们需要说明编号{i + 1}的具体安排以及注意事项。"
        for i in range(n)
    ]


class TestNormalize(unittest.TestCase):
    def test_punctuation_fullwidth_and_traditional(self):
        self.assertEqual(normalize_text("ＡＢＣ１２３，測試！"), "abc123测试")
        self.assertEqual(normalize_text("  Hello, World! 你好。 "), "helloworld你好")
        self.assertEqual(normalize_text(""), "")
        self.assertEqual(normalize_text("，。！？"), "")

    def test_traditional_to_simplified(self):
        self.assertEqual(normalize_text("語音跟隨"), normalize_text("语音跟随"))


class TestTextMatcher(unittest.TestCase):
    def setUp(self):
        self.paras = _paragraphs(40)
        self.m = TextMatcher(self.paras)

    def test_index_and_block_at(self):
        self.assertEqual(self.m.count, 40)
        self.assertEqual(self.m.block_at(0), 0)
        self.assertEqual(self.m.block_at(10**9), 39)
        self.assertEqual(self.m.block_at(-5), 0)
        # 段首字符位置映射到对应段落
        self.assertEqual(self.m.block_at(self.m.starts[5]), 5)
        self.assertEqual(self.m.block_at(self.m.ends[5] - 1), 5)

    def test_empty_matcher(self):
        m = TextMatcher([])
        self.assertEqual(m.count, 0)
        self.assertIsNone(m.locate("任何内容"))
        self.assertEqual(m.block_at(100), 0)

    def test_exact_paragraph_locate(self):
        text = self.paras[7]
        res = self.m.locate(text, anchor=0, radius=40)
        self.assertIsInstance(res, MatchResult)
        self.assertEqual(res.block, 7)
        self.assertGreaterEqual(res.score, 95.0)
        self.assertFalse(res.is_global)  # 在局部范围内命中
        self.assertGreater(res.query_len, 0)
        # 局部窗口不含目标段落时走全局匹配
        res2 = self.m.locate(text, anchor=0, radius=2)
        self.assertIsNotNone(res2)
        self.assertEqual(res2.block, 7)
        self.assertTrue(res2.is_global)

    def test_tail_query_anchored_local(self):
        # 识别结果通常只有最近说出的半句/一句：取段落尾部片段，锚点附近应命中本段
        full = normalize_text(self.paras[12])
        tail = full[-16:]
        res = self.m.locate(tail, anchor=12, radius=40)
        self.assertIsNotNone(res)
        self.assertEqual(res.block, 12)
        self.assertFalse(res.is_global)
        self.assertGreaterEqual(res.score, 88.0)

    def test_local_match_not_global_when_score_lower(self):
        # 附近段落与远处段落文本相近时，不应无缘无故跳到远处
        paras = [f"重复内容测试第{i}段，这是一段用于检测局部优先的文本。" for i in range(30)]
        m = TextMatcher(paras)
        res = m.locate("这是一段用于检测局部优先的文本", anchor=5, radius=40)
        self.assertIsNotNone(res)
        # 局部范围内命中，block 应位于 anchor 附近而非 0
        self.assertGreaterEqual(res.block, 3)
        self.assertFalse(res.is_global)

    def test_global_jump_when_out_of_local_range(self):
        distinct = [
            "春风拂面花开满园香气扑鼻而来",
            "夏日炎炎蝉鸣阵阵树荫下乘凉",
            "秋高气爽枫叶染红山间小路",
            "冬雪纷飞炉火温暖围坐夜谈",
            "清晨薄雾笼罩湖面渔舟轻荡",
            "午后阳光洒落书页茶香四溢",
            "傍晚余晖映照归途行人匆匆",
            "深夜星空璀璨虫鸣伴人入梦",
            "老街石桥流水潺潺岁月静好",
            "新城高楼灯火通明车水马龙",
            "远山层林尽染云海翻涌如潮",
            "近水碧波荡漾白鹭翩然起舞",
            "田野麦浪金黄农人笑逐颜开",
            "果园枝头挂满沉甸果实累累",
            "海港轮船汽笛长鸣启航远行",
            "山谷溪流蜿蜒曲折清澈见底",
        ]
        m = TextMatcher(distinct)
        target = distinct[12]
        res = m.locate(target, anchor=1, radius=5, allow_global=True)
        self.assertIsNotNone(res)
        self.assertEqual(res.block, 12)
        self.assertTrue(res.is_global)
        # 禁用全局时，半径外无法命中
        res2 = m.locate(target, anchor=1, radius=5, allow_global=False)
        self.assertIsNone(res2)
        # 局部锚点靠近目标时应直接局部命中
        res3 = m.locate(target, anchor=11, radius=5, allow_global=False)
        self.assertIsNotNone(res3)
        self.assertEqual(res3.block, 12)
        self.assertFalse(res3.is_global)

    def test_digit_boundary_no_false_jump(self):
        # 回归：说“编号是3”不能匹配到“编号是39”所在段
        paras = [f"第{i}段：编号是{i}，接下来是其他说明内容。" for i in range(1, 45)]
        m = TextMatcher(paras)
        res = m.locate("编号是3", anchor=2, radius=40)
        self.assertIsNotNone(res)
        self.assertEqual(res.block, 2)
        self.assertNotEqual(res.block, 38)
        # 说“编号是39”向上清锚点时，应定位到第 39 段（索引 38）
        res2 = m.locate("编号是39", anchor=1, radius=5)
        self.assertIsNotNone(res2)
        self.assertEqual(res2.block, 38)
        self.assertGreaterEqual(res2.score, 88.0)

    def test_short_query_or_garbage_returns_none(self):
        self.assertIsNone(self.m.locate("啊"))
        self.assertIsNone(self.m.locate(""))
        res = self.m.locate("完全无关的外星语言xyz", anchor=0, min_score=80)
        self.assertTrue(res is None or res.score < 80)

    def test_query_with_punctuation_and_traditional(self):
        text = self.paras[15].replace("，", " ").replace("。", "！")
        res = self.m.locate(text, anchor=15, radius=40)
        self.assertIsNotNone(res)
        self.assertEqual(res.block, 15)

    def test_allow_global_false_returns_local(self):
        full = normalize_text(self.paras[20])
        res = self.m.locate(full[-14:], anchor=20, radius=10, allow_global=False)
        self.assertIsNotNone(res)
        self.assertFalse(res.is_global)
        self.assertEqual(res.block, 20)


if __name__ == "__main__":
    unittest.main()
