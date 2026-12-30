"""Generate synthetic CV PDFs from structured evaluation profiles.

The PDF text is taken only from the profile record. Layouts include a
single column, two columns, two pages, and a line-break challenge.
"""

from __future__ import annotations

from typing import Any

PAGE_WIDTH = 595
PAGE_HEIGHT = 842
MARGIN = 40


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


def profile_lines(profile: dict[str, Any]) -> list[str]:
    """Canonical CV lines. Ground-truth facts appear verbatim."""
    lines = [
        "SYNTHETIC EVALUATION CV — not a real person",
        f"Name: {profile['full_name']}",
        f"Email: {profile['email']}",
        f"Phone: {profile['phone']}",
        f"Location: {profile['location']}",
        f"Summary: {profile['professional_summary']}",
        f"Skills: {', '.join(skill['name'] for skill in profile['skills'])}",
        f"Languages: {', '.join(profile['preferences']['languages'])}",
        f"Years: {profile['years_of_experience']}",
        f"Seniority: {profile['seniority']}",
        "",
        "Experience:",
    ]
    for item in profile["experience"]:
        end = item.get("end_date") or "present"
        lines.append(
            f"{item.get('job_title') or ''} | {item.get('company') or ''} | "
            f"{item.get('start_date') or ''} - {end}"
        )
        if item.get("location"):
            lines.append(str(item["location"]))
        if item.get("description"):
            lines.append(str(item["description"]))
        lines.append("")
    lines.append("Education:")
    if not profile["education"]:
        lines.append("Education not completed / not listed.")
    for item in profile["education"]:
        end = item.get("end_date") or "in progress"
        lines.append(
            f"{item.get('degree') or ''} {item.get('field_of_study') or ''} | "
            f"{item.get('institution') or ''} | {item.get('start_date') or ''} - {end}"
        )
        if item.get("description"):
            lines.append(str(item["description"]))
    lines.append("")
    lines.append("Projects:")
    for item in profile["projects"]:
        tech = ", ".join(item.get("technologies") or [])
        lines.append(f"{item.get('name') or 'Project'} ({tech})")
        if item.get("description"):
            lines.append(str(item["description"]))
        if item.get("outcomes"):
            lines.append(str(item["outcomes"]))
    if profile.get("certifications"):
        lines.append("")
        lines.append("Certifications:")
        for item in profile["certifications"]:
            lines.append(f"{item['title']}: {item.get('description') or ''}".strip())
    if profile.get("evidence"):
        lines.append("")
        lines.append("Evidence:")
        for item in profile["evidence"]:
            lines.append(f"{item['evidence_type']}: {item['title']}")
            if item.get("description"):
                lines.append(str(item["description"]))
    return lines


def _content_stream(commands: list[str]) -> bytes:
    body = "\n".join(commands).encode("latin-1", errors="replace")
    return b"<< /Length %d >>\nstream\n" % len(body) + body + b"\nendstream"


def _text_cmd(x: float, y: float, text: str, size: int = 10) -> str:
    return f"BT /F1 {size} Tf {x:.1f} {y:.1f} Td ({_escape(text)}) Tj ET"


def _place_single_column(
    lines: list[str], width: int, leading: float
) -> list[list[tuple[float, float, str]]]:
    wrapped: list[str] = []
    for line in lines:
        wrapped.extend(_wrap(line, width) if line else [""])
    max_lines = int((PAGE_HEIGHT - 2 * MARGIN) / leading)
    pages: list[list[tuple[float, float, str]]] = []
    for index in range(0, max(len(wrapped), 1), max_lines):
        chunk = wrapped[index : index + max_lines]
        placed: list[tuple[float, float, str]] = []
        y = PAGE_HEIGHT - MARGIN
        for line in chunk:
            placed.append((MARGIN, y, line))
            y -= leading
        pages.append(placed)
    return pages or [[]]


def _two_column_pages(lines: list[str]) -> list[list[tuple[float, float, str]]]:
    wrapped: list[str] = []
    for line in lines:
        wrapped.extend(_wrap(line, 42) if line else [""])
    mid = (len(wrapped) + 1) // 2
    placed: list[tuple[float, float, str]] = []
    y = PAGE_HEIGHT - MARGIN
    for line in wrapped[:mid]:
        placed.append((MARGIN, y, line))
        y -= 12
    y = PAGE_HEIGHT - MARGIN
    for line in wrapped[mid:]:
        placed.append((310, y, line))
        y -= 12
    return [placed]


def _line_break_lines(profile: dict[str, Any]) -> list[str]:
    challenged: list[str] = []
    for line in profile_lines(profile):
        if line.startswith("Skills: "):
            challenged.append("Skills:")
            for skill in profile["skills"]:
                name = skill["name"]
                if len(name) > 8:
                    challenged.append(name[:4] + "-")
                    challenged.append(name[4:])
                else:
                    challenged.append(name)
        else:
            challenged.append(line)
    return challenged


def render_cv_pdf(profile: dict[str, Any]) -> bytes:
    layout = profile.get("cv_layout") or "one_page"
    if layout == "line_break":
        pages = _place_single_column(_line_break_lines(profile), 88, 12)
    elif layout == "two_column":
        pages = _two_column_pages(profile_lines(profile))
    elif layout == "two_page":
        pages = _place_single_column(profile_lines(profile), 88, 13)
        if len(pages) < 2:
            pages.append([(MARGIN, PAGE_HEIGHT - MARGIN, "Continued synthetic CV page.")])
    else:
        pages = _place_single_column(profile_lines(profile), 92, 12)[:1]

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
        output.extend(f"{offset:010d} 00000 n \n".encode("ascii"))
    output.extend(
        (
            f"trailer\n<< /Size {len(objects) + 1} /Root {catalog_id} 0 R >>\n"
            f"startxref\n{xref_at}\n%%EOF\n"
        ).encode("ascii")
    )
    return bytes(output)


def extract_pdf_text(payload: bytes) -> str:
    from io import BytesIO

    from pypdf import PdfReader

    reader = PdfReader(BytesIO(payload))
    return "\n".join((page.extract_text() or "") for page in reader.pages)
