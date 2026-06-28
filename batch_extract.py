#!/usr/bin/env python3
"""Batch-extract fields from multiple PDFs using the same config."""

import json
import sys
from pathlib import Path

from pdf_extractor.extractor import (
    PDFFieldExtractor,
    fields_to_markdown,
)


def batch_extract(pdf_dir: str, config_path: str, output_dir: str = "output"):
    with open(config_path) as f:
        config = json.load(f)

    pdf_files = sorted(Path(pdf_dir).glob("*.pdf"))
    if not pdf_files:
        print(f"No PDFs found in {pdf_dir}")
        return

    print(f"Found {len(pdf_files)} PDFs to process")

    for pdf_path in pdf_files:
        stem = pdf_path.stem
        doc_output = Path(output_dir) / stem
        print(f"\nProcessing: {pdf_path.name}")

        try:
            with PDFFieldExtractor(str(pdf_path), output_dir=str(doc_output)) as ext:
                fields = {}
                snapshots = {}

                for field_cfg in config.get("fields", []):
                    name = field_cfg["name"]
                    page = field_cfg.get("page", 0)
                    if page >= ext.list_pages():
                        continue
                    bbox = tuple(field_cfg["bbox"]) if "bbox" in field_cfg else None
                    fields[name] = ext.extract_text_field(page, name, bbox=bbox)

                for snap_cfg in config.get("snapshots", []):
                    name = snap_cfg["name"]
                    page = snap_cfg.get("page", 0)
                    if page >= ext.list_pages():
                        continue
                    bbox = tuple(snap_cfg["bbox"]) if "bbox" in snap_cfg else None
                    dpi = snap_cfg.get("dpi", 200)
                    snapshots[name] = ext.extract_snapshot(page, f"{stem}_{name}", bbox=bbox, dpi=dpi)

                md = fields_to_markdown(fields, snapshots, title=stem)
                md_path = doc_output / f"{stem}.md"
                md_path.parent.mkdir(parents=True, exist_ok=True)
                md_path.write_text(md)
                print(f"  -> {md_path}")

        except Exception as e:
            print(f"  ERROR: {e}")

    print(f"\nDone. Results in: {output_dir}/")


if __name__ == "__main__":
    if len(sys.argv) < 3:
        print("Usage: python batch_extract.py <pdf_directory> <config.json> [output_dir]")
        sys.exit(1)

    pdf_dir = sys.argv[1]
    config_path = sys.argv[2]
    out_dir = sys.argv[3] if len(sys.argv) > 3 else "output"
    batch_extract(pdf_dir, config_path, out_dir)
