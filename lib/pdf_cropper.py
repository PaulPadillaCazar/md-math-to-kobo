#!/usr/bin/env python3
"""Built-in, zero-k2pdfopt native vector PDF column-cropper and slicer for Kobo Libra B&W.

Uses pdftoppm (layout analysis), Pillow (ink/gutter detection), and Typst 0.15+
(native vector PDF page clipping via #box(clip: true)[#place(...)[#image("...", page: N)]]).
"""

from __future__ import annotations

import os
import pathlib
import re
import shutil
import subprocess
import tempfile
from dataclasses import dataclass

try:
    from PIL import Image
except ImportError as exc:  # pragma: no cover - surfaced clearly at runtime
    Image = None  # type: ignore[assignment]
    _PIL_IMPORT_ERROR = exc
else:
    _PIL_IMPORT_ERROR = None

PORTRAIT_W_MM = 107.0
PORTRAIT_H_MM = 142.2
MARGIN_MM = 4.0
SLICE_GAP_MM = 2.5

INK_THRESHOLD = 245


@dataclass(frozen=True)
class PageSlice:
    page_num: int  # 1-based page index
    x0: int
    y0: int
    x1: int
    y1: int
    img_w: int
    img_h: int
    pack_group: str = ""  # optional marker


def _require_deps() -> tuple[str, str]:
    if Image is None:
        raise RuntimeError(
            f"Python Pillow (PIL) is required for built-in PDF cropping: {_PIL_IMPORT_ERROR}"
        )
    pdftoppm_bin = shutil.which("pdftoppm")
    if not pdftoppm_bin:
        raise RuntimeError("pdftoppm (poppler-utils) is required for built-in PDF cropping.")
    typst_bin = shutil.which("typst")
    if not typst_bin:
        raise RuntimeError("typst is required for built-in PDF cropping. Run ./install-linux.sh.")
    return pdftoppm_bin, typst_bin


def _page_sort_key(path: pathlib.Path) -> int:
    m = re.search(r"-(\d+)\.png$", path.name)
    return int(m.group(1)) if m else 0


def render_analysis_pages(
    input_pdf: pathlib.Path,
    out_dir: pathlib.Path,
    dpi: int = 120,
    prefix: str = "page",
) -> list[pathlib.Path]:
    """Render PDF pages to grayscale PNGs for ink/column layout analysis."""
    pdftoppm_bin, _ = _require_deps()
    out_dir.mkdir(parents=True, exist_ok=True)
    cmd = [pdftoppm_bin, "-png", "-gray", "-r", str(dpi), str(input_pdf), str(out_dir / prefix)]
    res = subprocess.run(cmd, capture_output=True, text=True)
    if res.returncode != 0:
        err = (res.stderr or res.stdout).strip()
        raise RuntimeError(f"pdftoppm failed analyzing '{input_pdf}': {err or f'exit {res.returncode}'}")
    pages = sorted(out_dir.glob(f"{prefix}-*.png"), key=_page_sort_key)
    return pages


def _build_ink_grid(img: "Image.Image", threshold: int = INK_THRESHOLD) -> tuple[int, int, bytes, list[int]]:
    """Return (w, h, binary_ink_bytes[0/1], per_row_ink_counts)."""
    gray = img.convert("L")
    w, h = gray.size
    # Map pixels < threshold -> 1 (ink), else 0 (white)
    lut = [1 if i < threshold else 0 for i in range(256)]
    binary = gray.point(lut).tobytes()
    row_counts = [sum(binary[y * w : (y + 1) * w]) for y in range(h)]
    return w, h, binary, row_counts


