#!/usr/bin/env bash
# Automated diagnostic and regression test suite for the Kobo Libra Markdown-to-PDF converter on Linux.
set -uo pipefail

SCRIPT_DIR="$(dirname "$(readlink -f "${BASH_SOURCE[0]}")")"
TEMPLATE_PATH="$SCRIPT_DIR/kobo-libra.typ"
CONVERTER_PATH="$SCRIPT_DIR/convert-to-kobo.sh"
INSTALLER_PATH="$SCRIPT_DIR/install-linux.sh"

BIN_DIR="${XDG_BIN_HOME:-$HOME/.local/bin}"
CLI_LINK="$BIN_DIR/convert-to-kobo"
SERVICEMENU_FILE="${XDG_DATA_HOME:-$HOME/.local/share}/kio/servicemenus/convert-to-kobo.desktop"
PDF_SERVICEMENU_FILE="${XDG_DATA_HOME:-$HOME/.local/share}/kio/servicemenus/convert-to-kobo-pdf.desktop"
CONVERTER_PY="$SCRIPT_DIR/lib/paper_converter.py"
PDF_CROPPER_PY="$SCRIPT_DIR/lib/pdf_cropper.py"

for candidate in "$BIN_DIR" "$HOME/.local/bin"; do
    if [[ -d "$candidate" && ":${PATH}:" != *":${candidate}:"* ]]; then
        PATH="${candidate}:${PATH}"
    fi
done
export PATH

KEEP_TEMP=0
EXTRA_FILES=()

usage() {
    cat <<'EOF'
Usage: ./run-diagnostics.sh [OPTIONS] [extra1.md ...]

Verifies:
  1. Pandoc (3.14+) & Typst (0.15+) installation and versions
  2. Core Linux workspace files, CLI symlink, and KDE Dolphin Service Menu
  3. Pandoc <-> Typst math-symbol compatibility matrix
  4. End-to-end conversion of built-in fixtures (sample-test.md, tests/chapter1-benchmark.md) and optional extra files
  5. Zero Pandoc/Typst warnings and exact 107.0mm x 142.2mm PDF MediaBox on every page
  6. Error-handling path (non-zero exit code + diagnostic banner on missing file)

Options:
  --extra <file.md>  Validate an additional Markdown file (repeatable; positional args also work)
  --keep-temp        Keep temporary diagnostic files after completion
  -h, --help         Show this help message and exit
EOF
}

while [[ $# -gt 0 ]]; do
    case "$1" in
        --extra)
            if [[ $# -lt 2 || -z "${2:-}" ]]; then
                echo "Error: --extra requires a file path." >&2
                exit 1
            fi
            EXTRA_FILES+=("$2")
            shift 2
            ;;
        --keep-temp)
            KEEP_TEMP=1
            shift
            ;;
        -h|--help)
            usage
            exit 0
            ;;
        --)
            shift
            while [[ $# -gt 0 ]]; do
                EXTRA_FILES+=("$1")
                shift
            done
            ;;
        -*)
            echo "Error: Unknown option '$1'." >&2
            usage >&2
            exit 1
            ;;
        *)
            EXTRA_FILES+=("$1")
            shift
            ;;
    esac
done

if [[ -t 1 ]]; then
    C_GREEN=$'\033[32m'
    C_RED=$'\033[31m'
    C_CYAN=$'\033[36m'
    C_YELLOW=$'\033[33m'
    C_RESET=$'\033[0m'
else
    C_GREEN=""
    C_RED=""
    C_CYAN=""
    C_YELLOW=""
    C_RESET=""
fi

PASS_COUNT=0
FAIL_COUNT=0

add_check_result() {
    local name="$1"
    local passed="$2"
    local details="$3"

    if [[ "$passed" -eq 1 ]]; then
        PASS_COUNT=$((PASS_COUNT + 1))
        printf '%s[PASS] %s - %s%s\n' "$C_GREEN" "$name" "$details" "$C_RESET"
    else
        FAIL_COUNT=$((FAIL_COUNT + 1))
        printf '%s[FAIL] %s - %s%s\n' "$C_RED" "$name" "$details" "$C_RESET"
    fi
}

version_ge() {
    local v1="$1"
    local v2="$2"
    [[ "$(printf '%s\n%s\n' "$v2" "$v1" | sort -V | head -n1)" == "$v2" ]]
}

