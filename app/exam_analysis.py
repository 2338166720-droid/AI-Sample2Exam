"""样例卷文件文本提取（PDF / DOCX）。"""
from __future__ import annotations

from pathlib import Path

from utils.windows_ocr import ocr_pdf


def extract_text_from_file(path: Path) -> str:
    """根据文件后缀提取纯文本；无法解析时抛出 ValueError，不返回 500。"""
    suffix = path.suffix.lower()
    if not path.exists():
        raise ValueError("上传的样卷文件不存在")
    if suffix == ".pdf":
        try:
            import pdfplumber

            chunks: list[str] = []
            with pdfplumber.open(str(path)) as pdf:
                for page in pdf.pages:
                    chunks.append(page.extract_text() or "")
            text = "\n".join(chunks)
            if len(text.replace("\n", "").replace(" ", "").strip()) < 200:
                try:
                    text = ocr_pdf(path)
                except Exception:
                    pass
        except Exception as exc:
            raise ValueError(f"PDF 文本提取失败：{exc}") from exc
    elif suffix == ".docx":
        try:
            from docx import Document

            document = Document(str(path))
            chunks = [paragraph.text for paragraph in document.paragraphs]
            for table in document.tables:
                for row in table.rows:
                    for cell in row.cells:
                        for paragraph in cell.paragraphs:
                            chunks.append(paragraph.text)
            text = "\n".join(chunks)
        except Exception as exc:
            raise ValueError(f"DOCX 文本提取失败：{exc}") from exc
    else:
        raise ValueError("仅支持 PDF 或 DOCX 样卷文件")
    text = text.replace("\r\n", "\n").replace("\r", "\n").strip()
    if len(text.replace("\n", "").strip()) == 0:
        raise ValueError("未能从样卷中提取有效文本，请检查文件内容")
    return text