def _bbox_in_region(
    binary: bytes,
    img_w: int,
    x_start: int,
    y_start: int,
    x_end: int,
    y_end: int,
    pad: int = 4,
    img_h: int | None = None,
) -> tuple[int, int, int, int] | None:
    """Find tight ink bounding box inside [x_start, x_end) x [y_start, y_end)."""
    if img_h is None:
        img_h = len(binary) // img_w
    min_x = x_end
    max_x = -1
    min_y = y_end
    max_y = -1

    for y in range(y_start, y_end):
        row = binary[y * img_w + x_start : y * img_w + x_end]
        first = row.find(b"\x01")
        if first == -1:
            continue
        last = row.rfind(b"\x01")
        if y < min_y:
            min_y = y
        if y > max_y:
            max_y = y
        lx = x_start + first
        rx = x_start + last + 1
        if lx < min_x:
            min_x = lx
        if rx > max_x:
            max_x = rx

    if max_x == -1:
        return None

    bx0 = max(x_start, min_x - pad)
    by0 = max(y_start, min_y - pad)
    bx1 = min(x_end, max_x + pad)
    by1 = min(y_end, max_y + pad)
    return (bx0, by0, bx1, by1)


def analyze_ink(img: "Image.Image", pad: int = 4) -> tuple[int, int, int, int] | None:
    """Return tight content bounding box (x0, y0, x1, y1) for a page image, or None if blank.

    Conservatively trims narrow isolated left-margin stamps (e.g. arXiv vertical watermarks).
    """
    w, h, binary, _ = _build_ink_grid(img)
    bbox = _bbox_in_region(binary, w, 0, 0, w, h, pad=pad, img_h=h)
    if bbox is None:
        return None

    x0, y0, x1, y1 = bbox
    scan_end = min(x1, x0 + int(0.16 * w))
    max_strip_w = int(0.07 * w)
    min_gap_w = max(8, int(0.025 * w))
    if scan_end - x0 > min_gap_w + 4:
        col_ink = [0] * (scan_end - x0)
        total_ink = 0
        for y in range(y0, y1):
            row_off = y * w
            total_ink += sum(binary[row_off + x0 : row_off + x1])
            seg = binary[row_off + x0 : row_off + scan_end]
            for i, v in enumerate(seg):
                col_ink[i] += v

        # Look for first zero-ink gap >= min_gap_w starting after an initial narrow strip
        strip_end = 0
        while strip_end < len(col_ink) and col_ink[strip_end] > 0:
            strip_end += 1
        if 0 < strip_end <= max_strip_w:
            gap_end = strip_end
            while gap_end < len(col_ink) and col_ink[gap_end] == 0:
                gap_end += 1
            strip_ink = sum(col_ink[:strip_end])
            if (gap_end - strip_end) >= min_gap_w and total_ink > 0 and strip_ink < 0.03 * total_ink:
                new_x0 = x0 + gap_end
                trimmed = _bbox_in_region(binary, w, new_x0, y0, x1, y1, pad=pad, img_h=h)
                if trimmed is not None:
                    return trimmed

    return bbox


def _longest_zero_run_center(counts: list[int], max_ink: int = 0) -> tuple[int, int]:
    """Return (best_run_length, center_index) for contiguous entries <= max_ink."""
    best_len = 0
    best_start = 0
    cur_len = 0
    cur_start = 0
    for i, val in enumerate(counts):
        if val <= max_ink:
            if cur_len == 0:
                cur_start = i
            cur_len += 1
            if cur_len > best_len:
                best_len = cur_len
                best_start = cur_start
        else:
            cur_len = 0
    if best_len == 0:
        return 0, len(counts) // 2
    return best_len, best_start + best_len // 2


