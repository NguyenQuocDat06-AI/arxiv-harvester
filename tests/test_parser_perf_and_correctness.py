"""Regression and performance tests for the M2 LaTeX/BibTeX parser."""
from __future__ import annotations

from pathlib import Path
import time

from src.parser.bibliography import parse_bibtex, unify_entries
from src.parser.deduplicate import deduplicate
from src.parser.hierarchy import parse_hierarchy
from src.parser.latex import (
    commands,
    environment_end,
    literal_end,
    math_at,
    sentences,
    simple_math_aliases,
    strip_comments,
)
from src.parser.main import process_publication
from src.parser.normalize import normalize
from src.parser.storage import validate_rows


def test_latex_helpers_exact_positions_and_literals():
    tex = (
        "Hello % comment with \\cmd\n"
        "Escaped \\% keep and \\verb|a%b| and "
        "\\begin{verbatim}raw%kept\\end{verbatim} end.\n"
        "\\begin{equation}x + y = 1\\end{equation}"
    )
    stripped = strip_comments(tex)
    assert "comment with" not in stripped
    assert "Escaped \\% keep" in stripped
    assert "\\verb|a%b|" in stripped
    assert "raw%kept" in stripped

    verb_pos = tex.index("\\verb|")
    assert tex[verb_pos:literal_end(tex, verb_pos)] == "\\verb|a%b|"

    eq_pos = tex.index("\\begin{equation}")
    cmd = next(c for c in commands(tex) if c.name == "begin" and c.args == ["equation"])
    assert cmd.start == eq_pos
    body_end, full_end = environment_end(tex, cmd.end, "equation")
    assert tex[cmd.end:body_end] == "x + y = 1"
    assert tex[cmd.start:full_end] == "\\begin{equation}x + y = 1\\end{equation}"


def test_math_aliases_sentences_and_normalization():
    preamble = (
        "\\documentclass{article}\n"
        "\\newcommand{\\beq}{\\begin{equation}}\n"
        "\\newcommand{\\eeq}{\\end{equation}}\n"
        "\\begin{document}\n"
        "\\section{Intro}\n"
        "See Fig. 1 and Smith et al. at https://example.org/a.b. Value is 3.14 and $x + y = 2$.\n\n"
        "\\beq a = b + \\cite{k1} \\eeq\n"
        "\\end{document}\n"
    )
    aliases = simple_math_aliases(preamble)
    assert aliases == {"beq": ["eeq"]}
    beq_idx = preamble.index("\\beq a")
    end, body, is_block = math_at(preamble, beq_idx, aliases)
    assert is_block is True
    assert body.strip() == "a = b + \\cite{k1}"
    assert preamble[beq_idx:end] == "\\beq a = b + \\cite{k1} \\eeq"

    tree = parse_hierarchy(preamble)
    sent_nodes = [n for n in tree.nodes if n.kind == "sentence"]
    assert len(sent_nodes) == 2
    assert "Fig. 1" in sent_nodes[0].content
    assert "https://example.org/a.b" in sent_nodes[0].content
    block_nodes = [n for n in tree.nodes if n.kind == "block_formula"]
    assert len(block_nodes) == 1
    assert normalize(block_nodes[0].content, {"k1": "k_canon"}, kind="block_formula") == r"\begin{equation}a=b+\cite{k_canon}\end{equation}"


def test_bibtex_comments_macros_paren_entries_and_crossref():
    bib = """
    @string{acl = "Assoc. for Computational Linguistics"}
    % comment outside
    @inproceedings(smith2024,
        author = "Alice Smith and Bob Jones",
        title = {A %25 encoded test},
        booktitle = acl # " 2024",
        url = "https://example.org/a%20b",
        crossref = "proc2024"
    )
    @proceedings{proc2024,
        title = {Proceedings of ACL},
        year = {2024}
    }
    @article{uncited_bad,
        broken syntax without equals
    }
    @article{uncited_ok,
        author = {Nobody},
        title = {Ignored},
        year = {2020}
    }
    """
    # Full parse on valid subset (without malformed uncited entry)
    clean_bib = bib.replace("@article{uncited_bad,\n        broken syntax without equals\n    }\n", "")
    all_entries = parse_bibtex(clean_bib, 1)
    assert {e.key for e in all_entries} == {"smith2024", "proc2024", "uncited_ok"}
    smith_full = next(e for e in all_entries if e.key == "smith2024")
    assert smith_full.fields["url"] == "https://example.org/a%20b"
    assert smith_full.fields["booktitle"] == "Assoc. for Computational Linguistics 2024"

    # Filtered parse keeps cited entry + transitive crossref even when uncited entries are huge or quirky
    filtered = parse_bibtex(bib, 1, wanted_keys={"smith2024"})
    assert {e.key for e in filtered} == {"smith2024", "proc2024"}

    rows, mappings, conflicts = unify_entries("2412.99999", filtered)
    assert mappings[1]["smith2024"] == "smith2024"
    assert len(rows) == 2
    assert conflicts == []


