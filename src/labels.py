"""Translate fixed interface labels only. Never substitute inside course or model text."""

from __future__ import annotations

_EN = {
    "虚构示例": "Fictional example",
    "本地原文摘录": "Local excerpts",
    "待处理": "Pending",
    "课程索引": "Course index",
    "已完成": "Completed",
    "失败": "Failed",
    "查找标题、章节或概念": "Filter by title, chapter or concept",
    "查找课程": "Filter lectures",
    "本机 AI": "Local AI",
    "云端 AI": "Cloud AI",
    "仅转写": "Transcript only",
    "历史笔记": "Legacy notes",
    "笔记": "Notes",
    "章节": "Chapter",
    "第 {} 节": "Section {}",
    "定位原句": "Go to the original passage",
    "近似定位，需核对原文": "Approximate match. Check the transcript.",
    "定位本节开头": "Go to chapter start",
    "课堂笔记": "Lecture notes",
    "返回课程": "Back to course",
    "关键概念": "Key concepts",
    "AI 笔记请对照原文。≈ 表示建议位置。": "Check AI notes against the transcript. ≈ marks an approximate match.",
    "章节大纲": "Chapter outline",
    "术语": "Terms",
    "例子": "Examples",
    "待思考": "Open questions",
    "课堂例子": "Worked examples",
    "补充": "Additional notes",
    "自测": "Quiz",
    "收藏": "Saved",
    "收藏原句": "Save passage",
    "移除收藏": "Remove from saved",
    "导出复习单": "Export review sheet",
    "在逐字稿中点击书签，即可把原句和时间存到这里。": "Use a bookmark in the transcript to save a passage and its timestamp here.",
    "收藏保存在当前浏览器，请导出复习单以便留存。": "Bookmarks stay in this browser. Export a text copy to keep them.",
    "浏览器存储不可用，关闭前请导出复习单。": "Storage is unavailable. Export your review sheet before closing this page.",
    "参考答案": "Answer",
    "逐字稿": "Transcript",
    "本节举例": "Examples in this section",
    "继续思考": "Questions for review",
    "本讲要点": "Overview",
    "原章节大纲": "Original chapter outline",
    "原文摘录": "Excerpts",
    "章节笔记": "Chapter notes",
    "点击时间定位原文。≈ 表示近似位置，请结合上下文核对。": "Select a timestamp to read the source. Check approximate matches (≈) in context.",
    "自测掌握进度": "Quiz progress",
    "查看参考答案": "Show answer",
    "我已掌握": "Got it",
    "课程音轨": "Lecture audio",
    "跟读": "Follow",
    "播放速度": "Speed",
    "回到课程": "Back to course",
    "内容为虚构教学示例，逐字稿仅展示节选。": "Fictional lesson with selected transcript excerpts.",
    "AI 笔记和参考答案可能有误，请对照原文核实。": "AI notes and answers can contain errors. Check the transcript.",
    "根据原文自动选句，未调用大语言模型。": "Passages selected locally from the transcript. No language model was used.",
    "本页仅含转写与检索。": "This report contains a searchable transcript.",
    "字幕": "Captions",
    "打开章节目录": "Open chapter list",
    "回到顶部": "Back to top",
    "查找原文": "Search transcript",
    "打印或另存为 PDF": "Print or save as PDF",
    "切换明暗主题": "Toggle dark mode",
    "章节目录": "Chapters",
    "导出 Markdown": "Export Markdown",
    "切换复习视图": "Review sections",
    "清除搜索": "Clear search",
    "返回匹配项": "Back to matches",
    "跨课检索": "Search your lectures",
    "搜索所有课程的标题和逐字稿": "Search all titles and transcripts",
    "检索课程": "Search lectures",
    "请在启用 JavaScript 的浏览器中打开本地索引。": "Enable JavaScript to search the local index.",
    "显示前 3 条，打开本节可搜索全部原文。": "First 3 matches shown. Open this lecture to search the full transcript.",
    "没有匹配的内容，请换个关键词。": "No matches. Try a different keyword.",
    "输入关键词，点击原句打开对应节次和时间。": "Search for a phrase and select a result to open the lecture at that timestamp.",
    "此文件包含完整逐字稿，请保存在本机。": "This file contains full transcripts. Keep it private.",
}


class Labels:
    def __init__(self, language: str = "zh"):
        self.english = language == "en"
        self.lang = "en" if self.english else "zh-CN"

    def __call__(self, label: str) -> str:
        return _EN[label] if self.english else label

    def segments(self, n: int) -> str:
        if self.english:
            return f"{n} passage" + ("" if n == 1 else "s")
        return f"{n} 条转写"

    def lessons(self, n: int) -> str:
        if self.english:
            return f"{n} lecture" + ("" if n == 1 else "s")
        return f"{n} 节笔记"