def segment_page_regions(
    img: "Image.Image",
    bbox: tuple[int, int, int, int],
    force_single_col: bool = False,
    pad: int = 4,
) -> list[tuple[int, int, int, int]]:
    """Decompose a page into reading-order full-width and 2-column regions."""
    x0, y0, x1, y1 = bbox
    if force_single_col:
        return [bbox]

    w, h, binary, _ = _build_ink_grid(img)
    bw = x1 - x0
    bh = y1 - y0
    if bw <= 0 or bh <= 0:
        return []

    cx0 = x0 + int(bw * 0.43)
    cx1 = x0 + int(bw * 0.57)
    cw = cx1 - cx0
    min_gutter_w = max(10, int(0.018 * bw))
    if cw < min_gutter_w:
        return [bbox]

    # Step 1: check each row inside [y0, y1) for a center white gutter
    has_gutter = [False] * bh
    zero_run_target = b"\x00" * min_gutter_w
    for idx in range(bh):
        y = y0 + idx
        seg = binary[y * w + cx0 : y * w + cx1]
        if zero_run_target in seg:
            has_gutter[idx] = True

    # Step 2: remove short isolated True flickers (< 4px) and bridge blank paragraph gaps (< 24px)
    # so paragraph breaks and figure padding inside 2-column prose stay unified
    raw_gutter = list(has_gutter)
    # Remove short isolated True flickers (< 4px) surrounded by False
    is_two_col = [False] * bh
    i = 0
    while i < bh:
        if raw_gutter[i]:
            j = i
            while j < bh and raw_gutter[j]:
                j += 1
            if j - i >= 4:
                for k in range(i, j):
                    is_two_col[k] = True
            i = j
        else:
            i += 1
    # Bridge short False gaps (< 24px) between two True regions
    i = 0
    while i < bh:
        if not is_two_col[i]:
            j = i
            while j < bh and not is_two_col[j]:
                j += 1
            if i > 0 and j < bh and (j - i) < 24:
                # Check if the gap actually has full-width text (high center ink) vs blank space
                gap_center_ink = sum(
                    sum(binary[(y0 + k) * w + cx0 : (y0 + k) * w + cx1])
                    for k in range(i, j)
                )
                # Only bridge if the gap is mostly empty (blank paragraph space / small dash)
                if gap_center_ink <= max(4, (j - i) * 2):
                    for k in range(i, j):
                        is_two_col[k] = True
            i = j
        else:
            i += 1

    min_two_col_h = max(60, int(0.12 * bh))

    # Group contiguous rows into bands
    bands: list[tuple[bool, int, int]] = []
    i = 0
    while i < bh:
        state = is_two_col[i]
        j = i
        while j < bh and is_two_col[j] == state:
            j += 1
        bands.append((state, y0 + i, y0 + j))
        i = j

    # Merge tiny non-2col bands only if they're pure blank space; validate 2-col bands
    validated: list[tuple[bool, int, int]] = []
    for state, by0, by1 in bands:
        if state and (by1 - by0) >= min_two_col_h:
            mid = (cx0 + cx1) // 2
            left_ink = 0
            right_ink = 0
            for y in range(by0, by1):
                row_off = y * w
                left_ink += sum(binary[row_off + x0 : row_off + mid])
                right_ink += sum(binary[row_off + mid : row_off + x1])
            total = left_ink + right_ink
            if total > 0 and left_ink >= 0.05 * total and right_ink >= 0.05 * total:
                validated.append((True, by0, by1))
            else:
                validated.append((False, by0, by1))
        else:
            validated.append((False, by0, by1))

    # Merge adjacent same-state bands
    merged: list[tuple[bool, int, int]] = []
    for state, by0, by1 in validated:
        if merged and merged[-1][0] == state:
            merged[-1] = (state, merged[-1][1], by1)
        else:
            merged.append((state, by0, by1))

    regions: list[tuple[int, int, int, int]] = []
    for state, by0, by1 in merged:
        if not state:
            rb = _bbox_in_region(binary, w, x0, by0, x1, by1, pad=pad, img_h=h)
            if rb is not None:
                regions.append(rb)
        else:
            # Find best vertical split inside [cx0, cx1) across this band
            col_counts = [0] * cw
            for y in range(by0, by1):
                seg = binary[y * w + cx0 : y * w + cx1]
                for idx, val in enumerate(seg):
                    col_counts[idx] += val
            best_len, best_center = _longest_zero_run_center(col_counts, max_ink=0)
            if best_len == 0:
                # Allow minimal noise (e.g. a thin rule or tiny descender)
                min_c = min(col_counts)
                _, best_center = _longest_zero_run_center(col_counts, max_ink=min_c + 2)
            x_split = cx0 + best_center

            left_box = _bbox_in_region(binary, w, x0, by0, x_split, by1, pad=pad, img_h=h)
            right_box = _bbox_in_region(binary, w, x_split, by0, x1, by1, pad=pad, img_h=h)
            if left_box is not None:
                regions.append(left_box)
            if right_box is not None:
                regions.append(right_box)

    return regions


