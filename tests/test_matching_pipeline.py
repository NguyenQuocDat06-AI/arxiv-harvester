"""Kiểm thử toàn diện Milestone 3 (cleaning, labeling, features, ranking, HF packaging)."""
from __future__ import annotations

import math
from pathlib import Path
import random

import numpy as np
import pyarrow as pa
import pyarrow.parquet as pq

from src.crawler.storage import COURSE_PAPERS_SCHEMA, COURSE_REFERENCES_SCHEMA
from src.matching.cleaning import extract_arxiv_id, extract_year, normalize_title, parse_author_surnames, strip_latex
from src.matching.features import FEATURE_NAMES, PARTITION_TO_CODE
from src.matching.labeling import (
    MEMBER_RANGES,
    _bib_input_anomaly_rate,
    assign_member_id,
    build_labeled_dataset,
    prepare_bib_entry,
    prepare_ref_candidate,
    write_manual_labels_jsonl,
)
from src.matching.model import PREDICTIONS_SCHEMA, bootstrap_mrr_ci, compute_ranking_metrics, run_matching_models
from src.matching.pipeline import run_pipeline
from src.parser.storage import BIBTEX_SCHEMA, ELEMENTS_SCHEMA, HIERARCHY_SCHEMA
from tools.package_hf_dataset import package_hf_dataset, validate_hf_staging


def test_cleaning_helpers() -> None:
    assert strip_latex(r"\textbf{Attention} Is All You Need: Schr\"odinger") == "attention is all you need: schrodinger"
    assert normalize_title(r"Deep Learning -- A Survey!") == "deep learning a survey"
    assert extract_arxiv_id("https://arxiv.org/abs/2406.12938v2") == "2406.12938"
    assert extract_arxiv_id("arXiv:hep-th/9901001") == "hep-th/9901001"
    assert extract_arxiv_id("10.1109/cvpr52688.2022.01553") is None
    assert extract_arxiv_id("10.48550/arXiv.2301.10140") == "2301.10140"
    assert extract_arxiv_id("\\doarXiv{2101.04464}") == "2101.04464"
    assert extract_year(None, "2023-05-11") == 2023
    authors = parse_author_surnames(["Vaswani, Ashish", "Noam Shazeer", "et al."])
    assert authors[0] == ("vaswani", "a")
    assert authors[1] == ("shazeer", "n")
    assert len(authors) == 2


def test_member_range_mapping() -> None:
    assert assign_member_id("2406.12938") == "24120474"
    assert assign_member_id("2406.17938") == "24120470"
    assert assign_member_id("2407.12839") == "24120438"
    assert assign_member_id("2412.18848") == "24120282"
    assert assign_member_id("2501.02641") == "24120282"
    assert assign_member_id("2502.03235") == "24120237"