test_pdf_geometry() {
    local pdf_path="$1"
    local expected_w="${2:-107.0}"
    local expected_h="${3:-142.2}"
    python3 - "$pdf_path" "$expected_w" "$expected_h" <<'PY'
import os
import re
import sys

pdf_path = sys.argv[1]
expected_w = float(sys.argv[2])
expected_h = float(sys.argv[3])
tolerance = 0.15

if not os.path.isfile(pdf_path):
    print(f"INVALID|0|PDF not found: {pdf_path}")
    sys.exit(0)

size = os.path.getsize(pdf_path)
if size < 1000:
    print(f"INVALID|0|PDF unexpectedly small ({size} bytes)")
    sys.exit(0)

with open(pdf_path, "rb") as f:
    ascii_text = f.read().decode("latin-1", errors="ignore")

matches = re.findall(r"/MediaBox\s*\[\s*([0-9.\s]+)\]", ascii_text)
if not matches:
    print("INVALID|0|No /MediaBox entries found in PDF")
    sys.exit(0)

bad_pages = []
for idx, raw in enumerate(matches, start=1):
    parts = raw.strip().split()
    if len(parts) < 4:
        bad_pages.append(f"p{idx}(malformed)")
        continue
    try:
        x0, y0, x1, y1 = (float(parts[0]), float(parts[1]), float(parts[2]), float(parts[3]))
    except ValueError:
        bad_pages.append(f"p{idx}(parse-error)")
        continue
    w_mm = round((x1 - x0) * 25.4 / 72.0, 2)
    h_mm = round((y1 - y0) * 25.4 / 72.0, 2)
    if abs(w_mm - expected_w) > tolerance or abs(h_mm - expected_h) > tolerance:
        bad_pages.append(f"p{idx}({w_mm}x{h_mm}mm)")

if bad_pages:
    print(f"INVALID|{len(matches)}|Page size mismatch (expected {expected_w}x{expected_h}mm): {', '.join(bad_pages)}")
else:
    kb = round(size / 1024.0, 1)
    print(f"VALID|{len(matches)}|{len(matches)} pages, all {expected_w}mm x {expected_h}mm ({kb} KB)")
PY
}

echo ""
printf '%s=== Kobo Libra Markdown-to-PDF Diagnostics (Linux) ===%s\n' "$C_CYAN" "$C_RESET"
echo ""

# 1. Check Pandoc & Typst
if pandoc_path="$(command -v pandoc 2>/dev/null)"; then
    pandoc_line="$(pandoc --version | head -n1)"
    pandoc_ver="$(printf '%s' "$pandoc_line" | awk '{print $2}')"
    if version_ge "$pandoc_ver" "3.14"; then
        add_check_result "Pandoc installed" 1 "$pandoc_line ($pandoc_path)"
    else
        add_check_result "Pandoc installed" 0 "$pandoc_line < 3.14 ($pandoc_path)"
    fi
else
    add_check_result "Pandoc installed" 0 "pandoc not found on PATH"
fi

if typst_path="$(command -v typst 2>/dev/null)"; then
    typst_line="$(typst --version | head -n1)"
    typst_ver="$(printf '%s' "$typst_line" | awk '{print $2}')"
    if version_ge "$typst_ver" "0.15"; then
        add_check_result "Typst installed" 1 "$typst_line ($typst_path)"
    else
        add_check_result "Typst installed" 0 "$typst_line < 0.15 ($typst_path)"
    fi
else
    add_check_result "Typst installed" 0 "typst not found on PATH"
fi

# 2. Core workspace files, CLI symlink, and Dolphin Service Menus
missing_core=()
for f in "$TEMPLATE_PATH" "$CONVERTER_PATH" "$INSTALLER_PATH" "$CONVERTER_PY" "$PDF_CROPPER_PY"; do
    if [[ ! -f "$f" ]]; then
        missing_core+=("$(basename -- "$f")")
    fi
done
non_exec=()
for f in "$CONVERTER_PATH" "$INSTALLER_PATH" "$SCRIPT_DIR/run-diagnostics.sh"; do
    if [[ -f "$f" && ! -x "$f" ]]; then
        non_exec+=("$(basename -- "$f")")
    fi
done
if [[ "${#missing_core[@]}" -eq 0 && "${#non_exec[@]}" -eq 0 ]]; then
    add_check_result "Workspace files present" 1 "kobo-libra.typ, convert-to-kobo.sh, install-linux.sh, lib/paper_converter.py, lib/pdf_cropper.py"
else
    details=""
    [[ "${#missing_core[@]}" -gt 0 ]] && details+="Missing: ${missing_core[*]}. "
    [[ "${#non_exec[@]}" -gt 0 ]] && details+="Not executable: ${non_exec[*]}."
    add_check_result "Workspace files present" 0 "$details"