def slice_region_vertically(
    img: "Image.Image",
    region: tuple[int, int, int, int],
    target_w_mm: float,
    max_h_mm: float,
    pad_y: int = 2,
) -> list[tuple[int, int, int, int]]:
    """Slice a tall region at whitespace rows so it fits comfortably within (target_w_mm, max_h_mm)."""
    x0, y0, x1, y1 = region
    rw = x1 - x0
    rh = y1 - y0
    if rw <= 0 or rh <= 0:
        return []

    max_slice_h_px = max(1, int(rw * (max_h_mm / target_w_mm)))
    if rh <= max_slice_h_px:
        return [region]

    w, h, binary, _ = _build_ink_grid(img)
    # Precompute ink count per row within [x0, x1)
    row_ink = [sum(binary[y * w + x0 : y * w + x1]) for y in range(y0, y1)]

    slices: list[tuple[int, int, int, int]] = []
    cur = 0
    total = y1 - y0

    while cur < total:
        # Advance past leading blank rows
        while cur < total and row_ink[cur] == 0:
            cur += 1
        if cur >= total:
            break

        limit = min(cur + max_slice_h_px, total)
        if limit == total:
            end = total
            while end > cur and row_ink[end - 1] == 0:
                end -= 1
            sy0 = max(y0, y0 + cur - pad_y)
            sy1 = min(y1, y0 + end + pad_y)
            slices.append((x0, sy0, x1, sy1))
            break

        search_floor = cur + int(max_slice_h_px * 0.35)
        cut_idx: int | None = None

        # Prefer a clean >= 3px zero-ink horizontal band closest to limit
        run_len = 0
        for r in range(limit - 1, search_floor - 1, -1):
            if row_ink[r] == 0:
                run_len += 1
                if run_len >= 3:
                    cut_idx = r + run_len // 2
                    break
            else:
                run_len = 0

        # Next fallback: any single zero-ink row closest to limit
        if cut_idx is None:
            for r in range(limit - 1, search_floor - 1, -1):
                if row_ink[r] == 0:
                    cut_idx = r
                    break

        # Last resort for indivisible tall figure: lowest-ink row in window
        if cut_idx is None:
            window = range(search_floor, limit)
            cut_idx = min(window, key=lambda r: row_ink[r])

        end = cut_idx
        while end > cur and row_ink[end - 1] == 0:
            end -= 1
        if end <= cur:
            end = limit
        sy0 = max(0, y0 + cur - pad_y)
        sy1 = min(h, y0 + end + pad_y)
        slices.append((x0, sy0, x1, sy1))
        cur = cut_idx if cut_idx > cur else limit

    return slices


def _preset_geometry(preset: str) -> tuple[float, float, bool, bool]:
    """Return (page_w_mm, page_h_mm, force_single_col, pack_slices)."""
    if preset == "reflow":
        return PORTRAIT_W_MM, PORTRAIT_H_MM, False, True
    if preset == "native-2col":
        return PORTRAIT_W_MM, PORTRAIT_H_MM, False, False
    if preset == "landscape":
        return PORTRAIT_H_MM, PORTRAIT_W_MM, True, True
    raise ValueError(f"Unknown preset: {preset}")


