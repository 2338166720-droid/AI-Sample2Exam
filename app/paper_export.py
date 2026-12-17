from __future__ import annotations

import json
import re
from datetime import UTC, datetime
from io import BytesIO
from typing import Any
from xml.sax.saxutils import escape
from zipfile import ZIP_DEFLATED, ZipFile


CONTENT_TYPES = """<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">
  <Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>
  <Default Extension="xml" ContentType="application/xml"/>
  <Override PartName="/word/document.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.document.main+xml"/>
  <Override PartName="/word/styles.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.styles+xml"/>
  <Override PartName="/docProps/core.xml" ContentType="application/vnd.openxmlformats-package.core-properties+xml"/>
  <Override PartName="/docProps/app.xml" ContentType="application/vnd.openxmlformats-officedocument.extended-properties+xml"/>
</Types>
"""

PACKAGE_RELS = """<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">
  <Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="word/document.xml"/>
  <Relationship Id="rId2" Type="http://schemas.openxmlformats.org/package/2006/relationships/metadata/core-properties" Target="docProps/core.xml"/>
  <Relationship Id="rId3" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/extended-properties" Target="docProps/app.xml"/>
</Relationships>
"""

APP_PROPERTIES = """<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<Properties xmlns="http://schemas.openxmlformats.org/officeDocument/2006/extended-properties">
  <Application>AI-Sample2Exam</Application>
</Properties>
"""

STYLES = """<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<w:styles xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">
  <w:style w:type="paragraph" w:default="1" w:styleId="Normal">
    <w:name w:val="Normal"/>
    <w:rPr>
      <w:rFonts w:ascii="Times New Roman" w:eastAsia="SimSun"/>
      <w:sz w:val="22"/>
    </w:rPr>
    <w:pPr><w:spacing w:after="120" w:line="360" w:lineRule="auto"/></w:pPr>
  </w:style>
  <w:style w:type="paragraph" w:styleId="Title">
    <w:name w:val="Title"/>
    <w:basedOn w:val="Normal"/>
    <w:rPr><w:rFonts w:eastAsia="SimHei"/><w:b/><w:sz w:val="36"/></w:rPr>
    <w:pPr><w:jc w:val="center"/><w:spacing w:after="240"/></w:pPr>
  </w:style>
  <w:style w:type="paragraph" w:styleId="Heading1">
    <w:name w:val="heading 1"/>
    <w:basedOn w:val="Normal"/>
    <w:rPr><w:rFonts w:eastAsia="SimHei"/><w:b/><w:sz w:val="28"/></w:rPr>
    <w:pPr><w:spacing w:before="240" w:after="120"/><w:keepNext/></w:pPr>
  </w:style>
</w:styles>
"""


def _now() -> str:
    return datetime.now(UTC).replace(microsecond=0).isoformat()


def sanitize_filename(value: str, fallback: str = "408-paper") -> str:
    cleaned = re.sub(r'[\\/:*?"<>|\r\n\t]+', "_", value).strip(" ._")
    return cleaned[:80] or fallback


def _run(text: str, bold: bool = False) -> str:
    props = "<w:rPr><w:b/></w:rPr>" if bold else ""
    return f'<w:r>{props}<w:t xml:space="preserve">{escape(text)}</w:t></w:r>'


def _paragraph(
    text: str = "",
    *,
    bold: bool = False,
    align: str | None = None,
    style: str | None = None,
    indent: bool = False,
) -> str:
    props: list[str] = []
    if style:
        props.append(f'<w:pStyle w:val="{style}"/>')
    if align:
        props.append(f'<w:jc w:val="{align}"/>')
    if indent:
        props.append('<w:ind w:firstLineChars="200"/>')
    paragraph_props = f"<w:pPr>{''.join(props)}</w:pPr>" if props else ""
    content = "<w:r><w:br/></w:r>".join(_run(part, bold) for part in text.splitlines()) if text else ""
    return f"<w:p>{paragraph_props}{content}</w:p>"


def _question_type_label(question_type: str) -> str:
    return {
        "单选题": "单项选择题",
        "single_choice": "单项选择题",
        "综合应用题": "综合应用题",
        "multiple_choice": "单项选择题",
        "programming": "程序设计题",
    }.get(question_type, question_type or "题目")