fi

if [[ -L "$CLI_LINK" || -e "$CLI_LINK" ]]; then
    resolved_cli="$(readlink -f -- "$CLI_LINK" 2>/dev/null || true)"
    resolved_conv="$(readlink -f -- "$CONVERTER_PATH" 2>/dev/null || true)"
    if [[ "$resolved_cli" == "$resolved_conv" ]]; then
        add_check_result "CLI symlink installed" 1 "$CLI_LINK -> $resolved_cli"
    else
        add_check_result "CLI symlink installed" 0 "$CLI_LINK resolves to '$resolved_cli' (expected '$resolved_conv')"
    fi
else
    add_check_result "CLI symlink installed" 0 "Not found at $CLI_LINK (run ./install-linux.sh)"
fi

if [[ -r "$SERVICEMENU_FILE" ]]; then
    exec_line="$(grep -E '^Exec=' "$SERVICEMENU_FILE" | head -n1 || true)"
    if [[ "$exec_line" == *"$CONVERTER_PATH"* ]]; then
        add_check_result "Dolphin Service Menu" 1 "$SERVICEMENU_FILE ($exec_line)"
    else
        add_check_result "Dolphin Service Menu" 0 "Exec target mismatch in $SERVICEMENU_FILE ($exec_line)"
    fi
else
    add_check_result "Dolphin Service Menu" 0 "Not found at $SERVICEMENU_FILE (run ./install-linux.sh)"
fi

if [[ -r "$PDF_SERVICEMENU_FILE" ]]; then
    pdf_exec_count="$(grep -cE "^Exec=.*convert-to-kobo\\.sh.*--preset" "$PDF_SERVICEMENU_FILE" || true)"
    if [[ "$pdf_exec_count" -ge 3 ]]; then
        add_check_result "Dolphin PDF submenu" 1 "$PDF_SERVICEMENU_FILE ($pdf_exec_count presets)"
    else
        add_check_result "Dolphin PDF submenu" 0 "Expected 3 preset actions in $PDF_SERVICEMENU_FILE (found $pdf_exec_count)"
    fi
else
    add_check_result "Dolphin PDF submenu" 0 "Not found at $PDF_SERVICEMENU_FILE (run ./install-linux.sh)"
fi

# 2b. Python unit tests
if unit_out="$(python3 -m unittest discover -s "$SCRIPT_DIR/tests" -p "test_*.py" 2>&1)"; then
    unit_summary="$(printf '%s\n' "$unit_out" | tail -n1)"
    add_check_result "Python unit tests" 1 "$unit_summary"
else
    add_check_result "Python unit tests" 0 "$(printf '%s\n' "$unit_out" | tail -n 8)"
fi

# 3. Pandoc <-> Typst math-symbol compatibility matrix
TEMP_DIR="$(mktemp -d "${TMPDIR:-/tmp}/kobo-diag-XXXXXX")"
cleanup() {
    if [[ "$KEEP_TEMP" -eq 0 && -d "$TEMP_DIR" ]]; then
        rm -rf -- "$TEMP_DIR"
    fi
}
trap cleanup EXIT

MATH_MATRIX_MD="$TEMP_DIR/math-symbol-matrix.md"
MATH_MATRIX_PDF="$TEMP_DIR/math-symbol-matrix.pdf"
cat > "$MATH_MATRIX_MD" <<'EOF'
# Math Symbol & Layout Compatibility Matrix

Set & relation symbols: $\mathcal{P}_{x_0} \triangleq (x_0 + \operatorname{Im}(S)) \cap \mathbb{R}_{\ge 0}^n$, $\cap \bigcap \sqcap \bigsqcap \cup \bigcup \sqcup \bigsqcup \uplus \biguplus$.

Logic & membership: $\emptyset \varnothing \in \notin \ni \subset \supset \subseteq \supseteq \subsetneq \supsetneq \forall \exists \nexists \neg \land \lor \bigwedge \bigvee \vdash \models$.

Comparisons & arrows: $\le \ge \neq \approx \equiv \cong \sim \simeq \propto \triangleq \doteq \succeq \preceq \implies \iff \to \mapsto \xrightarrow{\lambda_j(x)}$.

Circled & binary operators: $\pm \mp \times \div \cdot \ast \star \circ \bullet \oplus \ominus \otimes \oslash \odot \bigoplus \bigotimes \bigodot \setminus \wr$.

