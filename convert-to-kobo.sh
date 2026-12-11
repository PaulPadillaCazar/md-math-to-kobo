#!/usr/bin/env bash
# Converts one or more Markdown (.md) files into Kobo Libra B&W sized PDFs using Pandoc and Typst.
set -uo pipefail

SCRIPT_DIR="$(dirname "$(readlink -f "${BASH_SOURCE[0]}")")"
TEMPLATE_PATH="$SCRIPT_DIR/kobo-libra.typ"

# Ensure ~/.local/bin (and XDG_BIN_HOME) are on PATH even when launched from GUI menus
BIN_DIR="${XDG_BIN_HOME:-$HOME/.local/bin}"
for candidate in "$BIN_DIR" "$HOME/.local/bin"; do
    if [[ -d "$candidate" && ":${PATH}:" != *":${candidate}:"* ]]; then
        PATH="${candidate}:${PATH}"
    fi
done
export PATH

GUI_MODE=0
INPUT_FILES=()
ERRORS=()
CONVERTED_FILES=()

usage() {
    cat <<'EOF'
Usage: convert-to-kobo.sh [--gui] <file1.md> [<file2.md> ...]

Converts one or more Markdown files (.md, .markdown, .mdown, .mkd) into
107.0mm x 142.2mm monochrome PDFs tailored for a 7-inch Kobo Libra e-reader.
Each generated PDF is saved alongside its source Markdown file.

Options:
  --gui       Show desktop notifications (notify-send) on success and a dialog
              (kdialog/zenity) on error (used by Dolphin Service Menu)
  -h, --help  Show this help message and exit
EOF
}

while [[ $# -gt 0 ]]; do
    case "$1" in
        --gui)
            GUI_MODE=1
            shift
            ;;
        -h|--help)
            usage
            exit 0
            ;;
        --)
            shift
            while [[ $# -gt 0 ]]; do
                INPUT_FILES+=("$1")
                shift
            done
            ;;
        -*)
            echo "Error: Unknown option '$1'." >&2
            usage >&2
            exit 1
            ;;
        *)
            INPUT_FILES+=("$1")
            shift
            ;;
    esac
done

report_errors() {
    local -a messages=("$@")
    local full_msg=""
    local line_count=0

    {
        echo ""
        echo "=== Kobo PDF Conversion Failed ==="
        for msg in "${messages[@]}"; do
            echo "$msg"
        done
        echo ""
    } >&2

    for msg in "${messages[@]}"; do
        if [[ -n "$full_msg" ]]; then
            full_msg+=$'\n\n'
        fi
        full_msg+="$msg"
    done

    if [[ "$GUI_MODE" -eq 1 ]]; then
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
    fi
}

if [[ "${#INPUT_FILES[@]}" -eq 0 ]]; then
    report_errors "No input Markdown (.md) files were provided." "Usage: convert-to-kobo [--gui] <file1.md> [<file2.md> ...]"
    exit 1
fi

if [[ ! -f "$TEMPLATE_PATH" ]]; then
    report_errors "Template file not found: $TEMPLATE_PATH"
    exit 1
fi

if ! command -v pandoc >/dev/null 2>&1; then
    report_errors "pandoc was not found on PATH. Run $SCRIPT_DIR/install-linux.sh to install Pandoc 3.14+."
    exit 1
fi

if ! command -v typst >/dev/null 2>&1; then
    report_errors "typst was not found on PATH. Run $SCRIPT_DIR/install-linux.sh to install Typst 0.15+."
    exit 1
fi

for raw_path in "${INPUT_FILES[@]}"; do
    # Skip empty/whitespace arguments
    if [[ -z "${raw_path//[[:space:]]/}" ]]; then
        continue
    fi

    if [[ ! -f "$raw_path" ]]; then
        ERRORS+=("File not found: $raw_path")
        continue
    fi

    if ! full_path="$(realpath -- "$raw_path" 2>&1)"; then
        ERRORS+=("Invalid file path '$raw_path': $full_path")
        continue
    fi

    file_name="$(basename -- "$full_path")"
    ext=""
    if [[ "$file_name" == *.* ]]; then
        ext=".${file_name##*.}"
    fi
    ext_lower="${ext,,}"

    case "$ext_lower" in
        .md|.markdown|.mdown|.mkd) ;;
        *)
            ERRORS+=("Skipped non-Markdown file: $full_path")
            continue
            ;;
    esac

    source_dir="$(dirname -- "$full_path")"
    base_name="${file_name%.*}"
    output_pdf="$source_dir/$base_name.pdf"

    pandoc_output=""
    if pandoc_output="$(cd "$source_dir" && pandoc "$full_path" -o "$output_pdf" --pdf-engine=typst --include-in-header="$TEMPLATE_PATH" 2>&1)"; then
        CONVERTED_FILES+=("$output_pdf")
    else
        exit_code=$?
        details="$(printf '%s' "$pandoc_output" | sed -e 's/^[[:space:]]*//' -e 's/[[:space:]]*$//')"
        if [[ -z "$details" ]]; then
            details="Pandoc exited with code $exit_code."
        fi
        ERRORS+=("Failed converting '$full_path':"$'\n'"$details")
    fi
done

if [[ "${#ERRORS[@]}" -gt 0 ]]; then
    report_errors "${ERRORS[@]}"
    exit 1
fi

if [[ "${#CONVERTED_FILES[@]}" -eq 0 ]]; then
    report_errors "No valid input Markdown (.md) files were provided."
    exit 1
fi

if [[ "$GUI_MODE" -eq 1 ]] && command -v notify-send >/dev/null 2>&1; then
    if [[ "${#CONVERTED_FILES[@]}" -eq 1 ]]; then
        notify-send -a "Kobo PDF Converter" -i application-pdf "Converted to Kobo PDF" "Saved $(basename -- "${CONVERTED_FILES[0]}")" >/dev/null 2>&1 || true
    else
        notify-send -a "Kobo PDF Converter" -i application-pdf "Converted to Kobo PDF" "Converted ${#CONVERTED_FILES[@]} Markdown files to PDF" >/dev/null 2>&1 || true
    fi
fi

exit 0
