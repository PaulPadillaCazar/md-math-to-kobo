#!/usr/bin/env bash
# Converts Markdown (.md), LaTeX/arXiv (.tex, .tar.gz, .zip, arXiv ID/URL), or PDF journal papers
# into Kobo Libra B&W sized PDFs.
set -uo pipefail

SCRIPT_DIR="$(dirname "$(readlink -f "${BASH_SOURCE[0]}")")"
TEMPLATE_PATH="$SCRIPT_DIR/kobo-libra.typ"
CONVERTER_PY="$SCRIPT_DIR/lib/paper_converter.py"

# Ensure ~/.local/bin (and XDG_BIN_HOME) are on PATH even when launched from GUI menus
BIN_DIR="${XDG_BIN_HOME:-$HOME/.local/bin}"
for candidate in "$BIN_DIR" "$HOME/.local/bin"; do
    if [[ -d "$candidate" && ":${PATH}:" != *":${candidate}:"* ]]; then
        PATH="${candidate}:${PATH}"
    fi
done
export PATH

GUI_MODE=0
PASS_ARGS=()
INPUT_ARGS=()

usage() {
    cat <<'EOF'
Usage: convert-to-kobo.sh [OPTIONS] <input1> [<input2> ...]

Converts Markdown notes, LaTeX/arXiv papers, or journal PDFs into
107.0mm x 142.2mm monochrome PDFs tailored for a 7-inch Kobo Libra B&W e-reader.

Supported inputs:
  .md, .markdown, .mdown, .mkd   -> <name>.pdf (Pandoc + Typst)
  .tex, .ltx                     -> <name>-kobo.pdf (Pandoc + Typst, EPS->PDF via gs)
  .tar.gz, .tgz, .tar, .zip, .gz -> <name>-kobo.pdf (extracts root .tex or PDF-only)
  arXiv ID or URL                -> <id>-kobo.pdf (e-print .tex; auto-fallback to PDF engine)
  .pdf                           -> <name>-kobo.pdf (built-in native vector crop/slice; optional k2pdfopt)

Options:
  --preset <name>   PDF layout preset: reflow (default), native-2col, landscape
  --engine <name>   PDF engine: auto (default), vector (built-in), k2pdfopt (optional)
  -o, --out-dir <d> Write generated PDF(s) to directory <d>
  --save-md         Also export Markdown (<name>-kobo.md) for .tex / arXiv inputs
  --no-fallback     Do not fall back to arXiv PDF optimization if .tex source is missing/fails
  --min-quality <n> Minimum LaTeX->Typst quality score 0-10 (default: 8.0; 0 disables fallback)
  --gui             Show desktop notifications (notify-send) on success and a dialog
                    (kdialog/zenity) on error (used by Dolphin Service Menus)
  -h, --help        Show this help message and exit
EOF
}

while [[ $# -gt 0 ]]; do
    case "$1" in
        --gui)
            GUI_MODE=1
            shift
            ;;
        --preset|--engine|--min-quality|-o|--out-dir)
            if [[ $# -lt 2 || -z "${2:-}" ]]; then
                echo "Error: $1 requires a value." >&2
                exit 1
            fi
            PASS_ARGS+=("$1" "$2")
            shift 2
            ;;
        --preset=*|--engine=*|--min-quality=*|--out-dir=*)
            PASS_ARGS+=("$1")
            shift
            ;;
        --save-md|--no-fallback)
            PASS_ARGS+=("$1")
            shift
            ;;
        -h|--help)
            usage
            exit 0
            ;;
        --)
            shift
            while [[ $# -gt 0 ]]; do
                INPUT_ARGS+=("$1")
                shift
            done
            ;;
        -*)
            echo "Error: Unknown option '$1'." >&2
            usage >&2
            exit 1
            ;;
        *)
            INPUT_ARGS+=("$1")
            shift
            ;;
    esac
done

report_error_gui() {
    local full_msg="$1"
    local line_count
    line_count="$(printf '%s\n' "$full_msg" | wc -l)"
    if command -v kdialog >/dev/null 2>&1; then
        if [[ "$line_count" -le 12 && "${#full_msg}" -le 700 ]]; then
            kdialog --title "Kobo PDF Conversion Failed" --error "$full_msg" >/dev/null 2>&1 || true
        else
            local tmp_err
            tmp_err="$(mktemp)"
            printf '%s\n' "$full_msg" > "$tmp_err"
            kdialog --title "Kobo PDF Conversion Failed" --textbox "$tmp_err" 720 420 >/dev/null 2>&1 || true
            rm -f -- "$tmp_err"
        fi
    elif command -v zenity >/dev/null 2>&1; then
        zenity --error --title="Kobo PDF Conversion Failed" --text="$full_msg" >/dev/null 2>&1 || true
    elif command -v notify-send >/dev/null 2>&1; then
        notify-send -u critical -a "Kobo PDF Converter" "Kobo PDF Conversion Failed" "$full_msg" >/dev/null 2>&1 || true
    fi
}

if ! command -v python3 >/dev/null 2>&1; then
    msg="python3 was not found on PATH."
    echo "" >&2
    echo "=== Kobo PDF Conversion Failed ===" >&2
    echo "$msg" >&2
    echo "" >&2
    [[ "$GUI_MODE" -eq 1 ]] && report_error_gui "$msg"
    exit 1
fi

if [[ ! -f "$CONVERTER_PY" ]]; then
    msg="Converter module not found: $CONVERTER_PY"
    echo "" >&2
    echo "=== Kobo PDF Conversion Failed ===" >&2
    echo "$msg" >&2
    echo "" >&2
    [[ "$GUI_MODE" -eq 1 ]] && report_error_gui "$msg"
    exit 1
fi

if [[ "$GUI_MODE" -eq 1 ]]; then
    tmp_err="$(mktemp)"
    out_lines="$(python3 "$CONVERTER_PY" --template "$TEMPLATE_PATH" --print-outputs "${PASS_ARGS[@]}" -- "${INPUT_ARGS[@]}" 2>"$tmp_err")"
    rc=$?
    err_text="$(cat "$tmp_err")"
    rm -f -- "$tmp_err"

    if [[ "$rc" -ne 0 ]]; then
        printf '%s\n' "$err_text" >&2
        report_error_gui "$err_text"
        exit "$rc"
    fi

    if [[ -n "$err_text" ]]; then
        printf '%s\n' "$err_text" >&2
    fi

    if command -v notify-send >/dev/null 2>&1; then
        mapfile -t converted_files <<< "$out_lines"
        # Filter empty lines
        valid_files=()
        for f in "${converted_files[@]}"; do
            [[ -n "$f" ]] && valid_files+=("$f")
        done
        if [[ "${#valid_files[@]}" -eq 1 ]]; then
            notify-send -a "Kobo PDF Converter" -i application-pdf "Converted to Kobo PDF" "Saved $(basename -- "${valid_files[0]}")" >/dev/null 2>&1 || true
        elif [[ "${#valid_files[@]}" -gt 1 ]]; then
            notify-send -a "Kobo PDF Converter" -i application-pdf "Converted to Kobo PDF" "Converted ${#valid_files[@]} files to Kobo PDF" >/dev/null 2>&1 || true
        fi
    fi
    exit 0
else
    exec python3 "$CONVERTER_PY" --template "$TEMPLATE_PATH" "${PASS_ARGS[@]}" -- "${INPUT_ARGS[@]}"
fi