Calculus & delimiters: $\sum \prod \coprod \int \iint \iiint \oint \partial \nabla \infty \hbar \ell \wp \Re \Im \aleph \langle \rangle \lfloor \rfloor \lceil \rceil \| \mid \nmid \parallel \perp \angle \blacksquare$.

Oversized display equation auto-scaling test:

$$H_0^{(d)} = \begin{bmatrix} 1 & m_1 & \cdots & m_d \\ m_1 & m_2 & \cdots & m_{d+1} \\ \vdots & \vdots & \ddots & \vdots \\ m_d & m_{d+1} & \cdots & m_{2d} \end{bmatrix} \succeq 0, \qquad H_1^{(d)} = \begin{bmatrix} m_1 & m_2 & \cdots & m_{d+1} \\ m_2 & m_3 & \cdots & m_{d+2} \\ \vdots & \vdots & \ddots & \vdots \\ m_{d+1} & m_{d+2} & \cdots & m_{2d+1} \end{bmatrix} \succeq 0$$
EOF

matrix_out="$(pandoc "$MATH_MATRIX_MD" -o "$MATH_MATRIX_PDF" --pdf-engine=typst --include-in-header="$TEMPLATE_PATH" 2>&1)"
matrix_exit=$?
matrix_trimmed="$(printf '%s' "$matrix_out" | sed -e 's/^[[:space:]]*//' -e 's/[[:space:]]*$//')"
if [[ "$matrix_exit" -eq 0 && -z "$matrix_trimmed" ]]; then
    geom="$(test_pdf_geometry "$MATH_MATRIX_PDF")"
    IFS='|' read -r g_status _ g_msg <<< "$geom"
    if [[ "$g_status" == "VALID" ]]; then
        add_check_result "Math symbol & wide-equation matrix" 1 "$g_msg"
    else
        add_check_result "Math symbol & wide-equation matrix" 0 "$g_msg"
    fi
else
    add_check_result "Math symbol & wide-equation matrix" 0 "Exit=$matrix_exit; $matrix_trimmed"
fi

# 4. End-to-end fixture conversions (direct pandoc warning check + convert-to-kobo.sh + PDF geometry)
FIXTURES=()
for default_fixture in "$SCRIPT_DIR/sample-test.md" "$SCRIPT_DIR/tests/chapter1-benchmark.md"; do
    if [[ -f "$default_fixture" ]]; then
        FIXTURES+=("$default_fixture")
    fi
done
for extra in "${EXTRA_FILES[@]}"; do
    if [[ -n "${extra//[[:space:]]/}" ]]; then
        FIXTURES+=("$(realpath -m -- "$extra")")
    fi
done

for md_file in "${FIXTURES[@]}"; do
    label="$(basename -- "$md_file")"
    if [[ ! -f "$md_file" ]]; then
        add_check_result "Fixture: $label" 0 "File not found: $md_file"
        continue
    fi

    dir="$(dirname -- "$md_file")"
    file_name="$(basename -- "$md_file")"
    pdf_file="$dir/${file_name%.*}.pdf"

    warn_out="$( (cd "$dir" && pandoc "$md_file" -o "$pdf_file" --pdf-engine=typst --include-in-header="$TEMPLATE_PATH") 2>&1 )"
    warn_exit=$?
    warn_trimmed="$(printf '%s' "$warn_out" | sed -e 's/^[[:space:]]*//' -e 's/[[:space:]]*$//')"

    sh_out="$("$CONVERTER_PATH" "$md_file" 2>&1)"
    sh_exit=$?
    sh_trimmed="$(printf '%s' "$sh_out" | sed -e 's/^[[:space:]]*//' -e 's/[[:space:]]*$//')"

    if [[ "$warn_exit" -ne 0 || "$sh_exit" -ne 0 ]]; then
        add_check_result "Fixture: $label" 0 "Compile failed (pandoc=$warn_exit, sh=$sh_exit): $warn_trimmed $sh_trimmed"
        continue
    fi
    if [[ -n "$warn_trimmed" || -n "$sh_trimmed" ]]; then
        add_check_result "Fixture: $label" 0 "Compiled with warnings/output: $warn_trimmed $sh_trimmed"
        continue
    fi

    geom="$(test_pdf_geometry "$pdf_file")"
    IFS='|' read -r g_status _ g_msg <<< "$geom"
    if [[ "$g_status" == "VALID" ]]; then
        add_check_result "Fixture: $label" 1 "$g_msg; 0 warnings"
    else
        add_check_result "Fixture: $label" 0 "$g_msg"
    fi
