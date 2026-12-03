"""Kiểm thử hồi quy cho 7 nâng cấp kỹ thuật toàn diện (M1, M2, M3) đối chiếu đặc tả chính thức."""
from __future__ import annotations

import xml.etree.ElementTree as ET
import numpy as np

from src.crawler.discovery import _parse_entry
from src.matching.cleaning import parse_author_surnames, strip_latex
from src.matching.model import rank_top5_from_scores
from src.parser.bibliography import parse_bibitems, unify_entries
from src.parser.hierarchy import parse_hierarchy
from src.parser.latex import sentences
from src.parser.normalize import normalize


def test_m1_discovery_parses_pre2007_legacy_arxiv_id():
    atom_xml = """
    <entry xmlns="http://www.w3.org/2005/Atom" xmlns:arxiv="http://arxiv.org/schemas/atom">
      <id>http://arxiv.org/abs/hep-th/9901001v2</id>
      <published>1999-01-01T00:00:00Z</published>
      <updated>1999-02-01T00:00:00Z</updated>
      <title>String Theory Legacy Entry</title>
      <summary>Abstract</summary>
      <author><name>Edward Witten</name></author>
      <category term="hep-th"/>
      <arxiv:primary_category term="hep-th"/>
    </entry>
    """
    rec = _parse_entry(ET.fromstring(atom_xml))
    assert rec is not None
    assert rec["id"] == "hep-th/9901001"
    assert [v["version"] for v in rec["versions"]] == ["v1", "v2"]


def test_m2_sentence_splitter_protects_academic_abbreviations():
    prose = (
        "Compare Sec. 3.2 and Thm. 4 w.r.t. baseline, cf. Smith et al. in Figs. 2-4 and Eqs. (1)-(3). "
        "Next sentence starts cleanly here."
    )
    sents = sentences(prose)
    assert len(sents) == 2
    assert "Sec. 3.2" in sents[0] and "Thm. 4" in sents[0] and "Figs. 2-4" in sents[0]
    assert sents[1] == "Next sentence starts cleanly here."


def test_m2_hierarchy_excludes_labeled_references_and_includes_appendices_and_starred_ack():
    tex = (
        "\\documentclass{article}\n"
        "\\begin{document}\n"
        "\\section{Introduction}\nBody sentence.\n\n"
        "\\section*{Acknowledgements\\label{sec:ack}}\nThanks to funding.\n\n"
        "\\begin{appendices}\n"
        "\\section{Proof of Lemma 1}\nAppendix proof sentence.\n"
        "\\end{appendices}\n"
        "\\section*{\\textbf{References}\\label{sec:ref}}\n"
        "Should be excluded from hierarchy.\n"
        "\\end{document}\n"
    )
    tree = parse_hierarchy(tex)
    headings = [(n.kind, n.content) for n in tree.nodes if n.kind == "section"]
    assert any("Introduction" in h for _, h in headings)
    assert any("Acknowledgements" in h for _, h in headings)
    assert any("Proof of Lemma 1" in h for _, h in headings)
    assert not any("References" in h for _, h in headings)
    all_text = " ".join(n.content for n in tree.nodes)
    assert "Should be excluded" not in all_text
    assert "Thanks to funding." in all_text
    assert "Appendix proof sentence." in all_text


def test_m2_normalize_strips_float_placement_and_layout_macros():
    raw_fig = "[!htbp] \\centering \\includegraphics{plot.pdf} \\caption{Main result} \\FloatBarrier"
    cleaned = normalize(raw_fig, kind="figure")
    assert "[!htbp]" not in cleaned
    assert "\\centering" not in cleaned
    assert "\\FloatBarrier" not in cleaned
    assert "Main result" in cleaned


def test_m2_bibitem_extracts_url_eprint_journal_and_unifies_across_versions():
    v1_tex = (
        "\\begin{thebibliography}{9}\n"
        "\\bibitem{kinney23} R. Kinney et al.\\newblock The Semantic Scholar Open Data Platform.\\newblock "
        "arXiv:2301.10140v2, 2023.\n"
        "\\end{thebibliography}\n"
    )
    v2_tex = (
        "\\begin{thebibliography}{9}\n"
        "\\bibitem{s2platform} R. Kinney et al.\\newblock The Semantic Scholar Open Data Platform.\\newblock "
        "In CoRR, \\url{https://arxiv.org/abs/2301.10140}, 2023.\n"
        "\\end{thebibliography}\n"
    )
    e1 = parse_bibitems(v1_tex, version=1)
    e2 = parse_bibitems(v2_tex, version=2)
    assert e1[0].fields["eprint"] == "2301.10140"
    assert e1[0].fields["url"] == "https://arxiv.org/abs/2301.10140"
    assert "CoRR" in e2[0].fields.get("journal", "")

    rows, mappings, _ = unify_entries("2501.00001", [*e1, *e2])
    assert len(rows) == 1
    assert mappings[1]["kinney23"] == mappings[2]["s2platform"]
    assert rows[0]["url"] == "https://arxiv.org/abs/2301.10140"
    assert rows[0]["year"] == 2023


def test_m3_cleaning_preserves_nordic_and_slavic_latex_ligatures():
    assert "lukasiewicz" in strip_latex(r"Jan \L{}ukasiewicz")
    assert "moller" in strip_latex(r"Christian M\o{}ller")
    assert "erdos" in strip_latex(r"Paul Erd\H{o}s")
    assert "gauss" in strip_latex(r"Carl Gau{\ss}")
    assert strip_latex(r"{T}ransformers and Schr{\"o}dinger") == "transformers and schrodinger"
    surnames = [s for s, _ in parse_author_surnames([r"Jan \L{}ukasiewicz", r"C. M\o{}ller", r"E. Schr{\"o}dinger"])]
    assert surnames == ["lukasiewicz", "moller", "schrodinger"]


def test_m3_postprocessing_tie_breaker_prefers_m2_citation_context():
    query_meta = [("2501.00001", "test", "manual", "smith2023", "2305.00002")]
    query_ids = np.array([0, 0], dtype=np.int32)
    cand_ref_ids = ["2301.00001", "2305.00002"]
    # Tied model scores; candidate 2 has stronger M2 citation sentence context
    scores = np.array([0.85, 0.85], dtype=np.float32)
    tie_breakers = np.array([0.05, 0.72], dtype=np.float32)
    df = rank_top5_from_scores(query_meta, query_ids, cand_ref_ids, scores, tie_breakers=tie_breakers)
    assert df.iloc[0]["cand_1"] == "2305.00002"
