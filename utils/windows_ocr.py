from __future__ import annotations

import subprocess
import tempfile
from pathlib import Path

import pypdfium2 as pdfium


_SCRIPT_PATH = Path(__file__).with_name("windows_ocr.ps1")
_PAGE_MARKERS = {"1 / 12", "2 / 12"}


def _run_page_ocr(image_path: Path, language_tag: str) -> str:
    result = subprocess.run(
        [
            "powershell",
            "-NoProfile",
            "-ExecutionPolicy",
            "Bypass",
            "-File",
            str(_SCRIPT_PATH),
            str(image_path),
            language_tag,
        ],
        capture_output=True,
        text=True,
        encoding="utf-8",
        check=True,
    )
    return result.stdout.strip()


def _ocr_image(image_path: Path, language_tag: str) -> str:
    text = _run_page_ocr(image_path, language_tag)
    return text.strip()


def _ocr_two_columns(
    image: object,
    temp_dir: Path,
    page_index: int,
    language_tag: str,
) -> str:
    """OCR a scanned page column by column; full-page OCR mixes two columns."""
    width, height = image.size
    overlap = max(16, int(width * 0.02))
    pieces: list[str] = []
    boxes = (
        (0, 0, min(width, int(width * 0.55)), height),
        (max(0, int(width * 0.45) - overlap), 0, width, height),
    )
    for side, box in enumerate(boxes):
        image_path = temp_dir / f"page-{page_index + 1:03d}-{side}.png"
        image.crop(box).save(image_path)
        text = _ocr_image(image_path, language_tag)
        if text:
            pieces.append(text)
    return "\n".join(pieces).strip()


def ocr_pdf(path: Path, *, language_tag: str = "zh-Hans-CN", scale: float = 3.0) -> str:
    path = Path(path)
    document = pdfium.PdfDocument(str(path))
    chunks: list[str] = []
    with tempfile.TemporaryDirectory(prefix="sample2exam-ocr-") as temp_dir:
        for index, page in enumerate(document):
            image_path = Path(temp_dir) / f"page-{index + 1:03d}.png"
            image = page.render(scale=scale).to_pil().convert("RGB")
            image.save(image_path)
            text = _ocr_two_columns(image, Path(temp_dir), index, language_tag)
            if text:
                chunks.append(text)
    return "\n".join(chunks).strip()
