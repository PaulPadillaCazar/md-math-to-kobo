#!/usr/bin/env bash
# Installer/uninstaller for Linux (user-local Pandoc 3.14+ & Typst 0.15.1, CLI symlink, and KDE Dolphin Service Menu).
set -euo pipefail

SCRIPT_DIR="$(dirname "$(readlink -f "${BASH_SOURCE[0]}")")"

PANDOC_VERSION="3.14"
PANDOC_MIN_VERSION="3.14"
TYPST_VERSION="0.15.1"
TYPST_MIN_VERSION="0.15"

BIN_DIR="${XDG_BIN_HOME:-$HOME/.local/bin}"
SERVICEMENU_DIR="${XDG_DATA_HOME:-$HOME/.local/share}/kio/servicemenus"
MENU_FILE="$SERVICEMENU_DIR/convert-to-kobo.desktop"
PDF_MENU_FILE="$SERVICEMENU_DIR/convert-to-kobo-pdf.desktop"
CLI_LINK="$BIN_DIR/convert-to-kobo"

MENU_NAME="Convert to Kobo PDF"
SKIP_DEPS=0
FORCE_DEPS=0
UNINSTALL=0
REMOVE_DEPS=0

usage() {
    cat <<'EOF'
Usage: ./install-linux.sh [OPTIONS]

Installs user-local Pandoc (3.14+) and Typst (0.15+) into ~/.local/bin,
symlinks 'convert-to-kobo' onto PATH, and installs a KDE Plasma 6 Dolphin
right-click Service Menu entry.

Options:
  --menu-name <name>  Custom Dolphin context menu label (default: "Convert to Kobo PDF")
  --skip-deps         Skip installing/upgrading Pandoc and Typst
  --force-deps        Force re-download of Pandoc and Typst into ~/.local/bin
  --uninstall         Remove the Dolphin Service Menu and ~/.local/bin/convert-to-kobo
  --remove-deps       When used with --uninstall, also remove ~/.local/bin/pandoc and ~/.local/bin/typst
  -h, --help          Show this help message and exit
EOF
}

while [[ $# -gt 0 ]]; do
    case "$1" in
        --menu-name)
            if [[ $# -lt 2 || -z "${2:-}" ]]; then
                echo "Error: --menu-name requires a non-empty value." >&2
                exit 1
            fi
            MENU_NAME="$2"
            shift 2
            ;;
        --skip-deps)
            SKIP_DEPS=1
            shift
            ;;
        --force-deps)
            FORCE_DEPS=1
            shift
            ;;
        --uninstall)
            UNINSTALL=1
            shift
            ;;
        --remove-deps)
            REMOVE_DEPS=1
            shift
            ;;
        -h|--help)
            usage
            exit 0
            ;;
        *)
            echo "Error: Unknown option '$1'." >&2
            usage >&2
            exit 1
            ;;
    esac
done

if [[ "$UNINSTALL" -eq 1 ]]; then
    for mfile in "$MENU_FILE" "$PDF_MENU_FILE"; do
        if [[ -e "$mfile" || -L "$mfile" ]]; then
            rm -f -- "$mfile"
            echo "Removed Dolphin Service Menu: $mfile"
        else
            echo "Dolphin Service Menu not found (nothing to remove): $mfile"
        fi
    done

    if [[ -L "$CLI_LINK" || -e "$CLI_LINK" ]]; then
        rm -f -- "$CLI_LINK"
        echo "Removed CLI link: $CLI_LINK"
    else
        echo "CLI link not found (nothing to remove): $CLI_LINK"
    fi

    if [[ "$REMOVE_DEPS" -eq 1 ]]; then
        for dep in pandoc typst; do
            dep_path="$BIN_DIR/$dep"
            if [[ -e "$dep_path" || -L "$dep_path" ]]; then
                rm -f -- "$dep_path"
                echo "Removed binary: $dep_path"
            else
                echo "Binary not found (nothing to remove): $dep_path"
            fi
        done
    fi
    exit 0
fi

# Ensure ~/.local/bin is searched first when checking existing binaries
case ":$PATH:" in
    *":$BIN_DIR:"*) ;;
    *) export PATH="$BIN_DIR:$PATH" ;;
esac