def build_docx(
    paper: dict[str, Any],
    details: list[dict[str, Any]],
    *,
    include_answers: bool = False,
    include_rubric: bool = False,
) -> bytes:
    title = paper.get("title") or "408 智能组卷试卷"
    result = paper.get("result") or {}
    parameters = paper.get("parameters") or {}
    score_per_type = parameters.get("score_per_type") or {}
    paragraphs = [
        _paragraph(title, style="Title"),
        _paragraph(
            "总分：{0}    题量：{1}    建议时长：{2} 分钟".format(
                result.get("total_score_actual", parameters.get("total_score", "")),
                result.get("question_count_actual", len(details)),
                parameters.get("time_limit", ""),
            ),
            align="center",
        ),
        _paragraph("注意事项：请将答案填写在指定位置；综合题须写出必要推导过程。"),
        _paragraph("一、试题", style="Heading1"),
    ]

    current_type = None
    number = 0
    for detail in details:
        number += 1
        question_type = detail.get("question_type") or "题目"
        if question_type != current_type:
            current_type = question_type
            paragraphs.append(
                _paragraph(
                    _question_type_label(question_type),
                    bold=True,
                )
            )
        normalized_type = (
            "单选题"
            if question_type in {"single_choice", "multiple_choice", "单选题"}
            else "综合应用题"
            if question_type in {"short_answer", "综合应用题"}
            else question_type
        )
        score = score_per_type.get(normalized_type, score_per_type.get("单选题", 2))
        paragraphs.append(
            _paragraph(
                f"{number}. （{score} 分）{detail.get('stem_text', '')}",
                indent=True,
            )
        )
        for option in detail.get("options") or []:
            paragraphs.append(
                _paragraph(
                    f"{option.get('label', '')}. {option.get('text', '')}",
                    indent=True,
                )
            )
        for resource in detail.get("image_resources") or []:
            paragraphs.append(
                _paragraph(
                    f"[题目配图：{resource.get('path', '')}]",
                    indent=True,
                )
            )

    if include_answers:
        paragraphs.append(_paragraph("二、参考答案与解析", style="Heading1"))
        for index, detail in enumerate(details, start=1):
            paragraphs.append(
                _paragraph(
                    f"{index}. 答案：{detail.get('answer', '')}",
                    bold=True,
                )
            )
            explanation = detail.get("explanation_text", "")
            if explanation:
                paragraphs.append(_paragraph(explanation, indent=True))
            if include_rubric and not detail.get("options"):
                paragraphs.append(
                    _paragraph(
                        "评分要点：答案应覆盖关键概念、推导过程和结论；表述等价且逻辑完整即可得分。",
                        indent=True,
                    )
                )

    body = "".join(paragraphs)
    section = (
        "<w:sectPr>"
        '<w:pgSz w:w="11906" w:h="16838"/>'
        '<w:pgMar w:top="1440" w:right="1440" w:bottom="1440" w:left="1440" '
        'w:header="720" w:footer="720" w:gutter="0"/>'
        "</w:sectPr>"
    )
    document = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">'
        f"<w:body>{body}{section}</w:body></w:document>"
    )
    core = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<cp:coreProperties '
        'xmlns:cp="http://schemas.openxmlformats.org/package/2006/metadata/core-properties" '
        'xmlns:dc="http://purl.org/dc/elements/1.1/">'
        f"<dc:title>{escape(title)}</dc:title>"
        "<dc:creator>AI-Sample2Exam</dc:creator>"
        f'<dcterms:created xmlns:dcterms="http://purl.org/dc/terms/" '
        f'xsi:type="dcterms:W3CDTF" xmlns:xsi="http://www.w3.org/2001/XMLSchema-instance">'
        f"{escape(_now())}</dcterms:created>"
        "</cp:coreProperties>"
    )

    stream = BytesIO()
    with ZipFile(stream, "w", ZIP_DEFLATED) as package:
        package.writestr("[Content_Types].xml", CONTENT_TYPES)
        package.writestr("_rels/.rels", PACKAGE_RELS)
        package.writestr("word/document.xml", document)
        package.writestr("word/styles.xml", STYLES)
        package.writestr("docProps/core.xml", core)
        package.writestr("docProps/app.xml", APP_PROPERTIES)
    return stream.getvalue()


def build_json(
    paper: dict[str, Any],
    details: list[dict[str, Any]],
    *,
    include_answers: bool = False,
    include_rubric: bool = False,
) -> bytes:
    exported_questions = []
    answer_rows = []
    hidden_fields = {
        "answer",
        "explanation_text",
        "source_url",
        "source",
        "source_type",
        "generation_status",
        "validation_status",
        "is_placeholder",
        "generation_trace",
        "review_status",
        "review_decision",
        "seed_priority",
        "difficulty_source",
        "bloom_level_source",
    }
    for detail in details:
        question = {
            key: value
            for key, value in detail.items()
            if key not in hidden_fields
        }
        exported_questions.append(question)
        if include_answers:
            answer = {
                "question_id": detail.get("question_id"),
                "answer": detail.get("answer"),
                "explanation": detail.get("explanation_text"),
            }
            if include_rubric and not detail.get("options"):
                answer["rubric"] = "按关键概念、推导过程与结论完整性评分。"
            answer_rows.append(answer)
    payload = {
        "exported_at": _now(),
        "paper": {
            "paper_id": paper.get("paper_id"),
            "title": paper.get("title"),
            "generation_job_id": (paper.get("result") or {}).get("generation_job_id"),
            "upload_id": (paper.get("result") or {}).get("upload_id"),
            "analysis_id": (paper.get("result") or {}).get("analysis_id"),
            "parameters": paper.get("parameters"),
            "result_summary": {
                key: (paper.get("result") or {}).get(key)
                for key in (
                    "question_count_actual",
                    "total_score_actual",
                    "actual_subject_distribution",
                    "actual_type_distribution",
                    "knowledge_coverage",
                    "coverage_rate",
                    "irt_difficulty_distribution",
                    "calibration_methods",
                )
            },
            "constraint_report": (paper.get("result") or {}).get("constraint_report", []),
        },
        "questions": exported_questions,
    }
    if include_answers:
        payload["answers"] = answer_rows
    return json.dumps(payload, ensure_ascii=False, indent=2).encode("utf-8")