def _make_synthetic_corpus(base: Path) -> tuple[Path, Path, Path]:
    rng = random.Random(123)
    course_dir = base / "course"
    parsed_dir = base / "parsed"
    course_dir.mkdir(parents=True, exist_ok=True)
    for sub in ("elements", "hierarchy", "bibtex"):
        (parsed_dir / sub).mkdir(parents=True, exist_ok=True)

    topics = [
        ("Attention Mechanisms for Transformer Language Models", "Vaswani", 2017),
        ("Residual Networks for Deep Visual Recognition", "He", 2016),
        ("Bidirectional Encoder Representations for NLP", "Devlin", 2019),
        ("Graph Convolutional Semi-Supervised Learning", "Kipf", 2017),
        ("Diffusion Probabilistic Image Synthesis Models", "Ho", 2020),
        ("Contrastive Self-Supervised Representation Learning", "Chen", 2020),
        ("Neural Radiance Fields for View Synthesis", "Mildenhall", 2020),
        ("FlashAttention Fast Memory-Efficient Exact Attention", "Dao", 2022),
        ("Low-Rank Adaptation of Large Language Models", "Hu", 2021),
        ("Retrieval-Augmented Generation for Knowledge Tasks", "Lewis", 2020),
        ("Denoising Diffusion Implicit Generative Samplers", "Song", 2021),
        ("Vision Transformers for Image Patch Classification", "Dosovitskiy", 2021),
        ("Adam Stochastic Gradient Optimization Method", "Kingma", 2015),
        ("Batch Normalization Accelerating Deep Network Training", "Ioffe", 2015),
        ("Dropout Regularization Preventing Co-adaptation", "Srivastava", 2014),
        ("Masked Autoencoders as Scalable Vision Learners", "He", 2022),
        ("Layer Normalization in Recurrent Architectures", "Ba", 2016),
        ("Swin Hierarchical Shifted Window Transformers", "Liu", 2021),
        ("Segment Anything Zero-Shot Visual Prompting", "Kirillov", 2023),
        ("Direct Preference Optimization Alignment Method", "Rafailov", 2023),
        ("State Space Sequence Modeling with Mamba", "Gu", 2023),
        ("Mixture of Experts Sparse Routing Scaling", "Fedus", 2022),
    ]

    papers_rows = []
    ref_rows = []
    bib_rows = []
    elem_rows = []
    hier_rows = []

    # Tạo 12 bài cho mỗi thành viên (tổng 60 bài): 6 bài >= 20 refs & >= 20 bibtex, 6 bài nhỏ hơn
    for m_idx, (mid, _, lo, _) in enumerate(MEMBER_RANGES):
        for i in range(12):
            seq = lo[1] + i
            pid = f"{lo[0]:04d}.{seq:05d}"
            papers_rows.append({
                "arxiv_id": pid,
                "title": f"Synthetic Study {m_idx}-{i}",
                "authors": [f"Author {m_idx}"],
                "submission_date": "2024-06-15",
                "revised_dates": [],
                "venue": None,
            })

            p_key = pid.replace(".", "-")
            root_id = f"{p_key}#root1"
            intro_id = f"{p_key}#sec1"
            meth_id = f"{p_key}#sec2"
            elem_rows.extend([
                {"element_id": root_id, "arxiv_id": pid, "kind": "document", "content": "Document"},
                {"element_id": intro_id, "arxiv_id": pid, "kind": "section", "content": "Introduction and Related Work"},
                {"element_id": meth_id, "arxiv_id": pid, "kind": "section", "content": "Proposed Method"},
            ])
            hier_rows.extend([
                {"arxiv_id": pid, "version": 1, "element_id": intro_id, "parent_id": root_id},
                {"arxiv_id": pid, "version": 1, "element_id": meth_id, "parent_id": root_id},
            ])

            n_entries = 25 if i < 6 else 5
            for j in range(n_entries):
                t_title, t_author, t_year = topics[(j + i + m_idx) % len(topics)]
                ref_id = f"20{j % 25:02d}.{10000 + m_idx * 100 + i * 30 + j:05d}"
                # Để 15% mục không có trong crawled references nhằm kiểm tra hàng all-negative
                has_crawled_match = (j % 7 != 6)
                if has_crawled_match:
                    ref_rows.append({
                        "arxiv_id": pid,
                        "ref_arxiv_id": ref_id,
                        "ref_title": f"{t_title} Variant {i}-{j}",
                        "ref_authors": [f"Alex {t_author}", "Coauthor Beta"],
                        "ref_submission_date": f"{t_year}-03-01",
                        "ref_s2_id": f"s2_{ref_id}",
                    })
                ckey = f"{t_author.lower()}{t_year}_{j}"
                bib_title = f"\\textbf{{{t_title}}} Variant {i}-{j}" if j % 2 == 0 else f"{t_title} Variant {i}-{j}"
                bib_rows.append({
                    "arxiv_id": pid,
                    "citation_key": ckey,
                    "entry_type": "article",
                    "title": bib_title,
                    "authors": [f"{t_author}, Alex", "Beta, Coauthor"],
                    "year": t_year,
                    "doi": f"10.48550/arXiv.{ref_id}" if (has_crawled_match and j % 5 == 0) else None,
                    "journal": "arXiv preprint",
                    "url": None,
                })
                sent_id = f"{p_key}#s{j}"
                elem_rows.append({
                    "element_id": sent_id,
                    "arxiv_id": pid,
                    "kind": "sentence",
                    "content": f"Prior work by {t_author} on {t_title} \\cite{{{ckey}}} motivated our design.",
                })
                hier_rows.append({
                    "arxiv_id": pid,
                    "version": 1,
                    "element_id": sent_id,
                    "parent_id": intro_id if j % 2 == 0 else meth_id,
                })

    pq.write_table(pa.Table.from_pylist(papers_rows, schema=COURSE_PAPERS_SCHEMA), course_dir / "papers.parquet")
    pq.write_table(pa.Table.from_pylist(ref_rows, schema=COURSE_REFERENCES_SCHEMA), course_dir / "references.parquet")
    pq.write_table(pa.Table.from_pylist(elem_rows, schema=ELEMENTS_SCHEMA), parsed_dir / "elements/part-0.parquet")
    pq.write_table(pa.Table.from_pylist(hier_rows, schema=HIERARCHY_SCHEMA), parsed_dir / "hierarchy/part-0.parquet")
    pq.write_table(pa.Table.from_pylist(bib_rows, schema=BIBTEX_SCHEMA), parsed_dir / "bibtex/part-0.parquet")
    return course_dir, parsed_dir, base / "m3_out"


