"""Unit and integration tests for lib/paper_converter.py."""

from __future__ import annotations

import gzip
import io
import pathlib
import shutil
import sys
import tarfile
import tempfile
import unittest
import zipfile
from unittest import mock

REPO_ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO_ROOT / "lib"))

import paper_converter as pc  # noqa: E402
import pdf_cropper  # noqa: E402


class TestArxivParsing(unittest.TestCase):
    def test_modern_and_versioned_ids(self) -> None:
        self.assertEqual(pc.parse_arxiv_id("2301.12345"), ("2301.12345", "2301.12345"))
        self.assertEqual(pc.parse_arxiv_id("1706.03762v7"), ("1706.03762v7", "1706.03762v7"))
        self.assertEqual(pc.parse_arxiv_id("arxiv:2106.09685v2"), ("2106.09685v2", "2106.09685v2"))

    def test_legacy_ids(self) -> None:
        self.assertEqual(pc.parse_arxiv_id("hep-th/9901001"), ("hep-th/9901001", "hep-th-9901001"))
        self.assertEqual(pc.parse_arxiv_id("math.OC/0601234v1"), ("math.OC/0601234v1", "math.OC-0601234v1"))

    def test_urls(self) -> None:
        self.assertEqual(pc.parse_arxiv_id("https://arxiv.org/abs/2301.12345"), ("2301.12345", "2301.12345"))
        self.assertEqual(pc.parse_arxiv_id("https://www.arxiv.org/pdf/2301.12345v2.pdf"), ("2301.12345v2", "2301.12345v2"))
        self.assertEqual(pc.parse_arxiv_id("https://arxiv.org/e-print/hep-th/9901001"), ("hep-th/9901001", "hep-th-9901001"))

    def test_non_arxiv(self) -> None:
        self.assertIsNone(pc.parse_arxiv_id("notes.md"))
        self.assertIsNone(pc.parse_arxiv_id("https://example.com/paper.pdf"))
        self.assertIsNone(pc.parse_arxiv_id("12345"))


class TestOutputPaths(unittest.TestCase):
    def test_naming_conventions(self) -> None:
        self.assertEqual(
            pc.compute_output_pdf("markdown", pathlib.Path("/tmp/notes.md"), None, None),
            pathlib.Path("/tmp/notes.pdf"),
        )
        self.assertEqual(
            pc.compute_output_pdf("pdf", pathlib.Path("/tmp/journal.pdf"), None, None),
            pathlib.Path("/tmp/journal-kobo.pdf"),
        )
        self.assertEqual(
            pc.compute_output_pdf("tex", pathlib.Path("/tmp/paper.tex"), None, None),
            pathlib.Path("/tmp/paper-kobo.pdf"),
        )
        self.assertEqual(
            pc.compute_output_pdf("archive", pathlib.Path("/tmp/src.tar.gz"), None, None),
            pathlib.Path("/tmp/src-kobo.pdf"),
        )
        self.assertEqual(
            pc.compute_output_pdf("arxiv", None, ("hep-th/9901001", "hep-th-9901001"), pathlib.Path("/tmp/out")),
            pathlib.Path("/tmp/out").resolve() / "hep-th-9901001-kobo.pdf",
        )


