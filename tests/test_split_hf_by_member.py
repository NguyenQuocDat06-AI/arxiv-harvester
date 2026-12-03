"""Kiểm thử đơn vị cho công cụ tách bộ dữ liệu 6 bảng Hugging Face theo 5 thành viên."""
from __future__ import annotations

from pathlib import Path

import pyarrow as pa
import pyarrow.parquet as pq

from tools.package_hf_dataset import TABLE_SCHEMAS, validate_hf_staging
from tools.split_hf_by_member import MEMBER_METADATA, split_dataset_by_member

SAMPLE_IDS_BY_MEMBER: dict[str, list[str]] = {
    "24120474": ["2406.13001", "2406.13002"],
    "24120470": ["2406.18001", "2407.01001"],
    "24120438": ["2407.13001", "2407.14001"],
    "24120282": ["2412.19001", "2501.01001"],
    "24120237": ["2502.04001", "2502.05001"],
}


def _build_synthetic_full_dataset(root: Path) -> None:
    papers_rows = []
    refs_rows = []
    elem_rows = []
    hier_rows = []
    bib_rows = []
    pred_rows = []

    for mid, aids in SAMPLE_IDS_BY_MEMBER.items():
        for idx, aid in enumerate(aids):
            papers_rows.append(
                {
                    "arxiv_id": aid,
                    "title": f"Paper {aid}",
                    "authors": ["Author A", "Author B"],
                    "submission_date": "2025-01-01",
                    "revised_dates": ["2025-01-01"],
                    "venue": None,
                }
            )
            refs_rows.append(
                {
                    "arxiv_id": aid,
                    "ref_arxiv_id": "1706.03762",
                    "ref_title": "Attention Is All You Need",
                    "ref_authors": ["Ashish Vaswani"],
                    "ref_submission_date": "2017-06-12",
                    "ref_s2_id": f"s2_{mid}_{idx}",
                }
            )
            elem_rows.append(
                {
                    "element_id": f"{aid}#root1",
                    "arxiv_id": aid,
                    "kind": "document",
                    "content": "Root",
                }
            )
            elem_rows.append(
                {
                    "element_id": f"{aid}#s1",
                    "arxiv_id": aid,
                    "kind": "sentence",
                    "content": "Hello world.",
                }
            )
            hier_rows.append(
                {
                    "arxiv_id": aid,
                    "version": 1,
                    "element_id": f"{aid}#s1",
                    "parent_id": f"{aid}#root1",
                }
            )
            bib_rows.append(
                {
                    "arxiv_id": aid,
                    "citation_key": "vaswani2017",
                    "entry_type": "article",
                    "title": "Attention Is All You Need",
                    "authors": ["Vaswani, Ashish"],
                    "year": 2017,
                    "doi": "",
                    "journal": "NeurIPS",
                    "url": "https://arxiv.org/abs/1706.03762",
                }
            )
            pred_rows.append(
                {
                    "arxiv_id": aid,
                    "partition": "test" if idx == 0 else "train",
                    "citation_key": "vaswani2017",
                    "groundtruth_arxiv_id": "1706.03762",
                    "cand_1": "1706.03762",
                    "cand_2": None,
                    "cand_3": None,
                    "cand_4": None,
                    "cand_5": None,
                }
            )

    data_by_table = {
        "papers": papers_rows,
        "references": refs_rows,
        "elements": elem_rows,
        "hierarchy": hier_rows,
        "bibtex": bib_rows,
        "predictions": pred_rows,
    }
    for tbl, rows in data_by_table.items():
        tdir = root / "data" / tbl
        tdir.mkdir(parents=True, exist_ok=True)
        table = pa.Table.from_pylist(rows, schema=TABLE_SCHEMAS[tbl])
        pq.write_table(table, tdir / f"{tbl}-00000.parquet", compression="snappy")


def test_split_dataset_by_member_conserves_rows_and_validates(tmp_path: Path) -> None:
    src_dir = tmp_path / "full_hf"
    out_dir = tmp_path / "member_slices"
    _build_synthetic_full_dataset(src_dir)

    summary = split_dataset_by_member(source_dir=src_dir, output_dir=out_dir)

    assert (out_dir / "README.md").is_file()
    assert (out_dir / "member_split_manifest.json").is_file()
    assert summary["source_totals"]["papers"] == 10
    assert summary["source_totals"]["elements"] == 20

    for mid in MEMBER_METADATA:
        mdir = out_dir / mid
        report = validate_hf_staging(mdir)
        assert report["valid"], f"Member {mid} failed validation: {report['errors']}"
        assert report["tables"]["papers"]["rows"] == 2
        assert report["tables"]["elements"]["rows"] == 4
        assert report["tables"]["predictions"]["rows"] == 2
        card = (mdir / "README.md").read_text(encoding="utf-8")
        assert mid in card
        assert "config_name: predictions" in card
