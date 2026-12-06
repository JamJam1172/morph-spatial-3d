#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
MorphUI Spatial 3D — Universal Office File Ingestion & Section-Aware Long-Doc Chunker
-------------------------------------------------------------------------------------
Supports all common office & data formats without truncation blind spots:
  - PDF  (.pdf)  : page-anchored extraction + full-arc chunking (via pymupdf/pypdf/pdftotext)
  - Word (.docx) : heading-aware paragraph & table chunking (zero-dependency stdlib XML)
  - PPT  (.pptx) : slide-by-slide anchored extraction (zero-dependency stdlib XML)
  - Excel(.xlsx) : multi-sheet + inlineStr + numeric stats (zero-dependency stdlib XML)
  - CSV/TSV      : tabular headers + automatic numeric stats (min/max/avg/sum)
  - Text/MD/JSON/HTML : heading/section-aware full-arc chunking

Usage:
  python3 skill/scripts/parse_input.py --file path/to/thesis.pdf
"""
import argparse
import csv
import io
import json
import math
import os
import posixpath
import re
import shutil
import subprocess
import tempfile
import xml.etree.ElementTree as ET
import zipfile
from pathlib import Path
from typing import Dict, List, Tuple

HEADING_RE = re.compile(
    r"^(?:#{1,4}\s+.+|第[一二三四五六七八九十百0-9]+[章节部分篇].*|[一二三四五六七八九十]+、.+|\d+(?:\.\d+){0,2}\s+\S.+)$"
)


def _extract_heading(text: str, fallback: str) -> str:
    for line in (text or "").splitlines():
        s = line.strip()
        if not s:
            continue
        if HEADING_RE.match(s) and len(s) <= 48:
            return re.sub(r"^#+\s*", "", s)
        if len(s) <= 36:
            return s
        return s[:34] + "…"
    return fallback


def _build_chunked_digest(blocks: List[Tuple[str, str]], max_total_chars: int = 9000) -> Dict:
    """
    Build a full-arc, section-anchored structural digest across the ENTIRE document
    (never blindly slicing off the second half of a long thesis or business plan).
    Each block is (source_ref, text).
    """
    non_empty = [(ref, (txt or "").strip()) for ref, txt in blocks if (txt or "").strip()]
    if not non_empty:
        return {"summary": "", "sections": [], "chunks": [], "chunk_count": 0, "truncated": False}

    total_chars = sum(len(t) for _, t in non_empty)
    sections_meta = [
        {"ref": ref, "heading": _extract_heading(txt, ref), "chars": len(txt)}
        for ref, txt in non_empty
    ]

    # Preserve all extracted text in a companion to the bounded preview.
    chunks = [
        {"ref": ref, "part": start // 3500 + 1, "text": txt[start:start + 3500]}
        for ref, txt in non_empty
        for start in range(0, len(txt), 3500)
    ]

    # If the whole document fits comfortably within budget, return all blocks intact
    if total_chars <= max_total_chars:
        joined = "\n\n".join(f"[{ref}]\n{txt}" for ref, txt in non_empty)
        return {
            "summary": joined,
            "sections": sections_meta,
            "chunks": chunks,
            "chunk_count": len(non_empty),
            "truncated": False,
        }

    # Long-document full-arc sampling: keep beginning, evenly sampled middle chapters, and ending/conclusions
    max_slices = min(len(non_empty), 14)
    if len(non_empty) <= max_slices:
        chosen_indices = list(range(len(non_empty)))
    else:
        chosen = {0, 1, len(non_empty) - 2, len(non_empty) - 1}
        step = (len(non_empty) - 1) / float(max_slices - 1)
        for k in range(max_slices):
            chosen.add(min(len(non_empty) - 1, int(round(k * step))))
        chosen_indices = sorted(chosen)

    outline_lines = [
        f"- {s['ref']}：{s['heading']} ({s['chars']}字)"
        for s in sections_meta[:24]
    ]
    if len(sections_meta) > 24:
        outline_lines.append(f"- ...（共 {len(sections_meta)} 个分段/页，总计 {total_chars:,} 字）")
    outline_block = "【全文结构目录（供溯源 source_ref 使用）】\n" + "\n".join(outline_lines)

    budget_left = max(2400, max_total_chars - len(outline_block) - 200)
    per_slice = max(320, budget_left // max(1, len(chosen_indices)))

    digest_parts = [outline_block, "\n【原文抽样预览，可查看完整分块】"]
    for idx in chosen_indices:
        ref, txt = non_empty[idx]
        if len(txt) <= per_slice:
            snippet = txt
        else:
            head_len = int(per_slice * 0.72)
            tail_len = per_slice - head_len - 12
            snippet = txt[:head_len].rstrip() + "\n…[略]…\n" + txt[-max(40, tail_len):].lstrip()
        digest_parts.append(f"[{ref}]\n{snippet}")

    return {
        "summary": "\n\n".join(digest_parts),
        "sections": sections_meta,
        "chunks": chunks,
        "chunk_count": len(chosen_indices),
        "truncated": True,
    }


def _split_text_into_sections(text: str, default_prefix: str = "段落") -> List[Tuple[str, str]]:
    lines = (text or "").splitlines()
    blocks: List[Tuple[str, str]] = []
    cur_ref = f"{default_prefix} 1"
    cur_chars = 0
    cur_lines: List[str] = []
    sec_num = 1

    for line in lines:
        s = line.strip()
        if s and HEADING_RE.match(s) and len(s) <= 52:
            if any(line.strip() for line in cur_lines):
                blocks.append((cur_ref, "\n".join(cur_lines)))
                sec_num += 1
            cur_ref = re.sub(r"^#+\s*", "", s)[:52]
            cur_lines = [s]
            cur_chars = len(s)
        else:
            cur_lines.append(line)
            cur_chars += len(line)
            if cur_chars >= 3500:
                blocks.append((cur_ref, "\n".join(cur_lines)))
                sec_num += 1
                cur_ref = f"{default_prefix} {sec_num}"
                cur_lines = []
                cur_chars = 0

    if any(x.strip() for x in cur_lines):
        blocks.append((cur_ref, "\n".join(cur_lines)))
    return blocks


def _profile_rows(headers: List[str], rows: List[List[str]]) -> Dict:
    stats = {}
    for col_idx, h in enumerate(headers):
        nums = []
        for r in rows:
            if col_idx < len(r):
                s = str(r[col_idx]).strip().replace(",", "").replace("%", "")
                try:
                    value = float(s)
                    if math.isfinite(value):
                        nums.append(value)
                except ValueError:
                    pass
        if len(nums) >= max(2, int(len(rows) * 0.5)):
            stats[h] = {
                "count": len(nums),
                "min": round(min(nums), 2),
                "max": round(max(nums), 2),
                "avg": round(sum(nums) / len(nums), 2),
                "sum": round(sum(nums), 2),
            }
    return {
        "row_count": len(rows),
        "headers": headers,
        "numeric_stats": stats,
        "sample_rows": [dict(zip(headers, r)) for r in rows[:8]],
    }


def _parse_delimited_bytes(raw: bytes, delimiter: str = ",") -> Dict:
    text = raw.decode("utf-8-sig", errors="ignore")
    reader = list(csv.reader(io.StringIO(text), delimiter=delimiter))
    if not reader:
        return {"kind": "table", "status": "empty", "message": "空表格文件", "summary": "", "table": {}, "sections": []}
    headers = [c.strip() or f"col_{i}" for i, c in enumerate(reader[0])]
    rows = [r for r in reader[1:] if any(str(c).strip() for c in r)]
    prof = _profile_rows(headers, rows)
    summary = (
        f"[主数据表] 共 {prof['row_count']} 行，字段：{', '.join(headers[:14])}。\n"
        f"数值列统计：{json.dumps(prof['numeric_stats'], ensure_ascii=False)}\n"
        f"前 5 行样例：{json.dumps(prof['sample_rows'][:5], ensure_ascii=False)}"
    )
    return {
        "kind": "table",
        "char_count": len(summary),
        "chunk_count": 1,
        "sections": [{"ref": "主数据表", "heading": ", ".join(headers[:5]), "chars": len(summary)}],
        "summary": summary,
        "table": prof,
    }


def _parse_docx_bytes(raw: bytes) -> Dict:
    with zipfile.ZipFile(io.BytesIO(raw)) as z:
        xml_bytes = z.read("word/document.xml")
    root = ET.fromstring(xml_bytes)
    ns = {"w": "http://schemas.openxmlformats.org/wordprocessingml/2006/main"}
    lines = []
    for p in root.findall(".//w:p", ns):
        txt = "".join(t.text or "" for t in p.findall(".//w:t", ns)).strip()
        if txt:
            lines.append(txt)
    full = "\n".join(lines)
    blocks = _split_text_into_sections(full, default_prefix="Word章节")
    digest = _build_chunked_digest(blocks)
    return {
        "kind": "word",
        "paragraph_count": len(lines),
        "char_count": len(full),
        **digest,
    }


def _parse_pptx_bytes(raw: bytes) -> Dict:
    with zipfile.ZipFile(io.BytesIO(raw)) as z:
        slide_names = [n for n in z.namelist() if re.match(r"ppt/slides/slide\d+\.xml$", n)]
        slide_names.sort(key=lambda s: int(re.search(r"slide(\d+)\.xml$", s).group(1)))
        blocks: List[Tuple[str, str]] = []
        total_chars = 0
        for idx, name in enumerate(slide_names, 1):
            root = ET.fromstring(z.read(name))
            texts = [el.text.strip() for el in root.iter() if el.tag.endswith("}t") and el.text and el.text.strip()]
            if texts:
                joined = " | ".join(texts)
                total_chars += len(joined)
                blocks.append((f"Slide {idx}", joined))
    digest = _build_chunked_digest(blocks)
    return {
        "kind": "ppt",
        "slide_count": len(slide_names),
        "char_count": total_chars,
        **digest,
    }


def _parse_xlsx_bytes(raw: bytes) -> Dict:
    with zipfile.ZipFile(io.BytesIO(raw)) as z:
        shared = []
        if "xl/sharedStrings.xml" in z.namelist():
            sroot = ET.fromstring(z.read("xl/sharedStrings.xml"))
            for si in sroot.findall(".//{http://schemas.openxmlformats.org/spreadsheetml/2006/main}si"):
                shared.append("".join(t.text or "" for t in si.iter() if t.tag.endswith("}t")))
        # Resolve sheet names and order through the workbook relationship IDs.
        entries = set(z.namelist())
        by_number = sorted(
            (name for name in entries if re.fullmatch(r"xl/worksheets/sheet\d+\.xml", name)),
            key=lambda name: int(re.search(r"sheet(\d+)\.xml$", name).group(1)),
        )
        sheets = []
        if "xl/workbook.xml" in entries:
            workbook = ET.fromstring(z.read("xl/workbook.xml"))
            listed = [el for el in workbook.iter() if el.tag.endswith("}sheet")]
            rels_path = "xl/_rels/workbook.xml.rels"
            if rels_path in entries:
                rels = ET.fromstring(z.read(rels_path))
                targets = {
                    rel.get("Id"): rel.get("Target", "")
                    for rel in rels
                    if rel.get("Type", "").endswith("/worksheet")
                    and rel.get("TargetMode") != "External"
                }
                for sheet in listed:
                    rid = next((value for key, value in sheet.attrib.items() if key.endswith("}id")), "")
                    target = targets.get(rid, "")
                    path = target.lstrip("/") if target.startswith("/") else posixpath.normpath(posixpath.join("xl", target))
                    if path.startswith("xl/") and path in entries:
                        sheets.append((path, sheet.get("name")))
            else:
                sheets = [(path, listed[i].get("name") if i < len(listed) else None)
                          for i, path in enumerate(by_number)]
        else:
            sheets = [(path, None) for path in by_number]
        if not sheets:
            return {"kind": "table", "status": "empty", "summary": "未找到可读取的工作表", "sections": []}

        ns_main = "{http://schemas.openxmlformats.org/spreadsheetml/2006/main}"
        blocks: List[Tuple[str, str]] = []
        primary_prof = {}

        for s_idx, (s_name, sheet_name) in enumerate(sheets, 1):
            label = sheet_name or f"Sheet {s_idx}"
            root = ET.fromstring(z.read(s_name))
            rows = []
            for row in root.findall(f".//{ns_main}row"):
                cells = {}
                next_col = 0
                for c in row.findall(f"{ns_main}c"):
                    col_ref = re.fullmatch(r"([A-Z]+)\d+", c.get("r", ""))
                    col_idx = next_col
                    if col_ref:
                        col_idx = 0
                        for letter in col_ref.group(1):
                            col_idx = col_idx * 26 + ord(letter) - ord("A") + 1
                        col_idx -= 1
                    if not 0 <= col_idx < 16384:
                        raise ValueError(f"工作表 {label} 包含无效的列坐标")
                    next_col = col_idx + 1
                    cell_type = c.get("t")
                    value = c.find(f"{ns_main}v")
                    text = value.text or "" if value is not None else ""
                    if cell_type == "inlineStr":
                        text = "".join(el.text or "" for el in c.iter() if el.tag.endswith("}t"))
                    elif cell_type == "s" and text:
                        idx = int(text)
                        text = shared[idx] if 0 <= idx < len(shared) else ""
                    cells[col_idx] = text
                if any(text.strip() for text in cells.values()):
                    rows.append(cells)
            if rows:
                used_columns = sorted({col for row in rows for col in row})
                headers = [rows[0].get(col, "").strip() or f"列{col + 1}" for col in used_columns]
                rows = [[row.get(col, "") for col in used_columns] for row in rows]
                prof = _profile_rows(headers, rows[1:])
                if not primary_prof or (len(prof["numeric_stats"]) > len(primary_prof.get("numeric_stats", {}))):
                    primary_prof = prof
                preview = " | ".join(str(x) for x in rows[0][:8])
                stats_str = json.dumps(prof["numeric_stats"], ensure_ascii=False) if prof["numeric_stats"] else "无纯数值列"
                blocks.append((f"Sheet {s_idx} · {label}", f"共 {prof['row_count']} 行 | 首行: {preview}\n数值统计: {stats_str}"))

    if not blocks:
        return {"kind": "table", "summary": "空 Excel 工作表", "table": {}, "sections": []}
    digest = _build_chunked_digest(blocks)
    return {
        "kind": "table",
        "sheet_count": len(sheets),
        "char_count": len(digest["summary"]),
        **digest,
        "summary": f"Excel 共 {len(sheets)} 张工作表：\n\n" + digest["summary"],
        "table": primary_prof,
    }


def _parse_pdf_bytes(raw: bytes) -> Dict:
    def from_pages(pages, engine):
        pages = list(pages)
        blocks = [(f"第 {i} 页", text.strip()) for i, text in enumerate(pages, 1) if text.strip()]
        return {
            "kind": "pdf",
            "engine": engine,
            "page_count": len(pages),
            "char_count": sum(len(text) for _, text in blocks),
            **_build_chunked_digest(blocks),
        }

    attempt = None
    extractor_available = False
    try:
        import pymupdf
        extractor_available = True
        with pymupdf.open(stream=raw, filetype="pdf") as doc:
            attempt = from_pages((page.get_text("text") for page in doc), "pymupdf")
        if attempt["char_count"]:
            return attempt
    except (ImportError, OSError, RuntimeError, ValueError):
        pass

    for mod_name in ("pypdf", "PyPDF2"):
        try:
            mod = __import__(mod_name)
        except ImportError:
            continue
        extractor_available = True
        try:
            reader = mod.PdfReader(io.BytesIO(raw))
            result = from_pages((page.extract_text() or "" for page in reader.pages), mod_name)
        except Exception:
            continue
        if result["char_count"]:
            return result
        attempt = attempt or result

    if shutil.which("pdftotext"):
        extractor_available = True
        try:
            with tempfile.TemporaryDirectory() as temp_dir:
                source = Path(temp_dir, "source.pdf")
                source.write_bytes(raw)
                text = subprocess.check_output(
                    ["pdftotext", "-layout", str(source), "-"],
                    stderr=subprocess.DEVNULL, timeout=15,
                ).decode("utf-8", errors="replace")
            pages = text.split("\f")
            if pages[-1] == "":
                pages.pop()
            result = from_pages(pages, "pdftotext")
            if result["char_count"]:
                return result
            attempt = attempt or result
        except (OSError, subprocess.SubprocessError):
            pass

    if attempt is not None:
        return {**attempt, "status": "empty", "message": "未检测到可提取的 PDF 文本。若文件是扫描件，请先 OCR 再重试。"}
    if extractor_available:
        return {"kind": "pdf", "status": "error", "message": "无法读取该 PDF，请检查文件是否损坏或受密码保护。"}
    return {"kind": "pdf", "status": "error", "message": "PDF 解析需要 PyMuPDF、pypdf 或 pdftotext。请安装其中之一后重试。"}

def parse_file_bytes(filename: str, raw: bytes, *, include_chunks: bool = False) -> Dict:
    ext = os.path.splitext(filename or "")[1].lower()
    try:
        if ext == ".pdf":
            res = _parse_pdf_bytes(raw)
        elif ext == ".docx":
            res = _parse_docx_bytes(raw)
        elif ext == ".pptx":
            res = _parse_pptx_bytes(raw)
        elif ext == ".xlsx":
            res = _parse_xlsx_bytes(raw)
        elif ext == ".csv":
            res = _parse_delimited_bytes(raw, delimiter=",")
        elif ext == ".tsv":
            res = _parse_delimited_bytes(raw, delimiter="\t")
        elif ext == ".json":
            txt = raw.decode("utf-8-sig", errors="ignore")
            blocks = _split_text_into_sections(txt, default_prefix="JSON块")
            digest = _build_chunked_digest(blocks)
            res = {"kind": "json", "char_count": len(txt), **digest}
        else:
            txt = raw.decode("utf-8-sig", errors="ignore")
            if ext in (".html", ".htm"):
                txt = re.sub(r"<[^>]+>", " ", txt)
                txt = re.sub(r"\s+", " ", txt).strip()
            blocks = _split_text_into_sections(txt, default_prefix="章节")
            digest = _build_chunked_digest(blocks)
            res = {"kind": "text", "char_count": len(txt), **digest}
        res.setdefault("summary", "")
        res.setdefault("sections", [])
        if res["kind"] == "pdf" and res.get("status") is None and res.get("page_count", 0) > len(res["sections"]):
            res["warnings"] = ["部分 PDF 页面没有可提取文本，必要时请先 OCR。"]
        if not res["summary"].strip() and "status" not in res:
            res.update(status="empty", message="文件中没有可读取的文本。")
        res.setdefault("status", "ok")
        res["filename"] = os.path.basename(filename or "uploaded_file")
        if not include_chunks:
            res.pop("chunks", None)
        return res
    except (KeyError, TypeError, ValueError, OSError, zipfile.BadZipFile, ET.ParseError) as e:
        return {"filename": os.path.basename(filename), "kind": "error", "status": "error",
                "summary": "", "message": f"解析失败：{e}", "sections": []}


def parse_file(path: str, *, include_chunks: bool = False) -> Dict:
    with open(path, "rb") as f:
        return parse_file_bytes(path, f.read(), include_chunks=include_chunks)


def main():
    parser = argparse.ArgumentParser(description="MorphUI Spatial 3D Universal Office File Ingestion & Chunker")
    parser.add_argument("--file", required=True, help="Path to .pdf / .docx / .pptx / .xlsx / .csv / .tsv / .md / .txt / .json")
    parser.add_argument("--chunks-dir", type=Path, help="Write all extracted text blocks with their source anchors")
    args = parser.parse_args()
    res = parse_file(args.file, include_chunks=args.chunks_dir is not None)
    chunks = res.pop("chunks", [])
    if args.chunks_dir and chunks:
        args.chunks_dir.mkdir(parents=True, exist_ok=True)
        manifest = []
        for i, chunk in enumerate(chunks, 1):
            path = args.chunks_dir / f"{i:04d}.txt"
            path.write_text(chunk["text"], encoding="utf-8")
            manifest.append({"ref": chunk["ref"], "part": chunk["part"], "file": str(path)})
        res["full_text_chunks"] = manifest
    print(json.dumps(res, ensure_ascii=False, indent=2))
    if res["status"] != "ok":
        raise SystemExit(1)


if __name__ == "__main__":
    main()
