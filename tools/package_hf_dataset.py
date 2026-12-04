"""Đóng gói và kiểm chuẩn bộ dữ liệu 6 bảng Parquet chuẩn Hugging Face (M1 + M2 + M3)."""
from __future__ import annotations

import argparse
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import re
from typing import Any

import pyarrow as pa
import pyarrow.compute as pc
import pyarrow.parquet as pq

from src.crawler.storage import COURSE_PAPERS_SCHEMA, COURSE_REFERENCES_SCHEMA
from src.matching.model import PREDICTIONS_SCHEMA
from src.parser.storage import BIBTEX_SCHEMA, ELEMENTS_SCHEMA, HIERARCHY_SCHEMA

TABLE_SCHEMAS: dict[str, pa.Schema] = {
    "papers": COURSE_PAPERS_SCHEMA,
    "references": COURSE_REFERENCES_SCHEMA,
    "elements": ELEMENTS_SCHEMA,
    "hierarchy": HIERARCHY_SCHEMA,
    "bibtex": BIBTEX_SCHEMA,
    "predictions": PREDICTIONS_SCHEMA,
}

NON_NULL_COLUMNS: dict[str, tuple[str, ...]] = {
    "papers": ("arxiv_id",),
    "references": ("arxiv_id", "ref_arxiv_id"),
    "elements": ("element_id", "arxiv_id"),
    "hierarchy": ("arxiv_id", "element_id", "parent_id"),
    "bibtex": ("arxiv_id", "citation_key"),
    "predictions": ("arxiv_id", "partition", "citation_key"),
}

DEFAULT_MAX_ROWS_PER_SHARD: dict[str, int] = {
    "papers": 250_000,
    "references": 500_000,
    "elements": 1_000_000,
    "hierarchy": 1_500_000,
    "bibtex": 500_000,
    "predictions": 250_000,
}


def _cast_batch_to_schema(batch: pa.RecordBatch, schema: pa.Schema) -> pa.RecordBatch:
    if batch.schema.equals(schema, check_metadata=False):
        return batch
    table = pa.Table.from_batches([batch]).cast(schema)
    return table.to_batches()[0]


def _write_sharded_table(
    src_paths: list[Path],
    dest_dir: Path,
    table_name: str,
    schema: pa.Schema,
    max_rows_per_shard: int,
) -> dict[str, Any]:
    dest_dir.mkdir(parents=True, exist_ok=True)
    for old in dest_dir.glob("*.parquet"):
        old.unlink()

    shard_idx = 0
    rows_in_shard = 0
    total_rows = 0
    total_bytes = 0
    shard_files: list[str] = []
    writer: pq.ParquetWriter | None = None
    tmp_path: Path | None = None
    final_path: Path | None = None

    def _close_writer() -> None:
        nonlocal writer, tmp_path, final_path, total_bytes, shard_idx, rows_in_shard
        if writer is not None:
            writer.close()
            writer = None
            assert tmp_path is not None and final_path is not None
            os.replace(tmp_path, final_path)
            total_bytes += final_path.stat().st_size
            shard_files.append(final_path.name)
            shard_idx += 1
            rows_in_shard = 0

    try:
        for src in src_paths:
            pf = pq.ParquetFile(src)
            for batch in pf.iter_batches(batch_size=65536):
                if batch.num_rows == 0:
                    continue
                casted = _cast_batch_to_schema(batch, schema)
                offset = 0
                while offset < casted.num_rows:
                    if writer is None:
                        final_path = dest_dir / f"{table_name}-{shard_idx:05d}.parquet"
                        tmp_path = final_path.with_suffix(".parquet.tmp")
                        writer = pq.ParquetWriter(tmp_path, schema, compression="snappy")
                    room = max_rows_per_shard - rows_in_shard
                    take = min(room, casted.num_rows - offset)
                    sub_batch = casted.slice(offset, take)
                    writer.write_batch(sub_batch)
                    rows_in_shard += take
                    total_rows += take
                    offset += take
                    if rows_in_shard >= max_rows_per_shard:
                        _close_writer()
        _close_writer()
    finally:
        if writer is not None:
            writer.close()
        if tmp_path is not None and tmp_path.exists():
            tmp_path.unlink(missing_ok=True)

    # Bảo đảm luôn có ít nhất 1 file Parquet hợp lệ ngay cả khi bảng rỗng
    if not shard_files:
        final_path = dest_dir / f"{table_name}-00000.parquet"
        tmp_path = final_path.with_suffix(".parquet.tmp")
        pq.write_table(schema.empty_table(), tmp_path, compression="snappy")
        os.replace(tmp_path, final_path)
        total_bytes += final_path.stat().st_size
        shard_files.append(final_path.name)

    return {
        "shards": len(shard_files),
        "rows": total_rows,
        "bytes": total_bytes,
    }