# Returns 0 if version $1 >= version $2
version_ge() {
    local v1="$1"
    local v2="$2"
    [[ "$(printf '%s\n%s\n' "$v2" "$v1" | sort -V | head -n1)" == "$v2" ]]
}

download_file() {
    local url="$1"
    local dest="$2"
    if command -v curl >/dev/null 2>&1; then
        curl -fsSL "$url" -o "$dest"
    elif command -v wget >/dev/null 2>&1; then
        wget -qO "$dest" "$url"
    else
        echo "Error: Neither curl nor wget is available to download dependencies." >&2
        exit 1
    fi
}

ARCH="$(uname -m)"
case "$ARCH" in
    x86_64|amd64)
        PANDOC_ARCH="amd64"
        TYPST_ARCH="x86_64-unknown-linux-musl"
        ;;
    aarch64|arm64)
        PANDOC_ARCH="arm64"
        TYPST_ARCH="aarch64-unknown-linux-musl"
        ;;
    *)
        echo "Error: Unsupported CPU architecture '$ARCH'. Supported: x86_64/amd64, aarch64/arm64." >&2
        exit 1
        ;;
esac

mkdir -p "$BIN_DIR" "$SERVICEMENU_DIR"

TMP_DIR=""
cleanup() {
    if [[ -n "$TMP_DIR" && -d "$TMP_DIR" ]]; then
        rm -rf -- "$TMP_DIR"
    fi
}
trap cleanup EXIT

if [[ "$SKIP_DEPS" -eq 0 ]]; then
    need_pandoc=0
    if [[ "$FORCE_DEPS" -eq 1 ]]; then
        need_pandoc=1
    elif ! command -v pandoc >/dev/null 2>&1; then
        need_pandoc=1
    else
        current_pandoc="$(pandoc --version | head -n1 | awk '{print $2}')"
        if ! version_ge "$current_pandoc" "$PANDOC_MIN_VERSION"; then
            echo "Found Pandoc $current_pandoc (< $PANDOC_MIN_VERSION); upgrading to $PANDOC_VERSION..."
            need_pandoc=1
        else
            echo "Pandoc $current_pandoc already satisfies >= $PANDOC_MIN_VERSION ($(command -v pandoc))"
        fi
    fi

    need_typst=0
    if [[ "$FORCE_DEPS" -eq 1 ]]; then
        need_typst=1
    elif ! command -v typst >/dev/null 2>&1; then
        need_typst=1
    else
        current_typst="$(typst --version | head -n1 | awk '{print $2}')"
        if ! version_ge "$current_typst" "$TYPST_MIN_VERSION"; then
            echo "Found Typst $current_typst (< $TYPST_MIN_VERSION); upgrading to $TYPST_VERSION..."
            need_typst=1
        else
            echo "Typst $current_typst already satisfies >= $TYPST_MIN_VERSION ($(command -v typst))"
        fi
    fi

    if [[ "$need_pandoc" -eq 1 || "$need_typst" -eq 1 ]]; then
        TMP_DIR="$(mktemp -d)"
    fi

    if [[ "$need_pandoc" -eq 1 ]]; then
        pandoc_url="https://github.com/jgm/pandoc/releases/download/${PANDOC_VERSION}/pandoc-${PANDOC_VERSION}-linux-${PANDOC_ARCH}.tar.gz"
        pandoc_tar="$TMP_DIR/pandoc.tar.gz"
        echo "Downloading Pandoc ${PANDOC_VERSION} (${PANDOC_ARCH})..."
        download_file "$pandoc_url" "$pandoc_tar"
        tar -xzf "$pandoc_tar" -C "$TMP_DIR"
        install -m 755 "$TMP_DIR/pandoc-${PANDOC_VERSION}/bin/pandoc" "$BIN_DIR/pandoc"
        echo "Installed Pandoc to $BIN_DIR/pandoc"
    fi

    if [[ "$need_typst" -eq 1 ]]; then
        typst_url="https://github.com/typst/typst/releases/download/v${TYPST_VERSION}/typst-${TYPST_ARCH}.tar.xz"
        typst_tar="$TMP_DIR/typst.tar.xz"
        echo "Downloading Typst ${TYPST_VERSION} (${TYPST_ARCH})..."
        download_file "$typst_url" "$typst_tar"
        tar -xJf "$typst_tar" -C "$TMP_DIR"
        install -m 755 "$TMP_DIR/typst-${TYPST_ARCH}/typst" "$BIN_DIR/typst"
        echo "Installed Typst to $BIN_DIR/typst"
    fi