def test_end_to_end_matching_and_hf_packaging(tmp_path: Path) -> None:
    course_dir, parsed_dir, out_dir = _make_synthetic_corpus(tmp_path)
    summary = run_pipeline(
        papers_path=course_dir / "papers.parquet",
        references_path=course_dir / "references.parquet",
        parsed_dir=parsed_dir,
        output_dir=out_dir,
        auto_fraction=0.20,
        seed=42,
    )

    lbl = summary["labeling"]
    assert lbl["manual_papers"] == 25
    assert lbl["manual_entries"] >= 500
    assert lbl["auto_papers"] >= math.ceil(0.10 * (60 - 25))
    assert lbl["split_papers"]["test"] == {"manual": 5, "auto": 5}
    assert lbl["split_papers"]["valid"] == {"manual": 5, "auto": 5}

    best = summary["best_model"]
    test_mrr = summary["models"][best]["test"]["mrr_at_5"]
    assert test_mrr > 0.70

    # Kiểm tra trực tiếp schema bảng predictions và tính không trùng lặp partition theo arxiv_id
    pred_tbl = pq.read_table(out_dir / "predictions/predictions-00000.parquet")
    assert pred_tbl.schema.equals(PREDICTIONS_SCHEMA, check_metadata=False)
    df_p = pred_tbl.to_pandas()
    assert df_p.groupby("arxiv_id")["partition"].nunique().max() == 1

    # Kiểm tra compute_ranking_metrics và bootstrap_mrr_ci trên dữ liệu nhỏ
    m = compute_ranking_metrics(df_p[df_p["partition"] == "test"])
    assert abs(m["mrr_at_5"] - test_mrr) < 1e-6
    assert m["mrr_at_5"] >= m["mrr_at_5_all_rows"] > 0.0
    ci = bootstrap_mrr_ci(df_p[df_p["partition"] == "test"], n_boot=200, seed=42)
    assert 0.0 <= ci["ci95_low"] <= ci["mean"] <= ci["ci95_high"] <= 1.0
    assert ci["n_clusters"] == 10

    # Kiểm tra đóng gói chuẩn 6 bảng Hugging Face
    hf_dir = tmp_path / "hf_staging"
    hf_manifest = package_hf_dataset(
        course_dir=course_dir,
        parsed_dir=parsed_dir,
        predictions_dir=out_dir / "predictions",
        output_dir=hf_dir,
        max_rows_per_shard={
            "papers": 25,
            "references": 200,
            "elements": 200,
            "hierarchy": 200,
            "bibtex": 200,
            "predictions": 150,
        },
    )
    assert hf_manifest["valid"] is True
    assert set(hf_manifest["tables"]) == {"papers", "references", "elements", "hierarchy", "bibtex", "predictions"}
    assert validate_hf_staging(hf_dir)["valid"] is True