TABLE_DESCRIPTIONS: dict[str, str] = {
    "papers": "Khóa `arxiv_id`; tiêu đề, danh sách tác giả, ngày nộp các phiên bản và nơi công bố (M1)",
    "references": "Khóa `(arxiv_id, ref_arxiv_id)`; thông tin bài báo arXiv được trích dẫn lấy từ Semantic Scholar (M1)",
    "elements": "Khóa `element_id`; các phần tử văn bản, công thức toán, hình và bảng sau chuẩn hóa và khử trùng (M2)",
    "hierarchy": "Khóa `(arxiv_id, version, element_id, parent_id)`; quan hệ cha con trong cây cấu trúc từng phiên bản (M2)",
    "bibtex": "Khóa `(arxiv_id, citation_key)`; mục tài liệu tham khảo hợp nhất từ `.bib`, `\\bibitem` và `.bbl` (M2)",
    "predictions": "Khóa `(arxiv_id, citation_key)`; tập phân chia dữ liệu (`train`/`valid`/`test`), nhãn thực và 5 ứng viên dự đoán hàng đầu (M3)",
}


def _fmt_int_vi(n: int) -> str:
    return f"{int(n):,}".replace(",", ".")


def _fmt_mib_vi(num_bytes: int) -> str:
    s = f"{num_bytes / (1024 ** 2):,.2f}"
    return s.replace(",", "X").replace(".", ",").replace("X", ".") + " MiB"


def hf_size_category(total_rows: int) -> str:
    """Trả về thẻ `size_categories` chuẩn Hugging Face Hub dựa trên tổng số dòng thực tế."""
    if total_rows >= 100_000_000:
        return "100M<n<1B"
    if total_rows >= 10_000_000:
        return "10M<n<100M"
    if total_rows >= 1_000_000:
        return "1M<n<10M"
    if total_rows >= 100_000:
        return "100K<n<1M"
    if total_rows >= 10_000:
        return "10K<n<100K"
    if total_rows >= 1_000:
        return "1K<n<10K"
    return "n<1K"