def test_dedup_and_large_anthology_bib_performance(tmp_path: Path):
    raw = tmp_path / "raw"
    for ver, extra in (("v1", "First version."), ("v2", "Second version.")):
        vdir = raw / "unzipped" / "2412.99998" / ver
        vdir.mkdir(parents=True)
        # 300 KB of prose (~3000 sentences) + citations into huge bib
        body_paras = "\n\n".join(
            f"Paragraph {i} with inline $x_{i} + y_{i} = z_{i}$ and citation \\cite{{acl_10,acl_12345}}."
            for i in range(600)
        )
        tex = (
            "\\documentclass{article}\n\\title{Scale Test}\n\\begin{document}\n"
            f"\\section{{Method}}\n{extra}\n\n{body_paras}\n"
            "\\bibliographystyle{plain}\n\\bibliography{anthology}\n\\end{document}\n"
        )
        (vdir / "main.tex").write_text(tex, encoding="utf-8")

        bib_lines = [
            f'@inproceedings{{acl_{i},\n  author = "Author {i}",\n  title = "Paper title {i} about scaling",\n  year = "2024",\n  url = "https://aclanthology.org/2024.acl-{i}%20v1"\n}}'
            for i in range(15000)
        ]
        (vdir / "anthology.bib").write_text("\n".join(bib_lines), encoding="utf-8")

    paper = {
        "id": "2412.99998",
        "versions": [
            {"version": "v1", "source_status": "success"},
            {"version": "v2", "source_status": "success"},
        ],
    }
    started = time.perf_counter()
    res = process_publication(paper, raw)
    elapsed = time.perf_counter() - started

    assert elapsed < 3.0, f"Parser too slow on 15k-entry anthology.bib + 2 versions: {elapsed:.2f}s"
    assert [m["status"] for m in res["manifests"]] == ["success", "success"]
    assert len(res["bibtex"]) == 2
    assert validate_rows(res["elements"], res["hierarchy"], res["bibtex"]) == []


def test_duplicate_keys_brace_cites_and_root_bbl_fallback(tmp_path: Path):
    raw = tmp_path / "raw"
    vdir = raw / "unzipped" / "2412.99997" / "v1"
    vdir.mkdir(parents=True)
    # Template defines cite macro / no explicit \bibliography command, brace-wrapped cite keys,
    # duplicate key in .bib + colliding inline \bibitem.
    tex = (
        "\\documentclass{article}\n\\title{Fallback Test}\n\\begin{document}\n"
        "We cite \\cite{{k1},{k2},{k3}}.\n"
        "\\begin{thebibliography}{9}\n"
        "\\bibitem{k1} Ignored duplicate inline.\n"
        "\\bibitem{k4} Unused inline.\n"
        "\\end{thebibliography}\n"
        "\\end{document}\n"
    )
    (vdir / "main.tex").write_text(tex, encoding="utf-8")
    (vdir / "main.bbl").write_text(
        "\\begin{thebibliography}{9}\n"
        "\\bibitem{k1} Duplicate k1 in bbl.\n"
        "\\bibitem{k2} Alice Smith.\\newblock BBL Recovered Title.\\newblock NeurIPS, 2024.\n"
        "\\end{thebibliography}\n",
        encoding="utf-8",
    )
    (vdir / "refs.bib").write_text(
        '@article{k1, title={First K1}, author={Bob}, year={2021}}\n'
        '@article{k1, title={Conflicting K1}, author={Bob}, year={2022}}\n'
        '@article{k3, title={Third K3}, author={Carol}, year={2023}}\n',
        encoding="utf-8",
    )
    # Also test normal \bibliography + duplicate inline + brace cites
    v2dir = raw / "unzipped" / "2412.99997" / "v2"
    v2dir.mkdir(parents=True)
    (v2dir / "main.tex").write_text(
        "\\documentclass{article}\n\\title{Fallback Test}\n\\begin{document}\n"
        "We cite \\cite{{k1},{k2}}.\n"
        "\\begin{thebibliography}{9}\n"
        "\\bibitem{k1} Inline collision.\n"
        "\\end{thebibliography}\n"
        "\\bibliography{refs}\n\\end{document}\n",
        encoding="utf-8",
    )
    (v2dir / "refs.bib").write_text(
        '@article{k1, title={First K1}, author={Bob}, year={2021}}\n'
        '@article{k1, title={Conflicting K1}, author={Bob}, year={2022}}\n',
        encoding="utf-8",
    )
    (v2dir / "main.bbl").write_text(
        "\\begin{thebibliography}{9}\n"
        "\\bibitem{k2} Alice Smith.\\newblock BBL Recovered Title.\\newblock NeurIPS, 2024.\n"
        "\\end{thebibliography}\n",
        encoding="utf-8",
    )
    paper = {
        "id": "2412.99997",
        "title": "Fallback Test",
        "versions": [
            {"version": "v1", "source_status": "success"},
            {"version": "v2", "source_status": "success"},
        ],
    }
    res = process_publication(paper, raw)
    assert res["manifests"][1]["unresolved_cites"] == []
    assert any("duplicate citation key" in d for d in res["manifests"][1]["diagnostics"])
    assert validate_rows(res["elements"], res["hierarchy"], res["bibtex"]) == []

    # Test root.bbl recovery without \bibliography on v1 (v1 had no \bibliography, k1 in inline, k2 recovered from main.bbl)
    v1_only = {
        "id": "2412.99996",
        "title": "Root BBL Only",
        "versions": [{"version": "v1", "source_status": "success"}],
    }
    raw2 = tmp_path / "raw2"
    d1 = raw2 / "unzipped" / "2412.99996" / "v1"
    d1.mkdir(parents=True)
    (d1 / "paper.tex").write_text(
        "\\documentclass{article}\n\\title{Root BBL Only}\n\\begin{document}\n"
        "See \\cite{{k2}}.\n\\end{document}\n",
        encoding="utf-8",
    )
    (d1 / "paper.bbl").write_text(
        "\\begin{thebibliography}{9}\n"
        "\\bibitem{k2} Alice.\\newblock Recovered Without Bib Macro.\\newblock ICML, 2024.\n"
        "\\end{thebibliography}\n",
        encoding="utf-8",
    )
    res2 = process_publication(v1_only, raw2)
    assert res2["manifests"][0]["status"] == "success"
    assert res2["manifests"][0]["unresolved_cites"] == []
    assert res2["bibtex"][0]["citation_key"] == "k2"