def _load_bib_refs_from_dir(course_dir: Path, parsed_dir: Path):
    bib_by_paper = {}
    refs_by_paper = {}
    paper_ids = []
    for row in pq.read_table(course_dir / "papers.parquet").to_pylist():
        paper_ids.append(row["arxiv_id"])
    for f in sorted((parsed_dir / "bibtex").glob("*.parquet")):
        for row in pq.read_table(f).to_pylist():
            bib_by_paper.setdefault(row["arxiv_id"], []).append(prepare_bib_entry(row))
    for row in pq.read_table(course_dir / "references.parquet").to_pylist():
        if row.get("ref_arxiv_id"):
            refs_by_paper.setdefault(row["arxiv_id"], []).append(prepare_ref_candidate(row))
    return paper_ids, bib_by_paper, refs_by_paper


def test_split_invariance_with_and_without_manual_labels_path(tmp_path: Path) -> None:
    course_dir, parsed_dir, _ = _make_synthetic_corpus(tmp_path)
    paper_ids, bib_by_paper, refs_by_paper = _load_bib_refs_from_dir(course_dir, parsed_dir)

    entries_auto, summary_auto = build_labeled_dataset(
        paper_ids,
        bib_by_paper,
        refs_by_paper,
        auto_fraction=0.20,
        seed=42,
    )

    manual_jsonl = tmp_path / "manual_labels.jsonl"
    manual_truth = {
        (e.arxiv_id, e.citation_key): (e.groundtruth_arxiv_id, e.match_reason, e.confidence)
        for e in entries_auto
        if e.label_source == "manual"
    }
    write_manual_labels_jsonl(
        manual_jsonl,
        summary_auto["manual_paper_ids"],
        bib_by_paper,
        refs_by_paper,
        manual_truth,
    )

    entries_file, summary_file = build_labeled_dataset(
        paper_ids,
        bib_by_paper,
        refs_by_paper,
        auto_fraction=0.20,
        seed=42,
        manual_labels_path=manual_jsonl,
    )

    assert summary_auto["manual_paper_ids"] == summary_file["manual_paper_ids"]
    assert summary_auto["auto_papers_per_member"] == summary_file["auto_papers_per_member"]
    assert summary_auto["paper_partition"] == summary_file["paper_partition"]
    assert [(e.arxiv_id, e.citation_key, e.partition, e.groundtruth_arxiv_id) for e in entries_auto] == [
        (e.arxiv_id, e.citation_key, e.partition, e.groundtruth_arxiv_id) for e in entries_file
    ]


def test_input_stratified_manual_split_balances_anomalies(tmp_path: Path) -> None:
    course_dir, parsed_dir, _ = _make_synthetic_corpus(tmp_path)
    paper_ids, bib_by_paper, refs_by_paper = _load_bib_refs_from_dir(course_dir, parsed_dir)

    # Làm nhiễu đầu vào BibTeX cho 5 bài thuộc các thành viên khác nhau (1 bài nhiễu nặng mỗi thành viên)
    for m_idx, (mid, _, lo, _) in enumerate(MEMBER_RANGES):
        noisy_pid = f"{lo[0]:04d}.{lo[1]:05d}"
        mutated = []
        for idx, b in enumerate(bib_by_paper[noisy_pid]):
            if idx < 12 + m_idx:
                mutated.append(prepare_bib_entry({
                    "arxiv_id": noisy_pid,
                    "citation_key": b.citation_key,
                    "entry_type": "misc",
                    "title": "",
                    "authors": [],
                    "year": b.year,
                    "doi": "",
                    "journal": "",
                    "url": "",
                }))
            else:
                mutated.append(b)
        bib_by_paper[noisy_pid] = mutated
        assert _bib_input_anomaly_rate(bib_by_paper[noisy_pid]) > 0.40

    _, summary = build_labeled_dataset(
        paper_ids,
        bib_by_paper,
        refs_by_paper,
        auto_fraction=0.20,
        seed=42,
    )

    part_map = summary["paper_partition"]
    manual_pids = summary["manual_paper_ids"]
    for mid, _, _, _ in MEMBER_RANGES:
        m_parts = [part_map[p] for p in manual_pids if assign_member_id(p) == mid]
        assert sorted(m_parts) == ["test", "train", "train", "train", "valid"]

    # Top-5 bài có anomaly cao nhất được phân bổ đủ cả 3 tập train/valid/test (3:1:1)
    top5_noisy = sorted(
        manual_pids,
        key=lambda pid: (-_bib_input_anomaly_rate(bib_by_paper[pid]), pid),
    )[:5]
    top5_parts = [part_map[p] for p in top5_noisy]
    assert top5_parts.count("test") == 1
    assert top5_parts.count("valid") == 1
    assert top5_parts.count("train") == 3