fi

# Ensure repository scripts are executable
for script_name in convert-to-kobo.sh install-linux.sh run-diagnostics.sh lib/paper_converter.py lib/pdf_cropper.py; do
    if [[ -f "$SCRIPT_DIR/$script_name" ]]; then
        chmod +x "$SCRIPT_DIR/$script_name"
    fi
done

if [[ ! -f "$SCRIPT_DIR/convert-to-kobo.sh" ]]; then
    echo "Warning: $SCRIPT_DIR/convert-to-kobo.sh does not exist yet; creating symlink anyway." >&2
fi

ln -sfn "$SCRIPT_DIR/convert-to-kobo.sh" "$CLI_LINK"
echo "Installed CLI symlink: $CLI_LINK -> $SCRIPT_DIR/convert-to-kobo.sh"

cat > "$MENU_FILE" <<EOF
[Desktop Entry]
Type=Service
MimeType=text/markdown;text/x-markdown;text/x-tex;application/x-tex;application/x-compressed-tar;application/gzip;application/zip;
Actions=convertToKoboPdf;
Icon=application-pdf

[Desktop Action convertToKoboPdf]
Name=${MENU_NAME}
Icon=application-pdf
Exec="${SCRIPT_DIR}/convert-to-kobo.sh" --gui %F
EOF
chmod 755 "$MENU_FILE"
echo "Installed Dolphin Service Menu: $MENU_FILE"

cat > "$PDF_MENU_FILE" <<EOF
[Desktop Entry]
Type=Service
MimeType=application/pdf;
X-KDE-Submenu=${MENU_NAME}
Actions=koboReflow;koboNative2Col;koboLandscape;
Icon=application-pdf

[Desktop Action koboReflow]
Name=Portrait Reflow (Default)
Icon=application-pdf
Exec="${SCRIPT_DIR}/convert-to-kobo.sh" --gui --preset reflow %F

[Desktop Action koboNative2Col]
Name=2-Column Native Vector
Icon=application-pdf
Exec="${SCRIPT_DIR}/convert-to-kobo.sh" --gui --preset native-2col %F

[Desktop Action koboLandscape]
Name=Landscape Fit-Width (Vector)
Icon=application-pdf
Exec="${SCRIPT_DIR}/convert-to-kobo.sh" --gui --preset landscape %F
EOF
chmod 755 "$PDF_MENU_FILE"
echo "Installed Dolphin PDF Submenu: $PDF_MENU_FILE"

# Check built-in native vector PDF dependencies and optional k2pdfopt
if command -v pdftoppm >/dev/null 2>&1; then
    echo "pdftoppm found (built-in vector PDF engine): $(command -v pdftoppm)"
else
    echo ""
    echo "Note: pdftoppm (poppler-utils) not found. Install it for built-in PDF column cropping/slicing."
fi

if python3 -c "from PIL import Image" >/dev/null 2>&1; then
    echo "Python Pillow (PIL) found (built-in vector PDF engine)."
else
    echo ""
    echo "Note: Python Pillow (python3-pillow) not found. Install it for built-in PDF column cropping/slicing."
fi

if command -v gs >/dev/null 2>&1; then
    echo "Ghostscript found (for .eps -> .pdf figures & PDF normalization): $(command -v gs)"
else
    echo ""
    echo "Note: Ghostscript ('gs') not found. Install it if you convert .tex papers with .eps figures."
fi

if command -v k2pdfopt >/dev/null 2>&1; then
    echo "k2pdfopt found (optional bitmap reflow engine): $(command -v k2pdfopt)"
else
    echo "Offline PDF conversion works out of the box via the built-in native vector engine (k2pdfopt is optional)."
fi

if [[ ":${PATH}:" != *":${BIN_DIR}:"* ]]; then
    echo ""
    echo "Note: $BIN_DIR is not currently in your PATH. Add it in your shell profile:"
    echo "  export PATH=\"$BIN_DIR:\$PATH\""
fi
