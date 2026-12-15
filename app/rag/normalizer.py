"""规则清洗（不依赖大模型，零成本）。

在文档入库前做一次轻量清洗，减少页眉页脚、重复页码等噪声对
向量与关键词检索的干扰。
"""

import re

_PAGE_PATTERNS = [
    re.compile(r"^\s*\d+\s*$"),                   # 单独一行页码
    re.compile(r"^[-—=_]{3,}\s*$"),               # 分割线
    re.compile(r"^\s*第\s*\d+\s*页\s*/?\s*\d*\s*$"),  # 第 X 页 / X / Y
]


def clean_text(text: str) -> str:
    """基础规范化与轻量清洗，不改动正文语义。"""
    text = text.replace("\r\n", "\n").replace("\r", "\n")
    text = re.sub(r"[ \t]+\n", "\n", text)          # 行尾空白
    text = re.sub(r"\n{3,}", "\n\n", text)          # 空行压缩

    lines = text.split("\n")
    cleaned: list[str] = []
    prev_line = ""

    for line in lines:
        stripped = line.strip()

        # 删除纯页码/分割线
        if any(p.match(stripped) for p in _PAGE_PATTERNS):
            continue

        # 删除连续重复的短行（常见页眉页脚）
        if stripped and stripped == prev_line and len(stripped) <= 40:
            continue

        cleaned.append(line)
        prev_line = stripped

    text = "\n".join(cleaned)
    text = re.sub(r"\n{3,}", "\n\n", text).strip()
    return text
