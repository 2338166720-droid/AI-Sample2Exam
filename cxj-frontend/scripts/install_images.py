#!/usr/bin/env python3
"""Install only image files referenced by the frozen 408 question bank."""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
import zipfile
from pathlib import Path, PurePosixPath


SCRIPT_DIR = Path(__file__).resolve().parent
REPO_ROOT = SCRIPT_DIR.parents[1]
DATA_ROOT = REPO_ROOT / "data" / "frozen" / "408"
QUESTION_FILE = DATA_ROOT / "question_bank_v3" / "408_question_bank_v3.jsonl"
DEFAULT_TARGET = DATA_ROOT / "images"
DEFAULT_MANIFEST = DATA_ROOT / "images_manifest.csv"
DEFAULT_REPORT = REPO_ROOT / "cxj-frontend" / "docs" / "image-resource-report.md"


def load_refs(question_file: Path) -> list[str]:
    rows = [
        json.loads(line)
        for line in question_file.read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]
    return sorted(
        {
            str(image)
            for row in rows
            for image in (row.get("images") or [])
            if image
        }
    )


def validate_signature(path: Path) -> str:
    header = path.read_bytes()[:12]
    if header.startswith(b"\x89PNG\r\n\x1a\n"):
        return "image/png"
    if header.startswith(b"\xff\xd8"):
        return "image/jpeg"
    raise ValueError(f"Unsupported or invalid image signature: {path}")


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--zip", required=True, type=Path)
    parser.add_argument("--target", default=DEFAULT_TARGET, type=Path)
    parser.add_argument("--manifest", default=DEFAULT_MANIFEST, type=Path)
    parser.add_argument("--report", default=DEFAULT_REPORT, type=Path)
    args = parser.parse_args()

    refs = load_refs(QUESTION_FILE)
    args.target.mkdir(parents=True, exist_ok=True)
    args.manifest.parent.mkdir(parents=True, exist_ok=True)
    args.report.parent.mkdir(parents=True, exist_ok=True)

    installed: list[dict[str, str | int]] = []
    missing: list[str] = []
    with zipfile.ZipFile(args.zip) as archive:
        names = {
            item.filename
            for item in archive.infolist()
            if not item.is_dir()
        }
        for reference in refs:
            pure = PurePosixPath(reference)
            if pure.is_absolute() or ".." in pure.parts or not reference.startswith("images/"):
                raise ValueError(f"Unsafe image reference: {reference}")

            source_name = reference
            source_kind = "original"
            if pure.suffix.lower() == ".svg":
                source_name = str(pure.with_suffix(".png"))
                source_kind = "png_preview"
            if source_name not in names:
                missing.append(source_name)
                continue

            data = archive.read(source_name)
            if not data:
                raise ValueError(f"Empty image: {source_name}")
            installed_name = PurePosixPath(source_name).name
            target_path = args.target / installed_name
            target_path.write_bytes(data)
            media_type = validate_signature(target_path)
            installed.append(
                {
                    "canonical_ref": reference,
                    "installed_file": installed_name,
                    "source_kind": source_kind,
                    "media_type": media_type,
                    "size_bytes": len(data),
                    "sha256": hashlib.sha256(data).hexdigest(),
                }
            )

    if missing:
        raise RuntimeError(f"Missing referenced images: {missing[:20]}")

    with args.manifest.open("w", encoding="utf-8-sig", newline="") as handle:
        writer = csv.DictWriter(
            handle,
            fieldnames=[
                "canonical_ref",
                "installed_file",
                "source_kind",
                "media_type",
                "size_bytes",
                "sha256",
            ],
        )
        writer.writeheader()
        writer.writerows(installed)

    total_bytes = sum(int(item["size_bytes"]) for item in installed)
    args.report.write_text(
        "\n".join(
            [
                "# 图片资源安装报告",
                "",
                f"- 题库引用数：{len(refs)}",
                f"- 已安装数：{len(installed)}",
                f"- 缺失数：{len(missing)}",
                f"- 安装大小：{total_bytes / 1024 / 1024:.2f} MB",
                "- SVG 处理方式：不直接发布 SVG，改用同目录 PNG 预览。",
                "- 未引用文件：不安装，包括 `2025_3_sol.png` 等答案图。",
                "- 映射清单：`data/frozen/408/images_manifest.csv`。",
                "- 媒体质量：PNG 预览可能保留来源水印，正式演示前需抽查或替换。",
                "",
            ]
        ),
        encoding="utf-8",
    )
    print(
        json.dumps(
            {
                "references": len(refs),
                "installed": len(installed),
                "missing": len(missing),
                "total_mb": round(total_bytes / 1024 / 1024, 2),
            },
            ensure_ascii=False,
        )
    )


if __name__ == "__main__":
    main()
