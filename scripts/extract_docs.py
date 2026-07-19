"""
Batch text extractor for student career-exploration reports (hwp/hwpx/pdf/docx).

Usage:
    python extract_docs.py <input_folder> <output_folder>

<input_folder> is scanned recursively for student report files, at any
nesting depth (a folder is a "student folder" once it directly contains a
file and none of its own subfolders do — this also tolerates an extra
intermediate level, e.g. LMS exports shaped like 분반/과제명/학생):
  - Flat:     input_folder/<student_folder>/<report file>
              (no class field)
  - Grouped:  input_folder/<group>/.../<student_folder>/<report file>
              (top-level folder name becomes the "class" field, e.g. "3분반")

Writes one <output_folder>/<safe_name>.txt per student plus a
<output_folder>/_manifest.json summarizing extraction status. Handles .hwp
(custom binary parser — no pyhwp dependency), .hwpx (zip+OWPML xml), .pdf
(pdfplumber), .docx (python-docx), and extensionless files that sniff as an
OLE compound file (legacy .hwp saved without extension).
"""
import os
import re
import sys
import json
import struct
import zlib
import zipfile
import unicodedata
import xml.etree.ElementTree as ET

# ---------------- .hwp (HWP5 binary) ----------------
# Reverse-engineered minimal HWP5 spec: OLE compound file -> BodyText/SectionN
# streams -> raw-deflate decompress -> tagged binary records -> PARA_TEXT
# (tag id 67) as UTF-16LE. Written because pyhwp/hwp5txt can be broken in
# some environments (missing `six`, olefile version incompatibilities).

HWPTAG_PARA_TEXT = 0x10 + 51  # 67

_KEEP_RE = re.compile(
    r"[^가-힣ᄀ-ᇿ㄰-㆏"
    r"A-Za-z0-9\s.,!?()%\-:;/'\"~+&@#\[\]{}=·・…]"
)


def _clean(text: str) -> str:
    text = _KEEP_RE.sub(" ", text)
    text = re.sub(r"[ \t]+", " ", text)
    text = re.sub(r"\n\s*\n+", "\n", text)
    return text.strip()


def _iter_records(buf: bytes):
    pos = 0
    n = len(buf)
    while pos + 4 <= n:
        header = struct.unpack_from("<I", buf, pos)[0]
        tag_id = header & 0x3FF
        size = (header >> 20) & 0xFFF
        pos += 4
        if size == 0xFFF:
            if pos + 4 > n:
                break
            size = struct.unpack_from("<I", buf, pos)[0]
            pos += 4
        payload = buf[pos:pos + size]
        pos += size
        yield tag_id, payload


def _section_text(raw: bytes) -> str:
    try:
        data = zlib.decompressobj(-15).decompress(raw)
    except zlib.error:
        data = raw
    chunks = []
    try:
        for tag_id, payload in _iter_records(data):
            if tag_id == HWPTAG_PARA_TEXT:
                try:
                    chunks.append(payload.decode("utf-16le", errors="ignore"))
                except Exception:
                    continue
    except Exception:
        pass
    return "\n".join(chunks)


def extract_hwp_text(path: str) -> str:
    import olefile
    ole = olefile.OleFileIO(path)
    try:
        sections = [
            e for e in ole.listdir()
            if len(e) == 2 and e[0] == "BodyText" and e[1].startswith("Section")
        ]
        sections.sort(key=lambda e: int(re.sub(r"\D", "", e[1]) or 0))
        all_text = [_section_text(ole.openstream(e).read()) for e in sections]
        return _clean("\n".join(all_text))
    finally:
        ole.close()


def extract_hwpx_text(path: str) -> str:
    chunks = []
    with zipfile.ZipFile(path) as z:
        section_files = sorted(
            n for n in z.namelist()
            if n.startswith("Contents/section") and n.endswith(".xml")
        )
        for name in section_files:
            data = z.read(name)
            try:
                root = ET.fromstring(data)
                for elem in root.iter():
                    if elem.tag.endswith("}t") and elem.text:
                        chunks.append(elem.text)
            except ET.ParseError:
                text = data.decode("utf-8", errors="ignore")
                chunks.extend(re.findall(r">([^<>]{2,})<", text))
    return _clean("\n".join(chunks))


def extract_pdf_text(path: str) -> str:
    import pdfplumber
    chunks = []
    with pdfplumber.open(path) as pdf:
        for page in pdf.pages:
            chunks.append(page.extract_text() or "")
    return "\n".join(chunks).strip()


def extract_docx_text(path: str) -> str:
    import docx
    d = docx.Document(path)
    parts = [p.text for p in d.paragraphs if p.text.strip()]
    for table in d.tables:
        for row in table.rows:
            for cell in row.cells:
                if cell.text.strip():
                    parts.append(cell.text)
    return "\n".join(parts).strip()


def _sniff_ole(path: str) -> bool:
    with open(path, "rb") as f:
        head = f.read(8)
    return head == b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1"