def _emit_typst_source(
    slices: list[PageSlice],
    source_filename: str,
    page_w_mm: float,
    page_h_mm: float,
    margin_mm: float,
    pack_slices: bool,
    is_raster: bool = False,
) -> str:
    printable_w = page_w_mm - 2.0 * margin_mm
    printable_h = page_h_mm - 2.0 * margin_mm - 0.2  # safety slack prevents accidental blank overflow page
    lines = [
        f"#set page(width: {page_w_mm:.2f}mm, height: {page_h_mm:.2f}mm, "
        f"margin: {margin_mm:.2f}mm, fill: rgb(\"#ffffff\"), numbering: none)",
        "#set par(leading: 0pt, spacing: 0pt)",
        "",
    ]

    for idx, sl in enumerate(slices):
        rw = sl.x1 - sl.x0
        rh = sl.y1 - sl.y0
        if rw <= 0 or rh <= 0:
            continue

        # Scale slice to fit printable width, shrinking further only if taller than printable height
        scale = printable_w / float(rw)
        disp_h = rh * scale
        if disp_h > printable_h:
            scale = printable_h / float(rh)
        disp_w = rw * scale
        disp_h = rh * scale

        gap = f"{SLICE_GAP_MM:.2f}mm" if (pack_slices and idx + 1 < len(slices)) else "0pt"
        if is_raster:
            lines.append(
                f"#block(width: 100%, above: 0pt, below: {gap}, breakable: false)["
                f"#align(center)[#image(\"{source_filename}-{idx}.png\", width: {disp_w:.3f}mm)]"
                "]"
            )
        else:
            full_w = sl.img_w * scale
            full_h = sl.img_h * scale
            dx = -sl.x0 * scale
            dy = -sl.y0 * scale
            # Typst 0.15 clamps auto-height PDF #image() inside a fixed-height clipped container,
            # so pass BOTH explicit width and height on #image().
            lines.append(
                f"#block(width: 100%, above: 0pt, below: {gap}, breakable: false)["
                f"#align(center)[#block(width: {disp_w:.3f}mm, height: {disp_h:.3f}mm, clip: true)["
                f"#place(top + left, dx: {dx:.3f}mm, dy: {dy:.3f}mm)["
                f"#image(\"{source_filename}\", page: {sl.page_num}, width: {full_w:.3f}mm, height: {full_h:.3f}mm)"
                "]]]]"
            )

        if not pack_slices and idx + 1 < len(slices):
            lines.append("#pagebreak()")

    return "\n".join(lines) + "\n"


def _normalize_pdf_with_gs(input_pdf: pathlib.Path, out_pdf: pathlib.Path) -> bool:
    gs_bin = shutil.which("gs")
    if not gs_bin:
        return False
    cmd = [
        gs_bin,
        "-dNOPAUSE",
        "-dBATCH",
        "-dSAFER",
        "-dQUIET",
        "-sDEVICE=pdfwrite",
        "-dCompatibilityLevel=1.5",
        f"-sOutputFile={out_pdf}",
        str(input_pdf),
    ]
    res = subprocess.run(cmd, capture_output=True, text=True)
    return res.returncode == 0 and out_pdf.is_file() and out_pdf.stat().st_size > 0


def _compile_typst(typ_file: pathlib.Path, root_dir: pathlib.Path, output_pdf: pathlib.Path) -> subprocess.CompletedProcess[str]:
    cmd = ["typst", "compile", "--root", str(root_dir), str(typ_file), str(output_pdf)]
    return subprocess.run(cmd, capture_output=True, text=True)