done

# 4b. LaTeX fixture conversion (tests/sample-paper.tex -> sample-paper-kobo.pdf in temp dir)
SAMPLE_TEX="$SCRIPT_DIR/tests/sample-paper.tex"
if [[ -f "$SAMPLE_TEX" ]]; then
    tex_out="$("$CONVERTER_PATH" --out-dir "$TEMP_DIR" "$SAMPLE_TEX" 2>&1)"
    tex_exit=$?
    tex_trimmed="$(printf '%s' "$tex_out" | sed -e 's/^[[:space:]]*//' -e 's/[[:space:]]*$//')"
    tex_pdf="$TEMP_DIR/sample-paper-kobo.pdf"
    if [[ "$tex_exit" -eq 0 && -z "$tex_trimmed" ]]; then
        geom="$(test_pdf_geometry "$tex_pdf")"
        IFS='|' read -r g_status _ g_msg <<< "$geom"
        if [[ "$g_status" == "VALID" ]]; then
            add_check_result "Fixture: sample-paper.tex" 1 "$g_msg; 0 warnings"
        else
            add_check_result "Fixture: sample-paper.tex" 0 "$g_msg"
        fi
    else
        add_check_result "Fixture: sample-paper.tex" 0 "Exit=$tex_exit; $tex_trimmed"
    fi
fi

# 5. Error-handling path verification (missing file should exit non-zero and print error banner)
missing_md="$TEMP_DIR/intentionally-missing.md"
err_out="$("$CONVERTER_PATH" "$missing_md" 2>&1)"
err_exit=$?
if [[ "$err_exit" -ne 0 && "$err_out" == *"Kobo PDF Conversion Failed"* && "$err_out" == *"File not found"* ]]; then
    add_check_result "Error-handling path (missing file)" 1 "Exit=$err_exit; reported missing file banner cleanly"
else
    add_check_result "Error-handling path (missing file)" 0 "Exit=$err_exit; unexpected output: $err_out"
fi

# 6. Built-in native vector PDF conversion check (reflow portrait + landscape)
vec_src="$TEMP_DIR/vec-input.pdf"
vec_out_dir="$TEMP_DIR/vec-out"
mkdir -p "$vec_out_dir"
cp "$SCRIPT_DIR/sample-test.pdf" "$vec_src"
vec_reflow_out="$vec_out_dir/vec-input-kobo.pdf"
if v_msg="$("$CONVERTER_PATH" --engine vector --preset reflow --out-dir "$vec_out_dir" "$vec_src" 2>&1)" && [[ -s "$vec_reflow_out" ]]; then
    geom="$(test_pdf_geometry "$vec_reflow_out" 107.0 142.2)"
    IFS='|' read -r g_status _ g_msg <<< "$geom"
    if [[ "$g_status" == "VALID" ]]; then
        add_check_result "Vector PDF engine (reflow)" 1 "$g_msg"
    else
        add_check_result "Vector PDF engine (reflow)" 0 "$g_msg"
    fi
else
    add_check_result "Vector PDF engine (reflow)" 0 "Failed: $v_msg"
fi

vec_land_dir="$TEMP_DIR/vec-land"
mkdir -p "$vec_land_dir"
vec_land_out="$vec_land_dir/vec-input-kobo.pdf"
if v_msg="$("$CONVERTER_PATH" --engine vector --preset landscape --out-dir "$vec_land_dir" "$vec_src" 2>&1)" && [[ -s "$vec_land_out" ]]; then
    geom="$(test_pdf_geometry "$vec_land_out" 142.2 107.0)"
    IFS='|' read -r g_status _ g_msg <<< "$geom"
    if [[ "$g_status" == "VALID" ]]; then
        add_check_result "Vector PDF engine (landscape)" 1 "$g_msg"
    else
        add_check_result "Vector PDF engine (landscape)" 0 "$g_msg"
    fi
else
    add_check_result "Vector PDF engine (landscape)" 0 "Failed: $v_msg"
fi

echo ""
if [[ "$FAIL_COUNT" -eq 0 ]]; then
    printf '%sALL %d DIAGNOSTIC CHECKS PASSED.%s\n' "$C_GREEN" "$PASS_COUNT" "$C_RESET"
    exit 0
else
    printf '%s%d PASSED, %d FAILED.%s\n' "$C_RED" "$PASS_COUNT" "$FAIL_COUNT" "$C_RESET"
    exit 1
fi
