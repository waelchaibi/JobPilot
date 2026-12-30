"""Render tailored CV and cover letter PDFs. Evaluation fixture layouts stay unchanged."""

from __future__ import annotations

PAGE_WIDTH = 595
PAGE_HEIGHT = 842
MARGIN = 40
LEADING = 13
WRAP = 90


def _escape(text: str) -> str:
    cleaned = text.encode("latin-1", errors="replace").decode("latin-1")
    return cleaned.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")


def _wrap(text: str, width: int) -> list[str]:
    words = text.split()
    if not words:
        return [""]
    lines: list[str] = []
    current = words[0]
    for word in words[1:]:
        candidate = f"{current} {word}"
        if len(candidate) <= width:
            current = candidate
        else:
            lines.append(current)
            current = word
    lines.append(current)
    return lines


def _content_stream(commands: list[str]) -> bytes:
    body = "\n".join(commands).encode("latin-1", errors="replace")
    return b"<< /Length %d >>\nstream\n" % len(body) + body + b"\nendstream"


def _text_cmd(x: float, y: float, text: str, size: int = 10) -> str:
    return f"BT /F1 {size} Tf {x:.1f} {y:.1f} Td ({_escape(text)}) Tj ET"


def render_text_pdf(title: str, body: str) -> bytes:
    lines = [title, ""]
    for raw in (body or "").splitlines() or [""]:
        lines.extend(_wrap(raw, WRAP) if raw else [""])
    max_lines = int((PAGE_HEIGHT - 2 * MARGIN) / LEADING)
    pages: list[list[tuple[float, float, str]]] = []
    for index in range(0, max(len(lines), 1), max_lines):
        chunk = lines[index : index + max_lines]
        placed: list[tuple[float, float, str]] = []
        y = PAGE_HEIGHT - MARGIN
        for line in chunk:
            placed.append((MARGIN, y, line))
            y -= LEADING
        pages.append(placed)

    objects: list[bytes] = []

    def add(obj: bytes) -> int:
        objects.append(obj)
        return len(objects)

    font_id = add(
        b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica /Encoding /WinAnsiEncoding >>"
    )
    content_ids = []
    for page in pages:
        commands = [_text_cmd(x, y, text) for x, y, text in page if text]
        content_ids.append(add(_content_stream(commands)))

    page_ids: list[int] = []
    pages_id_placeholder = 0
    for content_id in content_ids:
        page_ids.append(
            add(
                (
                    f"<< /Type /Page /Parent {pages_id_placeholder} 0 R "
                    f"/MediaBox [0 0 {PAGE_WIDTH} {PAGE_HEIGHT}] "
                    f"/Contents {content_id} 0 R /Resources << /Font << /F1 {font_id} 0 R >> >> >>"
                ).encode("ascii")
            )
        )
    kids = " ".join(f"{page_id} 0 R" for page_id in page_ids)
    pages_id = add(f"<< /Type /Pages /Kids [{kids}] /Count {len(page_ids)} >>".encode("ascii"))
    catalog_id = add(f"<< /Type /Catalog /Pages {pages_id} 0 R >>".encode("ascii"))
    rewritten = []
    for obj in objects:
        rewritten.append(
            obj.replace(
                f"/Parent {pages_id_placeholder} 0 R".encode("ascii"),
                f"/Parent {pages_id} 0 R".encode("ascii"),
            )
        )
    objects = rewritten
    output = bytearray(b"%PDF-1.4\n")
    offsets = [0]
    for index, obj in enumerate(objects, start=1):
        offsets.append(len(output))
        output.extend(f"{index} 0 obj\n".encode("ascii"))
        output.extend(obj)
        output.extend(b"\nendobj\n")
    xref_at = len(output)
    output.extend(f"xref\n0 {len(objects) + 1}\n".encode("ascii"))
    output.extend(b"0000000000 65535 f \n")
    for offset in offsets[1:]:
        output.extend(f"{offset:010d} 00000 n\n".encode("ascii"))
    output.extend(
        (
            f"trailer\n<< /Size {len(objects) + 1} /Root {catalog_id} 0 R >>\n"
            f"startxref\n{xref_at}\n%%EOF\n"
        ).encode("ascii")
    )
    return bytes(output)