def convert_pdf_vector(
    input_pdf: pathlib.Path,
    output_pdf: pathlib.Path,
    preset: str = "reflow",
    analysis_dpi: int = 120,
) -> None:
    """Convert any PDF into a Kobo Libra B&W PDF via native vector column-cropping and slicing."""
    pdftoppm_bin, _ = _require_deps()
    if output_pdf.resolve() == input_pdf.resolve():
        raise RuntimeError(f"Refusing to overwrite input PDF: {input_pdf}")

    page_w_mm, page_h_mm, force_single_col, pack_slices = _preset_geometry(preset)
    printable_w = page_w_mm - 2.0 * MARGIN_MM
    printable_h = page_h_mm - 2.0 * MARGIN_MM
    output_pdf.parent.mkdir(parents=True, exist_ok=True)

    with tempfile.TemporaryDirectory(prefix="kobo-vec-") as tmp_raw:
        tmp_dir = pathlib.Path(tmp_raw)
        pages_dir = tmp_dir / "pages"
        page_pngs = render_analysis_pages(input_pdf, pages_dir, dpi=analysis_dpi)
        if not page_pngs:
            raise RuntimeError(f"No pages could be rendered from '{input_pdf}'.")

        slices: list[PageSlice] = []
        for page_num, png_path in enumerate(page_pngs, start=1):
            with Image.open(png_path) as img:
                bbox = analyze_ink(img)
                if bbox is None:
                    continue
                regions = segment_page_regions(img, bbox, force_single_col=force_single_col)
                w, h = img.size
                for reg in regions:
                    for sl in slice_region_vertically(img, reg, printable_w, printable_h):
                        slices.append(
                            PageSlice(
                                page_num=page_num,
                                x0=sl[0],
                                y0=sl[1],
                                x1=sl[2],
                                y1=sl[3],
                                img_w=w,
                                img_h=h,
                            )
                        )

        if not slices:
            raise RuntimeError(f"PDF '{input_pdf}' appears to contain only blank pages.")

        # Stage source PDF inside tmp_dir so Typst --root stays scoped to tmp_dir
        staged_pdf = tmp_dir / "source.pdf"
        shutil.copy2(input_pdf, staged_pdf)

        build_typ = tmp_dir / "build.typ"
        build_typ.write_text(
            _emit_typst_source(slices, "source.pdf", page_w_mm, page_h_mm, MARGIN_MM, pack_slices),
            encoding="utf-8",
        )
        res = _compile_typst(build_typ, tmp_dir, output_pdf)
        if res.returncode == 0 and output_pdf.is_file():
            return

        # Resilience fallback 1: normalize PDF via Ghostscript and retry vector compile
        norm_pdf = tmp_dir / "norm.pdf"
        if _normalize_pdf_with_gs(input_pdf, norm_pdf):
            build_typ.write_text(
                _emit_typst_source(slices, "norm.pdf", page_w_mm, page_h_mm, MARGIN_MM, pack_slices),
                encoding="utf-8",
            )
            res2 = _compile_typst(build_typ, tmp_dir, output_pdf)
            if res2.returncode == 0 and output_pdf.is_file():
                return

        # Resilience fallback 2: high-res 300 DPI cropped grayscale PNGs embedded in Typst
        hi_dir = tmp_dir / "hi"
        hi_pngs = render_analysis_pages(input_pdf, hi_dir, dpi=300, prefix="hi")
        if len(hi_pngs) >= len(page_pngs):
            hi_prefix = "slice"
            for idx, sl in enumerate(slices):
                with Image.open(hi_pngs[sl.page_num - 1]) as hi_img:
                    sx = hi_img.size[0] / float(sl.img_w)
                    sy = hi_img.size[1] / float(sl.img_h)
                    crop_box = (
                        max(0, int(round(sl.x0 * sx))),
                        max(0, int(round(sl.y0 * sy))),
                        min(hi_img.size[0], int(round(sl.x1 * sx))),
                        min(hi_img.size[1], int(round(sl.y1 * sy))),
                    )
                    hi_img.crop(crop_box).save(tmp_dir / f"{hi_prefix}-{idx}.png")
            build_typ.write_text(
                _emit_typst_source(
                    slices, hi_prefix, page_w_mm, page_h_mm, MARGIN_MM, pack_slices, is_raster=True
                ),
                encoding="utf-8",
            )
            res3 = _compile_typst(build_typ, tmp_dir, output_pdf)
            if res3.returncode == 0 and output_pdf.is_file():
                return

        err = (res.stderr or res.stdout).strip()
        raise RuntimeError(f"Typst vector PDF assembly failed for '{input_pdf}': {err or f'exit {res.returncode}'}")
