"""飞书云文档（Docx）写入子能力。

    from connectors.feishu.docx import FeishuDocxClient
"""

from connectors.feishu.docx.client import FeishuDocxClient
from capabilities.formatting.markdown import html_to_markdown, to_markdown

__all__ = ["FeishuDocxClient", "html_to_markdown", "to_markdown"]