def test_heuristic_baseline_does_not_leak_m2_tie_breakers() -> None:
    n_feat = len(FEATURE_NAMES)
    # 30 queries: 20 train (mixed pos/neg), 5 valid, 5 test; mỗi query có 2 ứng viên:
    # cand 0 = "2301.00001" (neg, xếp trước theo bảng chữ cái), cand 1 = "2305.00002" (pos)
    n_queries = 30
    n_pairs = n_queries * 2
    X = np.zeros((n_pairs, n_feat), dtype=np.float32)
    y = np.zeros(n_pairs, dtype=np.int8)
    groups = np.zeros(n_pairs, dtype=np.int32)
    part_codes = np.zeros(n_pairs, dtype=np.int8)
    cand_ref_ids: list[str] = []
    query_meta: list[tuple[str, str, str, str, str | None]] = []

    for qid in range(n_queries):
        part = "train" if qid < 20 else ("valid" if qid < 25 else "test")
        pcode = PARTITION_TO_CODE[part]
        aid = f"2501.{qid + 1:05d}"
        ckey = f"key_{qid}"
        query_meta.append((aid, part, "manual", ckey, "2305.00002"))

        i0, i1 = qid * 2, qid * 2 + 1
        groups[i0] = qid
        groups[i1] = qid
        part_codes[i0] = pcode
        part_codes[i1] = pcode
        cand_ref_ids.extend(["2301.00001", "2305.00002"])
        y[i0] = 0
        y[i1] = 1

        # Với test queries, các biến của heuristic_baseline (12: id, 5: tfidf, 8: author_jaccard) đều bằng 0.0;
        # chỉ các biến ngữ cảnh M2 (23, 24) và cite_key (16) ưu tiên ứng viên dương "2305.00002".
        if part != "test":
            X[i1, 5] = 0.8
            X[i1, 8] = 0.7
        X[i1, 16] = 1.0
        X[i1, 23] = 0.9
        X[i1, 24] = 1.0

    bundle = {
        "X": X,
        "y": y,
        "groups": groups,
        "part_codes": part_codes,
        "query_meta": query_meta,
        "cand_ref_ids": cand_ref_ids,
        "empty_pool_entries": [],
        "feature_names": list(FEATURE_NAMES),
    }
    out = run_matching_models(bundle, seed=42)
    # Heuristic baseline không được dùng tie_breakers M2 -> hòa 0.0 -> xếp "2301.00001" #1 -> R@1 == 0.0
    heur_test = out["models"]["heuristic_baseline"]["test"]
    assert heur_test["recall_at_1"] == 0.0
    assert heur_test["mrr_at_5"] == 0.5
    assert heur_test["mrr_at_5_all_rows"] == 0.5
    # Logistic Regression học được ngữ cảnh M2 -> dự đoán đúng hạng #1 trên Test
    assert out["models"]["logistic_regression"]["test"]["recall_at_1"] == 1.0