def test_half_open_interval_extended_lists_and_root_disambiguation(tmp_path: Path):
    import pytest
    raw = tmp_path / "raw"
    # 1) Half-open interval after \item + compactitem + multi-root exact title match
    v1 = raw / "unzipped" / "2412.99995" / "v1"
    v1.mkdir(parents=True)
    (v1 / "main.tex").write_text(
        "\\documentclass{article}\n"
        "\\title{Cross-View Image Set\\\\Geo-Localization}\n"
        "\\begin{document}\n"
        "\\begin{enumerate}\n"
        "\\item [0, 1) is a half-open interval.\n"
        "\\end{enumerate}\n"
        "\\begin{compactitem}\n"
        "\\item Compact item one.\n"
        "\\end{compactitem}\n"
        "\\end{document}\n",
        encoding="utf-8",
    )
    (v1 / "rebuttal.tex").write_text(
        "\\documentclass{article}\n\\title{Guidelines for Author Response}\n"
        "\\begin{document}Response text.\\end{document}\n",
        encoding="utf-8",
    )
    # 2) Top-level vs nested subfolder duplicate title
    v2 = raw / "unzipped" / "2412.99995" / "v2"
    (v2 / "sub").mkdir(parents=True)
    (v2 / "main.tex").write_text(
        "\\documentclass{article}\n\\title{Cross-View Image Set Geo-Localization}\n"
        "\\begin{document}Top level main.\\end{document}\n",
        encoding="utf-8",
    )
    (v2 / "sub" / "main.tex").write_text(
        "\\documentclass{article}\n\\title{Cross-View Image Set Geo-Localization}\n"
        "\\begin{document}Subdir copy.\\end{document}\n",
        encoding="utf-8",
    )
    (v2 / "unused_broken.tex").write_text("\\newcommand{\\bad}{\\foo[unclosed", encoding="utf-8")

    paper = {
        "id": "2412.99995",
        "title": "Cross-View Image Set Geo-Localization",
        "versions": [
            {"version": "v1", "source_status": "success"},
            {"version": "v2", "source_status": "success"},
        ],
    }
    res = process_publication(paper, raw)
    assert res["manifests"][0]["status"] == "success"
    assert res["manifests"][0]["root"] == "main.tex"
    assert res["manifests"][0]["root_selection"] == "title_match"
    assert res["manifests"][1]["status"] == "success"
    assert res["manifests"][1]["root"] == "main.tex"
    assert res["manifests"][1]["root_selection"] == "title_match_top_level"

    # 3) Genuinely ambiguous top-level roots with identical titles must still fail
    v3 = raw / "unzipped" / "2412.99994" / "v1"
    v3.mkdir(parents=True)
    for fname in ("a.tex", "b.tex"):
        (v3 / fname).write_text(
            "\\documentclass{article}\n\\title{Same Title}\n\\begin{document}Text.\\end{document}\n",
            encoding="utf-8",
        )
    res_amb = process_publication(
        {"id": "2412.99994", "title": "Same Title", "versions": [{"version": "v1", "source_status": "success"}]},
        raw,
    )
    assert res_amb["manifests"][0]["status"] == "error"
    assert "Expected one compilation root" in res_amb["manifests"][0]["diagnostics"][0]

