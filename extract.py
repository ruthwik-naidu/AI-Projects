#!/usr/bin/env python3
"""
PDF Field Extractor — Extract specific fields and snapshots from PDFs into Markdown.

Usage:
    # Step 1: Preview a PDF to find field positions
    python extract.py preview invoice.pdf

    # Step 2: Extract using a config file
    python extract.py extract invoice.pdf --config config.json

    # Step 3: Or extract interactively with command-line args
    python extract.py extract invoice.pdf \
        --fields "Invoice Number" "Date" "Total Amount" \
        --snapshot-regions "signature:0:100,500,400,600" \
        --output report.md
"""

import argparse
import json
import sys
from pathlib import Path

from pdf_extractor.extractor import (
    PDFFieldExtractor,
    fields_to_markdown,
    table_to_markdown,
)


def cmd_preview(args):
    with PDFFieldExtractor(args.pdf) as ext:
        pages = range(ext.list_pages()) if args.page is None else [args.page]
        for p in pages:
            ext.preview_page(p)
            print()


def cmd_extract(args):
    output_dir = args.output_dir or "output"

    if args.config:
        with open(args.config) as f:
            config = json.load(f)
    else:
        config = build_config_from_args(args)

    with PDFFieldExtractor(args.pdf, output_dir=output_dir) as ext:
        fields = {}
        snapshots = {}

        for field_cfg in config.get("fields", []):
            name = field_cfg["name"]
            page = field_cfg.get("page", 0)
            bbox = tuple(field_cfg["bbox"]) if "bbox" in field_cfg else None
            value = ext.extract_text_field(page, name, bbox=bbox)
            fields[name] = value

        for snap_cfg in config.get("snapshots", []):
            name = snap_cfg["name"]
            page = snap_cfg.get("page", 0)
            bbox = tuple(snap_cfg["bbox"]) if "bbox" in snap_cfg else None
            dpi = snap_cfg.get("dpi", 200)
            path = ext.extract_snapshot(page, name, bbox=bbox, dpi=dpi)
            snapshots[name] = path

        for img_cfg in config.get("embedded_images", []):
            page = img_cfg.get("page", 0)
            prefix = img_cfg.get("prefix", f"page{page}")
            paths = ext.extract_embedded_images(page, prefix)
            for i, p in enumerate(paths):
                snapshots[f"{prefix}_image_{i}"] = p

        for tbl_cfg in config.get("tables", []):
            page = tbl_cfg.get("page", 0)
            table_idx = tbl_cfg.get("index", 0)
            table_data = ext.extract_table(page, table_idx)
            if table_data and len(table_data) > 1:
                label = tbl_cfg.get("name", f"Table (page {page})")
                fields[label] = "\n\n" + table_to_markdown(table_data[0], table_data[1:])

        title = config.get("title", Path(args.pdf).stem)
        md_content = fields_to_markdown(fields, snapshots, title=title)

        output_file = Path(output_dir) / config.get("output_file", "extracted.md")
        output_file.parent.mkdir(parents=True, exist_ok=True)
        output_file.write_text(md_content)
        print(f"Markdown saved to: {output_file}")
        print(f"Images saved to:   {Path(output_dir) / 'images'}")


def build_config_from_args(args) -> dict:
    config: dict = {"fields": [], "snapshots": [], "embedded_images": [], "tables": []}

    for label in (args.fields or []):
        config["fields"].append({"name": label, "page": args.page or 0})

    for region in (args.snapshot_regions or []):
        parts = region.split(":")
        name = parts[0]
        page = int(parts[1]) if len(parts) > 1 else 0
        bbox = [float(x) for x in parts[2].split(",")] if len(parts) > 2 else None
        entry = {"name": name, "page": page}
        if bbox:
            entry["bbox"] = bbox
        config["snapshots"].append(entry)

    if args.extract_images:
        pages = range(args.page or 0, (args.page or 0) + 1)
        for p in pages:
            config["embedded_images"].append({"page": p})

    if args.extract_tables:
        config["tables"].append({"page": args.page or 0, "name": "Table"})

    if args.output:
        config["output_file"] = args.output

    return config


def main():
    parser = argparse.ArgumentParser(
        description="Extract fields and snapshots from PDFs into Markdown"
    )
    sub = parser.add_subparsers(dest="command", required=True)

    # preview
    p_preview = sub.add_parser("preview", help="Preview PDF text with positions")
    p_preview.add_argument("pdf", help="Path to the PDF file")
    p_preview.add_argument("--page", type=int, default=None, help="Page number (0-based)")

    # extract
    p_extract = sub.add_parser("extract", help="Extract fields and snapshots")
    p_extract.add_argument("pdf", help="Path to the PDF file")
    p_extract.add_argument("--config", help="JSON config file defining what to extract")
    p_extract.add_argument("--fields", nargs="+", help="Field labels to search for")
    p_extract.add_argument(
        "--snapshot-regions",
        nargs="+",
        help="Snapshot regions as name:page:x0,y0,x1,y1",
    )
    p_extract.add_argument("--extract-images", action="store_true", help="Extract embedded images")
    p_extract.add_argument("--extract-tables", action="store_true", help="Extract tables")
    p_extract.add_argument("--page", type=int, default=None, help="Page number (0-based)")
    p_extract.add_argument("--output", help="Output markdown filename")
    p_extract.add_argument("--output-dir", default="output", help="Output directory")

    args = parser.parse_args()
    if args.command == "preview":
        cmd_preview(args)
    elif args.command == "extract":
        cmd_extract(args)


if __name__ == "__main__":
    main()