def build_dataset_card(table_stats: dict[str, dict[str, Any]]) -> str:
    """Sinh Hugging Face Dataset Card (README.md) kèm YAML configs chuẩn cho 6 bảng."""
    yaml_configs = "\n".join(
        f"- config_name: {name}\n  data_files:\n  - split: train\n    path: data/{name}/*.parquet"
        for name in ("papers", "references", "elements", "hierarchy", "bibtex", "predictions")
    )
    rows_md = "\n".join(
        f"| `{name}` | `data/{name}/*.parquet` | {st['shards']} | {_fmt_int_vi(st['rows'])} | {_fmt_mib_vi(st['bytes'])} | {TABLE_DESCRIPTIONS[name]} |"
        for name, st in table_stats.items()
    )
    total_rows = sum(st["rows"] for st in table_stats.values())
    total_shards = sum(st["shards"] for st in table_stats.values())
    total_gib = f"{sum(st['bytes'] for st in table_stats.values()) / (1024 ** 3):.2f}".replace(".", ",")
    size_tag = hf_size_category(total_rows)
    return f"""---
configs:
{yaml_configs}
license: cc-by-4.0
task_categories:
- text-retrieval
- feature-extraction
language:
- en
tags:
- arxiv
- scientific-publications
- latex
- bibtex
- reference-matching
size_categories:
- {size_tag}
---

# Bộ dữ liệu arXiv Harvester (25.000 bài báo)

Đây là bộ dữ liệu đầu ra của đồ án môn Nhập môn Khoa học Dữ liệu thực hiện tại Khoa Công nghệ Thông tin, Trường Đại học Khoa học Tự nhiên, ĐHQG-HCM. Bộ dữ liệu tổng hợp kết quả từ 5 phân vùng thành viên, gồm 25.000 bài báo khoa học trên arXiv (41.498 phiên bản, nộp từ tháng 06/2024 đến tháng 02/2025) trải qua ba giai đoạn xử lý:
1. Thu thập thông tin bài báo, mã nguồn đa phiên bản và danh sách tài liệu tham khảo từ Semantic Scholar (Milestone 1).
2. Phân tích cây cấu trúc LaTeX, chuẩn hóa công thức toán học và khử trùng xuyên phiên bản cho phần tử văn bản cùng mục BibTeX (Milestone 2).
3. Khớp mục tài liệu tham khảo BibTeX với mã bài báo arXiv bằng mô hình học máy cổ điển LightGBM và xuất kết quả xếp hạng 5 ứng viên hàng đầu (Milestone 3).

Liên kết liên quan:
- Mã nguồn dự án: https://github.com/NguyenQuocDat06-AI/arxiv-harvester
- Báo cáo phân tích Milestone 1 và Milestone 2 (Jupyter Book): https://nguyenquocdat06-ai.github.io/arxiv-harvester-book/

## Cấu trúc 6 bảng dữ liệu Parquet

Toàn bộ dữ liệu gồm {_fmt_int_vi(total_rows)} dòng chia thành {total_shards} tệp Parquet nén Snappy (tổng dung lượng {total_gib} GiB), lưu phẳng theo đúng tên bảng để có thể xem trực tiếp trên trình duyệt:

| Tên bảng | Đường dẫn tệp | Số phân mảnh | Số dòng | Dung lượng | Khóa chính và nội dung |
|---|---|---:|---:|---:|---|
{rows_md}

## Định dạng nhãn và quy ước đánh giá MRR@5

- **Tập gán nhãn đầu vào (`labels/manual_labels_reviewed.jsonl`)**: Lưu một đối tượng JSON mỗi dòng gồm các trường `arxiv_id`, `member_id`, `citation_key`, `groundtruth_arxiv_id` (`null` nếu ngoài arXiv), `match_reason`, `confidence`, `machine_guess`, `changed_from_auto` và `audit_note`.
- **Bảng `predictions`**: Chỉ chứa các bài nằm trong tập huấn luyện (`train`), tập kiểm định (`valid`) hoặc tập kiểm thử (`test`) đã gán nhãn (chia theo đơn vị `arxiv_id`, mỗi thành viên đóng góp 1 bài gán nhãn thủ công và 1 bài gán nhãn tự động vào `test`, tương tự cho `valid`).
- **Quy ước `|Q|` (giải đáp thắc mắc Milestone 3, STT 4 và STT 8)**: Chỉ số `MRR@5` chính được tính trên tập các mục có `groundtruth_arxiv_id` hợp lệ (các mục `null` được giữ nguyên trong bảng `predictions` để bảo toàn đầy đủ mọi mục BibTeX của từng bài và báo cáo riêng qua tỷ lệ quy đổi toàn bảng `mrr_at_5_all_rows`).

## Cách tải dữ liệu trong Python

Sử dụng thư viện `datasets` để tải từng bảng theo tham số `name`:

```python
from datasets import load_dataset

papers = load_dataset("nquocdat06/arxiv-harvester-data", name="papers", split="train")
references = load_dataset("nquocdat06/arxiv-harvester-data", name="references", split="train")
predictions = load_dataset("nquocdat06/arxiv-harvester-data", name="predictions", split="train")
```

## Nhóm thực hiện

- Nguyễn Quốc Đạt (24120282): dải mã arXiv từ 2412.18848 đến 2501.02641
- Nguyễn Đình Tuấn (24120237): dải mã arXiv từ 2502.03235 đến 2502.08234
- Trần Nguyên Tân (24120438): dải mã arXiv từ 2407.12839 đến 2407.17838
- Dương Phan Minh Trí (24120470): dải mã arXiv từ 2406.17938 đến 2407.02838
- Trịnh Vỹ Triết (24120474): dải mã arXiv từ 2406.12938 đến 2406.17937
"""


def validate_hf_staging(staging_dir: str | Path) -> dict[str, Any]:
    """Kiểm tra đầy đủ cấu trúc thư mục, cấu hình YAML, lược đồ Arrow và dữ liệu của 6 bảng."""
    root = Path(staging_dir).resolve()
    errors: list[str] = []
    table_reports: dict[str, Any] = {}

    readme_path = root / "README.md"
    if not readme_path.is_file():
        errors.append("Missing README.md dataset card")
    else:
        readme_text = readme_path.read_text(encoding="utf-8")
        for tbl in TABLE_SCHEMAS:
            if f"config_name: {tbl}" not in readme_text or f"path: data/{tbl}/*.parquet" not in readme_text:
                errors.append(f"README.md missing YAML config entry for {tbl}")

    for name, expected_schema in TABLE_SCHEMAS.items():
        tdir = root / "data" / name
        shards = sorted(tdir.glob("*.parquet")) if tdir.is_dir() else []
        if not shards:
            errors.append(f"Missing parquet shards for table {name}")
            table_reports[name] = {"shards": 0, "rows": 0, "bytes": 0, "valid": False}
            continue

        tbl_rows = 0
        tbl_bytes = 0
        tbl_ok = True
        for sp in shards:
            tbl_bytes += sp.stat().st_size
            pf = pq.ParquetFile(sp)
            if not pf.schema_arrow.equals(expected_schema, check_metadata=False):
                errors.append(f"Schema mismatch in {name}/{sp.name}")
                tbl_ok = False
                continue
            tbl_rows += pf.metadata.num_rows
            check_cols = list(NON_NULL_COLUMNS[name])
            for batch in pf.iter_batches(batch_size=65536, columns=check_cols):
                for col_name in check_cols:
                    arr = batch.column(col_name)
                    if arr.null_count > 0:
                        errors.append(f"Null values in required column {name}.{col_name} ({sp.name})")
                        tbl_ok = False
                    if pa.types.is_string(arr.type) and pc.any(pc.equal(arr, "")).as_py():
                        errors.append(f"Empty string in key column {name}.{col_name} ({sp.name})")
                        tbl_ok = False
                if name == "predictions":
                    parts = set(batch.column("partition").to_pylist())
                    bad = parts - {"train", "valid", "test"}
                    if bad:
                        errors.append(f"Invalid prediction partitions {sorted(bad)} in {sp.name}")
                        tbl_ok = False

        table_reports[name] = {
            "shards": len(shards),
            "rows": tbl_rows,
            "bytes": tbl_bytes,
            "valid": tbl_ok,
        }

    return {
        "valid": len(errors) == 0,
        "errors": sorted(set(errors)),
        "tables": table_reports,
        "verified_at_utc": datetime.now(timezone.utc).isoformat(),
    }


