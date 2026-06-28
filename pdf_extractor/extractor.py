import os
import re
from pathlib import Path

import fitz
import pdfplumber
from PIL import Image


class PDFFieldExtractor:
    """Extract specific text fields and image snapshots from PDFs into Markdown."""

    def __init__(self, pdf_path: str, output_dir: str = "output"):
        self.pdf_path = Path(pdf_path)
        self.output_dir = Path(output_dir)
        self.images_dir = self.output_dir / "images"
        self.images_dir.mkdir(parents=True, exist_ok=True)
        self._plumber = pdfplumber.open(str(self.pdf_path))
        self._fitz_doc = fitz.open(str(self.pdf_path))

    def close(self):
        self._plumber.close()
        self._fitz_doc.close()

    def __enter__(self):
        return self

    def __exit__(self, *args):
        self.close()

    def list_pages(self) -> int:
        return len(self._plumber.pages)

    def extract_text_field(
        self, page_num: int, label: str, bbox: tuple[float, float, float, float] | None = None
    ) -> str | None:
        """Extract a text field from a page.

        Args:
            page_num: 0-based page index.
            label: If bbox is None, searches for text following this label on the page.
            bbox: Optional (x0, y0, x1, y1) bounding box in PDF points to crop text from.
        """
        page = self._plumber.pages[page_num]

        if bbox:
            cropped = page.crop(bbox)
            return cropped.extract_text()

        full_text = page.extract_text() or ""
        for line in full_text.split("\n"):
            if label.lower() in line.lower():
                parts = re.split(re.escape(label), line, flags=re.IGNORECASE, maxsplit=1)
                if len(parts) > 1:
                    value = parts[1].strip().lstrip(":").strip()
                    if value:
                        return value
                idx = full_text.find(line)
                remaining = full_text[idx + len(line):].strip()
                if remaining:
                    return remaining.split("\n")[0].strip()
        return None

    def extract_all_text(self, page_num: int) -> str:
        """Get all text from a page."""
        return self._plumber.pages[page_num].extract_text() or ""

    def extract_table(self, page_num: int, table_index: int = 0) -> list[list[str]] | None:
        """Extract a table from a page. Returns list of rows."""
        tables = self._plumber.pages[page_num].extract_tables()
        if tables and table_index < len(tables):
            return tables[table_index]
        return None

    def extract_snapshot(
        self,
        page_num: int,
        name: str,
        bbox: tuple[float, float, float, float] | None = None,
        dpi: int = 200,
    ) -> str:
        """Render a page region as an image and save it.

        Args:
            page_num: 0-based page index.
            name: Filename stem for the saved image.
            bbox: Optional (x0, y0, x1, y1) region in PDF points. None = full page.
            dpi: Resolution for rendering.

        Returns:
            Relative path to the saved image (for use in Markdown).
        """
        page = self._fitz_doc[page_num]
        zoom = dpi / 72
        mat = fitz.Matrix(zoom, zoom)

        if bbox:
            clip = fitz.Rect(*bbox)
            pix = page.get_pixmap(matrix=mat, clip=clip)
        else:
            pix = page.get_pixmap(matrix=mat)

        img_filename = f"{name}.png"
        img_path = self.images_dir / img_filename
        pix.save(str(img_path))
        return f"images/{img_filename}"

    def extract_embedded_images(self, page_num: int, name_prefix: str) -> list[str]:
        """Extract all embedded images from a page.

        Returns:
            List of relative paths to saved images.
        """
        page = self._fitz_doc[page_num]
        image_list = page.get_images(full=True)
        paths = []

        for i, img_info in enumerate(image_list):
            xref = img_info[0]
            base_image = self._fitz_doc.extract_image(xref)
            image_bytes = base_image["image"]
            ext = base_image["ext"]

            img_filename = f"{name_prefix}_{i}.{ext}"
            img_path = self.images_dir / img_filename
            with open(img_path, "wb") as f:
                f.write(image_bytes)

            if ext != "png":
                png_path = img_path.with_suffix(".png")
                Image.open(img_path).save(png_path)
                os.remove(img_path)
                img_filename = f"{name_prefix}_{i}.png"

            paths.append(f"images/{img_filename}")

        return paths

    def preview_page(self, page_num: int):
        """Print text with line positions to help identify field locations."""
        page = self._plumber.pages[page_num]
        print(f"=== Page {page_num} (size: {page.width} x {page.height}) ===")
        words = page.extract_words()
        current_top = -1
        line = ""
        for w in words:
            if abs(w["top"] - current_top) > 3:
                if line:
                    print(f"  y={current_top:6.1f}  | {line}")
                line = w["text"]
                current_top = w["top"]
            else:
                line += " " + w["text"]
        if line:
            print(f"  y={current_top:6.1f}  | {line}")


def fields_to_markdown(
    fields: dict[str, str | None],
    snapshots: dict[str, str],
    title: str = "Extracted Data",
) -> str:
    """Convert extracted fields and snapshots into a Markdown string.

    Args:
        fields: Dict of field_name -> extracted text value.
        snapshots: Dict of snapshot_name -> relative image path.
        title: Markdown document title.
    """
    lines = [f"# {title}", ""]

    if fields:
        lines.append("## Fields")
        lines.append("")
        for name, value in fields.items():
            display = value if value else "_not found_"
            lines.append(f"- **{name}**: {display}")
        lines.append("")

    if snapshots:
        lines.append("## Snapshots")
        lines.append("")
        for name, path in snapshots.items():
            lines.append(f"### {name}")
            lines.append("")
            lines.append(f"![{name}]({path})")
            lines.append("")

    return "\n".join(lines)


def table_to_markdown(headers: list[str], rows: list[list[str]]) -> str:
    """Convert a table to Markdown format."""
    header_line = "| " + " | ".join(h or "" for h in headers) + " |"
    sep_line = "| " + " | ".join("---" for _ in headers) + " |"
    body_lines = []
    for row in rows:
        body_lines.append("| " + " | ".join(c or "" for c in row) + " |")
    return "\n".join([header_line, sep_line] + body_lines)
