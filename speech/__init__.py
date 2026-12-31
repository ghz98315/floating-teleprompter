"""第二阶段：语音跟随模块（第一阶段仅保留目录与接口占位，不实现任何逻辑）。

计划文件：
- speech_engine.py    Faster-Whisper 语音识别（CPU 优先，可选 GPU）
- text_matcher.py     RapidFuzz 文本匹配
- speech_controller.py 连续识别结果 -> 段落定位 -> ScrollController.scroll_to_block()

第一阶段不引入 rapidfuzz / faster-whisper 依赖。
"""