def package_hf_dataset(
    *,
    course_dir: str | Path,
    parsed_dir: str | Path,
    predictions_dir: str | Path,
    output_dir: str | Path,
    max_rows_per_shard: dict[str, int] | None = None,
) -> dict[str, Any]:
    """Đóng gói và kiểm chuẩn đủ 6 bảng Parquet chuẩn Hugging Face vào output_dir."""
    course_root = Path(course_dir)
    parsed_root = Path(parsed_dir)
    pred_root = Path(predictions_dir)
    out_root = Path(output_dir).resolve()
    out_root.mkdir(parents=True, exist_ok=True)
    limits = {**DEFAULT_MAX_ROWS_PER_SHARD, **(max_rows_per_shard or {})}

    sources: dict[str, list[Path]] = {
        "papers": [course_root / "papers.parquet"] if (course_root / "papers.parquet").is_file() else sorted((course_root / "papers").glob("*.parquet")),
        "references": [course_root / "references.parquet"] if (course_root / "references.parquet").is_file() else sorted((course_root / "references").glob("*.parquet")),
        "elements": sorted((parsed_root / "elements").glob("*.parquet")),
        "hierarchy": sorted((parsed_root / "hierarchy").glob("*.parquet")),
        "bibtex": sorted((parsed_root / "bibtex").glob("*.parquet")),
        "predictions": sorted(pred_root.glob("*.parquet")) if pred_root.is_dir() else ([pred_root] if pred_root.is_file() else []),
    }

    for tbl, paths in sources.items():
        if not paths:
            raise FileNotFoundError(f"No source Parquet files found for table '{tbl}'")

    table_stats: dict[str, dict[str, Any]] = {}
    for tbl in ("papers", "references", "elements", "hierarchy", "bibtex", "predictions"):
        table_stats[tbl] = _write_sharded_table(
            sources[tbl],
            out_root / "data" / tbl,
            tbl,
            TABLE_SCHEMAS[tbl],
            limits[tbl],
        )

    card_text = build_dataset_card(table_stats)
    (out_root / "README.md").write_text(card_text, encoding="utf-8")

    validation = validate_hf_staging(out_root)
    if not validation["valid"]:
        raise RuntimeError(f"HF staging validation failed: {validation['errors']}")

    manifest = {
        "staging_dir": str(out_root),
        "total_bytes": sum(v["bytes"] for v in table_stats.values()),
        **validation,
    }
    (out_root / "hf_staging_manifest.json").write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    return manifest


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(
        description="Package all 6 M1-M3 Parquet tables into a Hugging Face staging directory.",
    )
    parser.add_argument("--course-dir", required=True, help="Directory holding papers.parquet and references.parquet")
    parser.add_argument("--parsed-dir", required=True, help="M2 parsed directory holding elements/, hierarchy/, bibtex/")
    parser.add_argument("--predictions-dir", required=True, help="M3 predictions Parquet file or directory")
    parser.add_argument("--output-dir", required=True, help="Destination Hugging Face staging directory")
    args = parser.parse_args(argv)

    manifest = package_hf_dataset(
        course_dir=args.course_dir,
        parsed_dir=args.parsed_dir,
        predictions_dir=args.predictions_dir,
        output_dir=args.output_dir,
    )
    print(
        f"[package_hf_dataset] valid={manifest['valid']} "
        f"total_mb={manifest['total_bytes'] / (1024 ** 2):.2f}",
        flush=True,
    )


if __name__ == "__main__":
    main()