class TestArchiveExtraction(unittest.TestCase):
    def test_extract_tar_gz_and_root_detection(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            base = pathlib.Path(td)
            archive = base / "paper.tar.gz"
            with tarfile.open(archive, "w:gz") as tf:
                for name, text in {
                    "appendix.tex": "\\documentclass{article}\\begin{document}Supp\\end{document}",
                    "main.tex": "\\documentclass{article}\\begin{document}\\section{Hi}\\bibliography{refs}\\end{document}",
                }.items():
                    data = text.encode("utf-8")
                    info = tarfile.TarInfo(name=name)
                    info.size = len(data)
                    tf.addfile(info, io.BytesIO(data))

            extract_dir = base / "out"
            kind, path = pc.extract_archive_or_eprint(archive, extract_dir)
            self.assertEqual(kind, "tex_dir")
            root = pc.find_root_tex(path)
            self.assertEqual(root.name, "main.tex")

    def test_extract_single_gzip_tex(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            base = pathlib.Path(td)
            gz = base / "single.gz"
            gz.write_bytes(gzip.compress(b"\\documentclass{article}\\begin{document}Hello\\end{document}"))
            kind, path = pc.extract_archive_or_eprint(gz, base / "out")
            self.assertEqual(kind, "tex_dir")
            self.assertTrue((path / "main.tex").is_file())

    def test_extract_pdf_only_detection(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            base = pathlib.Path(td)
            payload = base / "eprint"
            payload.write_bytes(b"%PDF-1.7\nfake pdf bytes")
            kind, path = pc.extract_archive_or_eprint(payload, base / "out")
            self.assertEqual(kind, "pdf")
            self.assertEqual(path, payload)

    def test_zip_path_traversal_rejected(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            base = pathlib.Path(td)
            zpath = base / "evil.zip"
            with zipfile.ZipFile(zpath, "w") as zf:
                zf.writestr("../escape.tex", "bad")
            with self.assertRaises(pc.ConversionError):
                pc.extract_archive_or_eprint(zpath, base / "out")


class TestTexPreprocessing(unittest.TestCase):
    def test_eps_conversion_width_clamp_and_bbl_inline(self) -> None:
        if not shutil.which("gs"):
            self.skipTest("Ghostscript not installed")
        with tempfile.TemporaryDirectory() as td:
            work = pathlib.Path(td)
            fig_dir = work / "figs"
            fig_dir.mkdir()
            eps_file = fig_dir / "box.eps"
            eps_file.write_text(
                "%!PS-Adobe-3.0 EPSF-3.0\n"
                "%%BoundingBox: 0 0 100 60\n"
                "newpath 10 10 moveto 90 10 lineto 90 50 lineto 10 50 lineto closepath stroke\n"
                "showpage\n",
                encoding="utf-8",
            )
            bbl_file = work / "paper.bbl"
            bbl_file.write_text(
                "\\begin{thebibliography}{1}\\bibitem{k1} Test Ref.\\end{thebibliography}\n",
                encoding="utf-8",
            )
            tex_file = work / "paper.tex"
            tex_file.write_text(
                "\\documentclass{article}\n"
                "\\graphicspath{{figs/}}\n"
                "\\begin{document}\n"
                "\\includegraphics[width=6in]{box}\n"
                "\\bibliography{missing}\n"
                "\\end{document}\n",
                encoding="utf-8",
            )

            prep, res_dirs, bibs = pc.prepare_tex_for_pandoc(tex_file, work)
            prep_text = prep.read_text(encoding="utf-8")
            self.assertEqual(bibs, [])
            self.assertIn("width=\\linewidth", prep_text)
            self.assertIn(".pdf}", prep_text)
            self.assertIn("\\section*{References}", prep_text)
            self.assertIn("\\textbf{[1]} Test Ref.", prep_text)
            self.assertTrue(any(d.name == "_kobo_eps_pdfs" for d in res_dirs))
            converted_pdfs = list((work / "_kobo_eps_pdfs").glob("*.pdf"))
            self.assertEqual(len(converted_pdfs), 1)
            self.assertGreater(converted_pdfs[0].stat().st_size, 100)

    def test_recursive_input_inlining_and_comment_skip(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            work = pathlib.Path(td)
            (work / "intro.tex").write_text(
                "\\section{Intro}\nSee \\cite{k1} for details.\n",
                encoding="utf-8",
            )
            (work / "ignored.tex").write_text(
                "SHOULD_NOT_APPEAR\n",
                encoding="utf-8",
            )
            root = work / "main.tex"
            root.write_text(
                "\\documentclass{article}\n"
                "\\begin{document}\n"
                "\\input{intro}\n"
                "%\\input{ignored}\n"
                "%\\bibliography{should_ignore}\n"
                "\\begin{thebibliography}{1}\n"
                "\\bibitem{k1} Ref One.\n"
                "\\end{thebibliography}\n"
                "\\end{document}\n",
                encoding="utf-8",
            )
            prep, _, bibs = pc.prepare_tex_for_pandoc(root, work)
            prep_text = prep.read_text(encoding="utf-8")
            self.assertEqual(bibs, [])
            self.assertIn("See [1] for details.", prep_text)
            self.assertNotIn("SHOULD_NOT_APPEAR", prep_text)
            self.assertIn("\\textbf{[1]} Ref One.", prep_text)

    def test_legacy_tex_math_and_typst_ref_postprocessing(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            work = pathlib.Path(td)
            root = work / "legacy.tex"
            root.write_text(
                "\\documentclass{article}\n"
                "\\begin{document}\n"
                "Vector ${\\bf x} \\in \\mathbb{R}^N$, $\\dot{\\bf x}$, $\\bar{\\bf A}$, $\\nabla_{\\bf M}$.\n"
                "\\begin{eqnarray}\n"
                "{\\bf M}({\\bf x}) \\dot{\\bf x} &=& \\nabla_{\\bf M} \\Phi {\\rm for } x \\label{eq:dyn}\n"
                "\\end{eqnarray}\n"
                "\\end{document}\n",
                encoding="utf-8",
            )
            prep, _, _ = pc.prepare_tex_for_pandoc(root, work)
            prep_text = prep.read_text(encoding="utf-8")
            self.assertIn("{\\mathbf{x}}", prep_text)
            self.assertIn("\\dot{\\mathbf{x}}", prep_text)
            self.assertIn("\\bar{\\mathbf{A}}", prep_text)
            self.assertIn("\\nabla_{\\mathbf{M}}", prep_text)
            self.assertIn("\\begin{align}", prep_text)
            self.assertIn("&=", prep_text)
            self.assertNotIn("&=&", prep_text)
            self.assertIn("{\\mathrm{for }}", prep_text)

            if shutil.which("pandoc"):
                import subprocess

                res = subprocess.run(
                    ["pandoc", str(prep), "-f", "latex", "-t", "typst"],
                    capture_output=True,
                    text=True,
                )
                self.assertEqual(res.returncode, 0)
                self.assertEqual(res.stderr.strip(), "")

        sample_typ = (
            "#show: doc => conf(\n  cols: 1,\n  doc,\n)\n\n"
            "#block[\n#strong[Theorem 1]. Body.\n] <th:main>\n"
            "#figure([img], kind: image) <fig:a>\n"
            "#figure([img2], kind: image) <fig:a>\n"
            "$ a = b $ <eq:dyn>\n"
            "See Theorem @th:main, @fig:a, (@eq:dyn), and (@eq:missing).\n"
        )
        cleaned = pc._postprocess_typst_refs(sample_typ)
        self.assertIn('#set math.equation(numbering: "(1)", supplement: none)', cleaned)
        self.assertEqual(cleaned.count("<fig:a>"), 1)
        self.assertIn("See Theorem 1, @fig:a, (@eq:dyn), and ([eq:missing]).", cleaned)


class TestK2pdfoptAndFallback(unittest.TestCase):
    def test_k2pdfopt_preset_commands(self) -> None:
        src = pathlib.Path("/tmp/in.pdf")
        dst = pathlib.Path("/tmp/in-kobo.pdf")
        reflow = pc.build_k2pdfopt_cmd(src, dst, "reflow")
        native = pc.build_k2pdfopt_cmd(src, dst, "native-2col")
        land = pc.build_k2pdfopt_cmd(src, dst, "landscape")
        self.assertIn("-wrap+", reflow)
        self.assertIn("-col", reflow)
        self.assertIn("-n", native)
        self.assertIn("-wrap-", native)
        self.assertIn("-ls", land)
        self.assertIn("-n", land)
        for cmd in (reflow, native, land):
            self.assertIn("-ui-", cmd)
            self.assertIn("-x", cmd)
            self.assertIn("1264", cmd)
            self.assertIn("1680", cmd)

    def test_arxiv_fallback_on_tex_failure(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            out_pdf = pathlib.Path(td) / "2301.12345-kobo.pdf"
            template = REPO_ROOT / "kobo-libra.typ"

            def fake_download(url: str, dest: pathlib.Path, timeout: int = 60) -> pathlib.Path:
                if "e-print" in url:
                    dest.write_bytes(b"\\documentclass{article}\\begin{document}bad\\end{document}")
                else:
                    dest.write_bytes(b"%PDF-1.7\nfallback pdf")
                return dest

            with mock.patch.object(pc, "download_url", side_effect=fake_download), \
                 mock.patch.object(pc, "convert_tex_directory", side_effect=pc.ConversionError("pandoc boom")), \
                 mock.patch.object(pc, "run_pdf_optimization") as mock_opt:
                pc.convert_arxiv("2301.12345", out_pdf, template, preset="reflow", save_md=False, no_fallback=False)
                mock_opt.assert_called_once()

            with mock.patch.object(pc, "download_url", side_effect=fake_download), \
                 mock.patch.object(pc, "convert_tex_directory", side_effect=pc.ConversionError("pandoc boom")), \
                 mock.patch.object(pc, "run_pdf_optimization") as mock_opt:
                with self.assertRaises(pc.ConversionError):
                    pc.convert_arxiv("2301.12345", out_pdf, template, preset="reflow", save_md=False, no_fallback=True)
                mock_opt.assert_not_called()


class TestVectorPdfCropper(unittest.TestCase):
    def test_two_column_segmentation_reading_order(self) -> None:
        from PIL import Image, ImageDraw

        img = Image.new("L", (1000, 1200), 255)
        draw = ImageDraw.Draw(img)
        # Full-width title band across top
        draw.rectangle([100, 60, 900, 160], fill=0)
        # Two-column body below with clear center gutter (460..540)
        for y in range(240, 1080, 24):
            draw.rectangle([100, y, 450, y + 10], fill=0)
            draw.rectangle([550, y, 900, y + 10], fill=0)

        bbox = pdf_cropper.analyze_ink(img)
        self.assertIsNotNone(bbox)
        assert bbox is not None
        regions = pdf_cropper.segment_page_regions(img, bbox, force_single_col=False)
        self.assertEqual(len(regions), 3)
        title, left, right = regions
        # Title spans across center; left strictly left of right
        self.assertLess(title[0], 200)
        self.assertGreater(title[2], 800)
        self.assertLess(left[2], right[0])
        self.assertGreater(left[1], title[1])
        self.assertGreater(right[1], title[1])

    def test_vertical_slicing_cuts_only_on_whitespace(self) -> None:
        from PIL import Image, ImageDraw

        img = Image.new("L", (400, 1200), 255)
        draw = ImageDraw.Draw(img)
        # Draw horizontal text lines (12px ink, 14px white gap)
        for y in range(20, 1180, 26):
            draw.rectangle([20, y, 380, y + 12], fill=0)

        bbox = pdf_cropper.analyze_ink(img)
        assert bbox is not None
        slices = pdf_cropper.slice_region_vertically(img, bbox, target_w_mm=99.0, max_h_mm=134.2)
        self.assertGreater(len(slices), 1)
        gray = img.convert("L")
        for x0, y0, x1, y1 in slices:
            # Slice top/bottom padding edges should be blank (white = 255)
            self.assertEqual(min(gray.crop((x0, y0, x1, y0 + 1)).getdata()), 255)
            self.assertEqual(min(gray.crop((x0, y1 - 1, x1, y1)).getdata()), 255)

    def test_end_to_end_vector_presets_on_sample_pdf(self) -> None:
        pc.ensure_local_bin_on_path()
        if not (shutil.which("pdftoppm") and shutil.which("typst")):
            self.skipTest("pdftoppm/typst not installed")
        src_pdf = REPO_ROOT / "sample-test.pdf"
        with tempfile.TemporaryDirectory() as td:
            for preset in ("reflow", "native-2col", "landscape"):
                out_pdf = pathlib.Path(td) / f"out-{preset}.pdf"
                pdf_cropper.convert_pdf_vector(src_pdf, out_pdf, preset=preset)
                self.assertTrue(out_pdf.is_file())
                self.assertGreater(out_pdf.stat().st_size, 5_000)


class TestRound3ConsistencyTransforms(unittest.TestCase):
    def test_hoist_section_labels(self) -> None:
        tex = (
            "\\section{\\label{col} Constrained Action}\n"
            "\\subsection[Short]{\\label{sub:a} Long Title \\label{sub:b}}\n"
            "%\\section{\\label{skip} Commented}\n"
        )
        out = pc._hoist_section_labels(tex)
        self.assertIn("\\section{Constrained Action}\\label{col}", out)
        self.assertIn("\\subsection[Short]{Long Title}\\label{sub:a}\\label{sub:b}", out)
        self.assertIn("%\\section{\\label{skip} Commented}", out)

    def test_preserve_inline_abstract_order(self) -> None:
        tex_center = (
            "\\documentclass{article}\n"
            "\\begin{document}\n"
            "\\begin{center}\n"
            "{\\Large \\bf My Great Paper}\n"
            "{\\large Alice Smith \\par}\n"
            "{\\sl MIT \\par}\n"
            "\\end{center}\n"
            "\\begin{abstract}Summary text.\\end{abstract}\n"
            "\\section{Intro}\n"
            "\\end{document}\n"
        )
        promoted = pc._preserve_inline_abstract_order(tex_center)
        self.assertIn("\\title{My Great Paper}", promoted)
        self.assertIn("\\author{Alice Smith", promoted)
        self.assertIn("\\maketitle", promoted)
        self.assertLess(promoted.find("\\maketitle"), promoted.find("\\begin{abstract}"))

        tex_fallback = (
            "\\documentclass{article}\n"
            "\\begin{document}\n"
            "\\noindent Custom Header Block\n"
            "\\begin{abstract}Inline summary.\\end{abstract}\n"
            "\\end{document}\n"
        )
        fallback = pc._preserve_inline_abstract_order(tex_fallback)
        self.assertNotIn("\\begin{abstract}", fallback)
        self.assertIn("\\textbf{Abstract}", fallback)
        self.assertLess(fallback.find("Custom Header Block"), fallback.find("Inline summary."))

    def test_split_multilabel_align_preserves_nested_envs(self) -> None:
        tex = (
            "\\begin{align}\n"
            "a &= \\begin{bmatrix} 1 & 2 \\\\ 3 & 4 \\end{bmatrix} \\label{eq:one} \\\\\n"
            "b &= c \\nonumber \\\\\n"
            "d &= e \\label{eq:two}\n"
            "\\end{align}\n"
        )
        out = pc._split_multilabel_align(tex)
        self.assertEqual(out.count("\\begin{equation}"), 2)
        self.assertEqual(out.count("\\begin{equation*}"), 1)
        self.assertIn("\\begin{bmatrix} 1 & 2 \\\\ 3 & 4 \\end{bmatrix}", out)
        self.assertNotIn("\\nonumber", out)

        unbalanced = (
            "\\begin{align}\n"
            "x &= \\left( a \\label{eq:u1} \\\\\n"
            "  &+ b \\right) \\label{eq:u2}\n"
            "\\end{align}\n"
        )
        self.assertEqual(pc._split_multilabel_align(unbalanced), unbalanced)

    def test_mark_unnumbered_equations_and_postprocess(self) -> None:
        tex = (
            "\\begin{equation*} x = 1 \\end{equation*}\n"
            "\\begin{equation} y = 2 \\label{eq:y} \\end{equation}\n"
            "\\begin{equation} z = 3 \\nonumber \\end{equation}\n"
        )
        marked = pc._mark_unnumbered_equations(tex)
        self.assertEqual(marked.count("KOBOUNNUMSTART"), 2)
        self.assertNotIn("\n\nKOBOUNNUMSTART", marked)
        self.assertNotIn("KOBOUNNUMSTART \\begin{equation} y", marked)

        typ = (
            "#show: doc => conf(\n  cols: 1,\n  doc,\n)\n\n"
            "KOBOUNNUMSTART $ x = 1 $ KOBOUNNUMEND\n"
            "$ y = 2 $ <eq:y>\n"
            "See (@eq:y) and (@eq:y, @eq:y).\n"
        )
        post = pc._postprocess_typst_refs(typ)
        self.assertNotIn("KOBOUNNUMSTART", post)
        self.assertNotIn("KOBOUNNUMEND", post)
        self.assertIn("#set math.equation(numbering: none)", post)
        self.assertIn("(@eq:y,~@eq:y)", post)

    def test_upgrade_acknowledgements_and_spacers(self) -> None:
        tex = (
            "\\documentclass{article}\\begin{document}\n"
            "$ \\ $\n"
            "\\noindent {\\bf Acknowledgements}\n"
            "Thanks to everyone.\n"
            "\\end{document}\n"
        )
        out = pc._upgrade_acknowledgements_and_spacers(tex)
        self.assertNotIn("$ \\ $", out)
        self.assertIn("\\section*{Acknowledgements}", out)

    def test_rewrite_nested_subfigures(self) -> None:
        typ = (
            "#figure(\n"
            "  [#figure(image(\"a.pdf\"), caption: [Sub A]) <fig:1a>\n"
            "   #figure(image(\"b.pdf\"), caption: [Sub B]) <fig:1b>],\n"
            "  caption: [Outer],\n"
            ") <fig:1>\n"
        )
        out = pc._rewrite_nested_subfigures(typ)
        self.assertIn('#counter(figure.where(kind: "kobo-subfig")).update(0)', out)
        self.assertIn("#block(breakable: true)[", out)
        self.assertIn("#show figure.where(kind: image): set block(breakable: true)", out)
        # 1 counter reset line + 2 inner subfigures
        self.assertEqual(out.count('kind: "kobo-subfig"'), 3)

    def test_rewrite_example_blocks_unwraps_all_paragraphs(self) -> None:
        typ = (
            "#block[#strong[Example 1]. #emph[#strong[: Oscillator.] First paragraph with $ x = 1 $.]\n\n"
            "#emph[Second paragraph that is also long enough to be unwrapped cleanly back to upright roman.]\n\n"
            "Short #emph[italic] word remains.]\n"
        )
        out = pc._rewrite_example_blocks(typ)
        self.assertIn("#strong[Example 1: Oscillator.] First paragraph", out)
        self.assertNotIn("#emph[Second paragraph", out)
        self.assertIn("Second paragraph that is also long enough", out)
        self.assertIn("Short #emph[italic] word remains.", out)

    def test_postprocess_header_metadata_balanced_brackets(self) -> None:
        header = (
            "#show: doc => conf(\n"
            "  authors: (\n"
            '    ( name: [Alice Smith \\ MIT \\ #emph[alice\\@mit.edu]], affiliation: "", email: "" )\n'
            "  ),\n"
            "  abstract: [Summary text. \\],\n"
            "  doc,\n"
            ")\n"
        )
        out = pc._postprocess_header_metadata(header)
        self.assertIn("name: [Alice Smith]", out)
        self.assertIn("affiliation: [MIT]", out)
        self.assertIn("email: [#emph[alice\\@mit.edu]]", out)
        self.assertIn("abstract: [Summary text. ],", out)

    def test_bbl_preferred_over_bib_and_cite_opt_args(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            work = pathlib.Path(td)
            (work / "refs.bib").write_text(
                "@article{KLein, title={Old}}\n",
                encoding="utf-8",
            )
            (work / "paper.bbl").write_text(
                "\\begin{thebibliography}{1}\n"
                "\\bibitem{Klein} F. Klein. \\newblock On action.\n"
                "\\end{thebibliography}\n",
                encoding="utf-8",
            )
            tex = work / "paper.tex"
            tex.write_text(
                "\\documentclass{article}\\begin{document}\n"
                "See \\cite[page 35]{Klein} and \\cite{klein}.\n"
                "\\bibliography{refs}{}\n"
                "\\end{document}\n",
                encoding="utf-8",
            )
            prep, _, bibs = pc.prepare_tex_for_pandoc(tex, work)
            prep_text = prep.read_text(encoding="utf-8")
            self.assertEqual(bibs, [])
            self.assertIn("[1, page 35]", prep_text)
            self.assertIn("[1]", prep_text)
            self.assertNotIn("\\newblock", prep_text)
            self.assertIn("\\textbf{[1]} F. Klein. On action.", prep_text)

    def test_bib_case_insensitive_key_normalization_without_bbl(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            work = pathlib.Path(td)
            (work / "refs.bib").write_text(
                "@article{KLein, title={Test}, author={Klein, F.}, year={1900}}\n",
                encoding="utf-8",
            )
            tex = work / "paper.tex"
            tex.write_text(
                "\\documentclass{article}\\begin{document}\n"
                "See \\cite[p. 4]{klein}.\n"
                "\\bibliography{refs}\n"
                "\\end{document}\n",
                encoding="utf-8",
            )
            prep, _, bibs = pc.prepare_tex_for_pandoc(tex, work)
            prep_text = prep.read_text(encoding="utf-8")
            self.assertEqual(len(bibs), 1)
            self.assertIn("\\cite[p. 4]{KLein}", prep_text)


class TestMultiDomainHardening(unittest.TestCase):
    def test_normalize_latex_crossrefs(self) -> None:
        tex = (
            "See \\eqref{eq:a}, \\cref{eq:b}, \\Cref{sec:intro}, "
            "\\cref{fig:one,tab:two}, and \\autoref{eq:c} / \\autoref{fig:three}."
        )
        out = pc._normalize_latex_crossrefs(tex)
        self.assertIn("(\\ref{eq:a})", out)
        self.assertIn("Eq. (\\ref{eq:b})", out)
        self.assertIn("Section \\ref{sec:intro}", out)
        self.assertIn("Figure \\ref{fig:one} and Table \\ref{tab:two}", out)
        self.assertIn("(\\ref{eq:c})", out)
        self.assertIn("\\ref{fig:three}", out)

    def test_normalize_texmath_packages_and_table_star(self) -> None:
        tex = (
            "\\usepackage{physics}\n"
            "\\newcommand{\\lowtilde}[1]{\\accentset{\\sim}{#1}}\n"
            "\\renewcommand\\Authands{ and }\n"
            "\\begin{document}\n"
            "$\\lowtilde{x} \\coloneqq \\mathbbm{1} + \\bm{v} + \\bra{\\psi}\\ket{\\phi} + "
            "\\ketbra{a}{b} + \\braket{u}{v} + \\nicefrac{1}{2} + \\cancel{z} + \\SI{5}{ms} + "
            "\\underaccent{\\bar}{w} + \\vphantom{X}$\n"
            "\\begin{aligned}[t] a &= b \\end{aligned}\n"
            "\\begin{subequations}\\label{eq:sub}\\begin{equation} x=1 \\end{equation}\\end{subequations}\n"
            "\\begin{widetext}\\begin{ruledtabular}\\begin{table*}"
            "\\resizebox{\\linewidth}{!}{\\begin{tabular}{c}a\\\\\\thickhline b\\end{tabular}}"
            "\\end{table*}\\end{ruledtabular}\\end{widetext}\n"
            "\\begin{figure*}\\mbox{\\includegraphics{fig1.png}}\\end{figure*}\n"
            "\\begin{wrapfigure}{r}{0.3\\textwidth}\\includegraphics{fig2.png}\\end{wrapfigure}\n"
            "\\end{document}\n"
        )
        out = pc._normalize_texmath_packages(tex)
        self.assertIn("\\tilde{#1}", out)
        self.assertIn(":=", out)
        self.assertIn("\\mathbf{1}", out)
        self.assertIn("\\boldsymbol{v}", out)
        self.assertIn("\\langle \\psi |", out)
        self.assertIn("| \\phi \\rangle", out)
        self.assertIn("| a \\rangle\\langle b |", out)
        self.assertIn("\\langle u | v \\rangle", out)
        self.assertIn("{1}/{2}", out)
        self.assertIn("5\\,\\mathrm{ms}", out)
        self.assertIn("\\underset{\\bar}{w}", out)
        self.assertNotIn("\\vphantom", out)
        self.assertNotIn("\\Authands", out)
        self.assertNotIn("\\begin{aligned}[t]", out)
        self.assertIn("\\begin{aligned}", out)
        self.assertNotIn("\\begin{subequations}", out)
        self.assertIn("\\label{eq:sub}", out)
        self.assertNotIn("\\begin{widetext}", out)
        self.assertNotIn("\\begin{ruledtabular}", out)
        self.assertNotIn("\\begin{table*}", out)
        self.assertIn("\\begin{table}", out)
        self.assertNotIn("\\begin{figure*}", out)
        self.assertIn("\\begin{figure}", out)
        self.assertNotIn("\\begin{wrapfigure}", out)
        self.assertNotIn("\\resizebox", out)
        self.assertNotIn("\\thickhline", out)
        self.assertIn("\\hline", out)
        self.assertNotIn("\\mbox{", out)

    def test_hoist_caption_labels(self) -> None:
        tex = "\\caption{My figure with $x^2$.\\label{fig:cap}} \\end{figure}\n"
        out = pc._hoist_caption_labels(tex)
        self.assertEqual(out, "\\caption{My figure with $x^2$.}\\label{fig:cap} \\end{figure}\n")

    def test_algorithms_keywords_and_rewrite(self) -> None:
        tex = (
            "\\begin{IEEEkeywords}control; koopman\\end{IEEEkeywords}\n"
            "\\begin{algorithm}[t]\n"
            "\\caption{Fit model}\\label{alg:fit}\n"
            "\\begin{algorithmic}[1]\n"
            "\\Statex \\textbf{Require:} data\n"
            "\\State Compute $A$\n"
            "\\State Return $A$\n"
            "\\end{algorithmic}\n"
            "\\end{algorithm}\n"
        )
        norm = pc._normalize_algorithms_and_keywords(tex)
        self.assertIn("\\textbf{Keywords:} control; koopman", norm)
        self.assertIn("KOBOALGSTART", norm)
        self.assertIn("KOBOALGLABEL alg:fit", norm)
        self.assertIn("KOBOALGCAPTION Fit model", norm)
        self.assertIn("\\textbf{1:}~Compute", norm)
        self.assertIn("\\textbf{2:}~Return", norm)

        typ = (
            "KOBOALGSTART\nKOBOALGLABEL alg:fit\n\nKOBOALGCAPTION Fit model\n\n"
            "Require: data\n\n1: Compute $A$\nKOBOALGEND\n"
        )
        rewritten = pc._rewrite_algorithm_blocks(typ)
        self.assertIn('kind: "kobo-alg"', rewritten)
        self.assertIn("supplement: [Algorithm]", rewritten)
        self.assertIn("caption: [Fit model]", rewritten)
        self.assertIn("<alg:fit>", rewritten)

    def test_clean_natbib_label(self) -> None:
        self.assertEqual(
            pc._clean_natbib_label("Allen-Zhu \\& Li(2020{\\natexlab{a}})Allen-Zhu and Li"),
            "Allen-Zhu & Li, 2020a",
        )
        self.assertEqual(
            pc._clean_natbib_label("Radford et~al.({\\natexlab{b}})Radford, Wu, and Sutskever"),
            "Radford et al., n.d. b",
        )
        self.assertEqual(
            pc._clean_natbib_label("Brown et~al.(2020)Brown, Mann, and Amodei"),
            "Brown et al., 2020",
        )

    def test_negative_math_kern_collapse(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            work = pathlib.Path(td)
            tex = work / "kern.tex"
            tex.write_text(
                "\\documentclass{article}\\begin{document}\n"
                "$\\delta_{1,k\\!\\!\\!\\!\\!\\mod\\!2}$\n"
                "\\end{document}\n",
                encoding="utf-8",
            )
            prep, _, _ = pc.prepare_tex_for_pandoc(tex, work)
            prep_text = prep.read_text(encoding="utf-8")
            self.assertNotIn("\\!\\!", prep_text)
            self.assertIn("\\mod", prep_text)

    def test_syntax_aware_dedup_typst_labels(self) -> None:
        body = (
            "Open interval [0, 1) with prose.\n"
            "#link(<eq:foo>)[\\[eq:foo\\]]\n"
            "$ x = 1 $ <eq:foo>\n"
            "#figure([a], kind: image) <fig:a>\n"
            "#figure([b], kind: image) <fig:a>\n"
        )
        deduped, seen = pc._dedup_typst_labels(body)
        self.assertIn("eq:foo", seen)
        self.assertIn("fig:a", seen)
        self.assertIn("#link(<eq:foo>)", deduped)
        self.assertEqual(deduped.count("<eq:foo>"), 2)  # 1 arg + 1 def
        self.assertEqual(deduped.count("<fig:a>"), 1)

    def test_postprocess_header_metadata_ieee_and_multiline_emails(self) -> None:
        ieee_hdr = (
            "#show: doc => conf(\n"
            '  authors: (\n    ( name: [Alex Erdin \\ Timm Faulwasser #footnote[e-mail: a\\@tuhh.de]], affiliation: "", email: "" )\n  ),\n'
            "  doc,\n)\n"
        )
        out_ieee = pc._postprocess_header_metadata(ieee_hdr)
        self.assertIn("Alex Erdin", out_ieee)
        self.assertIn('affiliation: ""', out_ieee)

        lora_hdr = (
            "#show: doc => conf(\n"
            "  authors: (\n"
            '    ( name: [Edward Hu , Yelong Shen \\ Microsoft \\ `{a, b,` \\ `c, d}@microsoft.com` \\ (Version 2)], affiliation: "", email: "" )\n'
            "  ),\n"
            "  doc,\n)\n"
        )
        out_lora = pc._postprocess_header_metadata(lora_hdr)
        self.assertIn("name: [Edward Hu, Yelong Shen]", out_lora)
        self.assertIn("affiliation: [Microsoft \\ (Version 2)]", out_lora)
        self.assertIn("email: [`{a, b,` \\ `c, d}@microsoft.com`]", out_lora)

    def test_lua_filter_no_double_parens(self) -> None:
        if not shutil.which("pandoc"):
            self.skipTest("pandoc not installed")
        import subprocess

        tex = "\\documentclass{article}\\usepackage{hyperref}\\begin{document}See (\\ref{eq:x}).\\begin{equation}x=1\\label{eq:x}\\end{equation}\\end{document}\n"
        res = subprocess.run(
            ["pandoc", "-f", "latex", "-t", "typst", f"--lua-filter={pc.LUA_FILTER_PATH}"],
            input=tex,
            capture_output=True,
            text=True,
        )
        self.assertEqual(res.returncode, 0)
        self.assertIn("(@eq:x)", res.stdout)
        self.assertNotIn("((@eq:x))", res.stdout)

    def test_quality_report_and_option_c_fallback(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            out_pdf = pathlib.Path(td) / "2006.11239-kobo.pdf"
            template = REPO_ROOT / "kobo-libra.typ"

            qr = pc.evaluate_latex_conversion_quality(
                dropped_tikz=2,
                final_typ="Abstract\n1 Intro\n$$\\begin{equation}x\\end{equation}$$ [eq:missing]",
                pandoc_stderr="[WARNING] Could not convert TeX math foo\n",
                output_pdf=out_pdf,
            )
            self.assertTrue(qr.needs_fallback(8.0))
            self.assertFalse(qr.needs_fallback(0.0))
            self.assertEqual(qr.dropped_tikz, 2)
            self.assertEqual(qr.math_warnings, 1)

            def fake_download(url: str, dest: pathlib.Path, timeout: int = 60) -> pathlib.Path:
                if "e-print" in url:
                    dest.write_bytes(b"\\documentclass{article}\\begin{document}ok\\end{document}")
                else:
                    dest.write_bytes(b"%PDF-1.7\nfallback pdf")
                return dest

            def fake_convert_tex(extract_dir, out_p, tpl, save_md, root_tex_override=None, quality_out=None):
                if quality_out is not None:
                    quality_out.append(pc.ConversionQualityReport(score=5.0, dropped_tikz=2))

            with mock.patch.object(pc, "download_url", side_effect=fake_download), \
                 mock.patch.object(pc, "convert_tex_directory", side_effect=fake_convert_tex), \
                 mock.patch.object(pc, "run_pdf_optimization") as mock_opt:
                pc.convert_arxiv("2006.11239", out_pdf, template, preset="reflow", save_md=False, no_fallback=False, min_quality=8.0)
                mock_opt.assert_called_once()

            with mock.patch.object(pc, "download_url", side_effect=fake_download), \
                 mock.patch.object(pc, "convert_tex_directory", side_effect=fake_convert_tex), \
                 mock.patch.object(pc, "run_pdf_optimization") as mock_opt:
                pc.convert_arxiv("2006.11239", out_pdf, template, preset="reflow", save_md=False, no_fallback=False, min_quality=0.0)
                mock_opt.assert_not_called()

            with mock.patch.object(pc, "download_url", side_effect=fake_download), \
                 mock.patch.object(pc, "convert_tex_directory", side_effect=fake_convert_tex), \
                 mock.patch.object(pc, "run_pdf_optimization") as mock_opt:
                pc.convert_arxiv("2006.11239", out_pdf, template, preset="reflow", save_md=False, no_fallback=True, min_quality=8.0)
                mock_opt.assert_not_called()


class TestSamplePaperIntegration(unittest.TestCase):
    def test_sample_paper_tex_with_save_md(self) -> None:
        pc.ensure_local_bin_on_path()
        if not (shutil.which("pandoc") and shutil.which("typst")):
            self.skipTest("pandoc/typst not installed")
        sample_tex = REPO_ROOT / "tests" / "sample-paper.tex"
        with tempfile.TemporaryDirectory() as td:
            out_dir = pathlib.Path(td)
            out_pdf = pc.convert_one(
                str(sample_tex),
                template_path=REPO_ROOT / "kobo-libra.typ",
                preset="reflow",
                out_dir=out_dir,
                save_md=True,
                no_fallback=True,
            )
            out_md = out_pdf.with_suffix(".md")
            self.assertTrue(out_pdf.is_file())
            self.assertTrue(out_md.is_file())
            self.assertEqual(out_pdf.name, "sample-paper-kobo.pdf")
            self.assertGreater(out_pdf.stat().st_size, 10_000)
            self.assertIn("Hankel", out_md.read_text(encoding="utf-8"))


if __name__ == "__main__":
    unittest.main()
