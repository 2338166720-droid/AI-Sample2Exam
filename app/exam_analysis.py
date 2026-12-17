"""样例卷文件文本提取（PDF / DOCX）。"""
from __future__ import annotations

import re
from pathlib import Path

from utils.windows_ocr import ocr_pdf


def _question_marker_count(text: str) -> int:
    return len(
        re.findall(
            r"(?m)^[ \t]*(?:第[ \t]*\d{1,3}[ \t]*题|\d{1,3}[ \t]*[.．、\)）])",
            text,
        )
    )


def _should_try_ocr(text: str) -> bool:
    clean_text = text.strip()
    if not clean_text:
        return True
    cjk_count = len(re.findall(r"[\u4e00-\u9fff]", clean_text))
    cid_count = clean_text.count("(cid:")
    question_count = _question_marker_count(clean_text)
    return cid_count >= 10 or cjk_count < 50 or question_count < 3


def _text_quality(text: str) -> tuple[int, int, int]:
    clean_text = text.strip()
    return (
        len(re.findall(r"[\u4e00-\u9fff]", clean_text)),
        _question_marker_count(clean_text),
        -clean_text.count("(cid:"),
    )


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
            extracted_text = "\n".join(chunks)
            text = extracted_text
            if _should_try_ocr(text):
                try:
                    ocr_text = ocr_pdf(path)
                    if _text_quality(ocr_text) > _text_quality(extracted_text):
                        text = ocr_text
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