def extract_any(path: str) -> str:
    ext = os.path.splitext(path)[1].lower()
    if ext == ".hwpx":
        return extract_hwpx_text(path)
    if ext == ".pdf":
        return extract_pdf_text(path)
    if ext == ".docx":
        return extract_docx_text(path)
    if ext == ".hwp" or (ext == "" and _sniff_ole(path)):
        return extract_hwp_text(path)
    raise ValueError(f"unsupported file type: {ext or '(none)'}")


# ---------------- folder scanning ----------------

def _clean_student_name(folder_name: str) -> str:
    m = re.match(r"^(.*?)_(\d+)_assignsubmission_file$", folder_name)
    return m.group(1) if m else folder_name


def scan_input(input_folder: str):
    """Returns list of (class_name_or_None, student_name, abs_dirpath, filename_or_None).

    Handles arbitrary nesting depth (flat student folders, one grouping level
    like 3분반/9분반, or deeper LMS-export layouts like 분반/과제명/학생) by
    walking the whole tree and keeping only the deepest folders that directly
    contain files — a folder with files AND a subfolder that also has files
    is treated as an intermediate (e.g. an assignment-name folder), not a
    student folder.

    A leaf folder holding a *single* file is one student's own folder (the
    folder name carries the student identity). A leaf folder holding
    *multiple* files directly (e.g. 분반/<file per student>.hwp, no
    per-student subfolder) is treated as the class folder itself, and each
    file inside becomes its own student record (identity comes from the
    filename).
    """
    dirs_with_files = []
    for dirpath, dirnames, filenames in os.walk(input_folder):
        dirnames[:] = [d for d in dirnames if not d.startswith(".")]
        if any(not f.startswith(".") for f in filenames):
            dirs_with_files.append(dirpath)

    dirs_set = set(dirs_with_files)
    leaf_dirs = [
        d for d in dirs_with_files
        if not any(other != d and other.startswith(d + os.sep) for other in dirs_set)
    ]

    records = []
    for dirpath in sorted(leaf_dirs):
        # macOS stores Korean filenames in NFD (decomposed) form, which breaks
        # literal-string regexes/comparisons written in (NFC) source code —
        # normalize as soon as names leave the filesystem API.
        rel_parts = [
            unicodedata.normalize("NFC", p)
            for p in os.path.relpath(dirpath, input_folder).split(os.sep)
        ]
        raw_files = [
            f for f in os.listdir(dirpath)
            if not f.startswith(".") and os.path.isfile(os.path.join(dirpath, f))
        ]
        if len(raw_files) <= 1:
            folder_name = rel_parts[-1]
            cls_name = re.sub(r"_\d+명$", "", rel_parts[0]) if len(rel_parts) > 1 else None
            records.append((cls_name, folder_name, dirpath, raw_files[0] if raw_files else None))
        else:
            cls_name = re.sub(r"_\d+명$", "", rel_parts[-1])
            for rf in sorted(raw_files):
                student = os.path.splitext(unicodedata.normalize("NFC", rf))[0]
                records.append((cls_name, student, dirpath, rf))
    return records


def main():
    if len(sys.argv) != 3:
        print("Usage: python extract_docs.py <input_folder> <output_folder>", file=sys.stderr)
        sys.exit(1)
    input_folder, output_folder = sys.argv[1], sys.argv[2]
    os.makedirs(output_folder, exist_ok=True)

    records = scan_input(input_folder)
    manifest = []
    for cls_name, folder_name, dirpath, fname in records:
        student = _clean_student_name(folder_name)
        entry = {
            "class": cls_name, "student": student, "folder": folder_name,
            "status": None, "error": None, "text_len": 0,
        }
        if not fname:
            entry["status"] = "no_file"
            manifest.append(entry)
            continue
        fpath = os.path.join(dirpath, fname)
        try:
            text = extract_any(fpath)
            safe_group = (cls_name + "__") if cls_name else ""
            out_name = f"{safe_group}{student}__{folder_name}.txt".replace("/", "_")
            with open(os.path.join(output_folder, out_name), "w", encoding="utf-8") as f:
                f.write(text)
            entry["status"] = "ok" if len(text.strip()) > 30 else "empty_or_short"
            entry["text_len"] = len(text)
            entry["out_file"] = out_name
        except Exception as e:
            entry["status"] = "error"
            entry["error"] = f"{type(e).__name__}: {e}"
        manifest.append(entry)

    with open(os.path.join(output_folder, "_manifest.json"), "w", encoding="utf-8") as f:
        json.dump(manifest, f, ensure_ascii=False, indent=2)

    total = len(manifest)
    ok = sum(1 for r in manifest if r["status"] == "ok")
    print(f"Total: {total}, OK: {ok}")
    for r in manifest:
        if r["status"] != "ok":
            print(f"  [{r['status']}] {r['class']} / {r['student']} :: {r.get('error')}")


if __name__ == "__main__":
    main()
