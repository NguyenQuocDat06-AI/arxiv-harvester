"""Tách bộ dữ liệu 6 bảng Hugging Face (25.000 bài) thành 5 bộ cá nhân (5.000 bài/thành viên) và hỗ trợ đẩy lên tài khoản HF riêng."""
from __future__ import annotations

import argparse
from collections import defaultdict
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import shutil
import sys
import tempfile
from typing import Any

import pyarrow as pa
import pyarrow.parquet as pq

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from src.matching.labeling import assign_member_id
from tools.package_hf_dataset import (
    DEFAULT_MAX_ROWS_PER_SHARD,
    TABLE_DESCRIPTIONS,
    TABLE_SCHEMAS,
    _cast_batch_to_schema,
    _fmt_int_vi,
    _fmt_mib_vi,
    hf_size_category,
    validate_hf_staging,
)
from tools.upload_hf_dataset import resolve_hf_token, upload_staging

TABLES_ORDER: tuple[str, ...] = (
    "papers",
    "references",
    "elements",
    "hierarchy",
    "bibtex",
    "predictions",
)

MEMBER_METADATA: dict[str, dict[str, str]] = {
    "24120237": {
        "name": "Nguyễn Đình Tuấn",
        "github": "tuan0306",
        "range": "2502.03235 đến 2502.08234",
        "default_repo": "<hf-username>/arxiv-harvester-24120237",
    },
    "24120282": {
        "name": "Nguyễn Quốc Đạt",
        "github": "NguyenQuocDat06-AI",
        "range": "2412.18848 đến 2501.02641",
        "default_repo": "nquocdat06/arxiv-harvester-24120282",
    },
    "24120438": {
        "name": "Trần Nguyên Tân",
        "github": "nguyentan10052006-cmyk",
        "range": "2407.12839 đến 2407.17838",
        "default_repo": "<hf-username>/arxiv-harvester-24120438",
    },
    "24120470": {
        "name": "Dương Phan Minh Trí",
        "github": "takryudor",
        "range": "2406.17938 đến 2407.02838",
        "default_repo": "<hf-username>/arxiv-harvester-24120470",
    },
    "24120474": {
        "name": "Trịnh Vỹ Triết",
        "github": "AIVIETNAM-AIO-Triet-Descartes",
        "range": "2406.12938 đến 2406.17937",
        "default_repo": "<hf-username>/arxiv-harvester-24120474",
    },
}


class _ShardedParquetSink:
    """Ghi luồng Parquet phân mảnh cho một (thành viên, bảng) với RAM thấp."""

    def __init__(self, dest_dir: Path, table_name: str, schema: pa.Schema, max_rows_per_shard: int) -> None:
        self.dest_dir = dest_dir
        self.table_name = table_name
        self.schema = schema
        self.max_rows_per_shard = max_rows_per_shard
        self.dest_dir.mkdir(parents=True, exist_ok=True)
        for old in self.dest_dir.glob("*.parquet"):
            old.unlink()
        self.shard_idx = 0
        self.rows_in_shard = 0
        self.total_rows = 0
        self.total_bytes = 0
        self.shard_files: list[str] = []
        self._writer: pq.ParquetWriter | None = None
        self._tmp_path: Path | None = None
        self._final_path: Path | None = None

    def _close_current(self) -> None:
        if self._writer is not None:
            self._writer.close()
            self._writer = None
            assert self._tmp_path is not None and self._final_path is not None
            os.replace(self._tmp_path, self._final_path)
            self.total_bytes += self._final_path.stat().st_size
            self.shard_files.append(self._final_path.name)
            self.shard_idx += 1
            self.rows_in_shard = 0

    def write_batch(self, batch: pa.RecordBatch) -> None:
        if batch.num_rows == 0:
            return
        offset = 0
        while offset < batch.num_rows:
            if self._writer is None:
                self._final_path = self.dest_dir / f"{self.table_name}-{self.shard_idx:05d}.parquet"
                self._tmp_path = self._final_path.with_suffix(".parquet.tmp")
                self._writer = pq.ParquetWriter(self._tmp_path, self.schema, compression="snappy")
            room = self.max_rows_per_shard - self.rows_in_shard
            take = min(room, batch.num_rows - offset)
            self._writer.write_batch(batch.slice(offset, take))
            self.rows_in_shard += take
            self.total_rows += take
            offset += take
            if self.rows_in_shard >= self.max_rows_per_shard:
                self._close_current()

    def finalize(self) -> dict[str, Any]:
        try:
            self._close_current()
        finally:
            if self._writer is not None:
                self._writer.close()
                self._writer = None
            if self._tmp_path is not None and self._tmp_path.exists():
                self._tmp_path.unlink(missing_ok=True)
        if not self.shard_files:
            final_path = self.dest_dir / f"{self.table_name}-00000.parquet"
            tmp_path = final_path.with_suffix(".parquet.tmp")
            pq.write_table(self.schema.empty_table(), tmp_path, compression="snappy")
            os.replace(tmp_path, final_path)
            self.total_bytes += final_path.stat().st_size
            self.shard_files.append(final_path.name)
        return {
            "shards": len(self.shard_files),
            "rows": self.total_rows,
            "bytes": self.total_bytes,
        }


def build_member_dataset_card(
    member_id: str,
    table_stats: dict[str, dict[str, Any]],
    *,
    repo_id_hint: str | None = None,
) -> str:
    """Sinh Dataset Card YAML tiếng Việt chuẩn 6 bảng cho từng thành viên."""
    meta = MEMBER_METADATA[member_id]
    repo_hint = repo_id_hint or meta["default_repo"]
    yaml_configs = "\n".join(
        f"- config_name: {name}\n  data_files:\n  - split: train\n    path: data/{name}/*.parquet"
        for name in TABLES_ORDER
    )
    rows_md = "\n".join(
        f"| `{name}` | `data/{name}/*.parquet` | {st['shards']} | {_fmt_int_vi(st['rows'])} | {_fmt_mib_vi(st['bytes'])} | {TABLE_DESCRIPTIONS[name]} |"
        for name, st in table_stats.items()
    )
    total_rows = sum(st["rows"] for st in table_stats.values())
    total_shards = sum(st["shards"] for st in table_stats.values())
    total_mib = _fmt_mib_vi(sum(st["bytes"] for st in table_stats.values()))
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

# Bộ dữ liệu arXiv Harvester của sinh viên {meta['name']} ({member_id})

Đây là phần dữ liệu cá nhân thuộc dải bài báo được phân công cho sinh viên {meta['name']} (MSSV {member_id}) trong đồ án môn Nhập môn Khoa học Dữ liệu tại Khoa Công nghệ Thông tin, Trường Đại học Khoa học Tự nhiên, ĐHQG-HCM. Bộ dữ liệu bao gồm {_fmt_int_vi(table_stats['papers']['rows'])} bài báo trên arXiv thuộc dải mã từ {meta['range']}, lưu đầy đủ đầu ra của cả ba giai đoạn thu thập dữ liệu (Milestone 1), phân tích cấu trúc LaTeX/BibTeX có khử trùng (Milestone 2) và khớp tài liệu tham khảo (Milestone 3).

Thông tin liên kết:
- Sinh viên thực hiện: {meta['name']} (MSSV {member_id}, GitHub: [@{meta['github']}](https://github.com/{meta['github']}))
- Dải mã bài báo phụ trách: từ {meta['range']} ({_fmt_int_vi(table_stats['papers']['rows'])} bài báo)
- Mã nguồn dự án: https://github.com/NguyenQuocDat06-AI/arxiv-harvester
- Báo cáo phân tích Milestone 1 và Milestone 2 (Jupyter Book): https://nguyenquocdat06-ai.github.io/arxiv-harvester-book/
- Bộ dữ liệu gộp của cả nhóm (25.000 bài báo): https://huggingface.co/datasets/nquocdat06/arxiv-harvester-data

## Cấu trúc 6 bảng dữ liệu Parquet

Phần dữ liệu cá nhân gồm tổng cộng {_fmt_int_vi(total_rows)} dòng chia thành {total_shards} tệp Parquet nén Snappy (tổng dung lượng {total_mib}):

| Tên bảng | Đường dẫn tệp | Số phân mảnh | Số dòng | Dung lượng | Khóa chính và nội dung |
|---|---|---:|---:|---:|---|
{rows_md}

## Định dạng nhãn và quy ước `|Q|`

- Dữ liệu `predictions` lọc đúng dải `arxiv_id` phụ trách của sinh viên từ bộ chia toàn nhóm `train`/`valid`/`test` (theo giải đáp thắc mắc Milestone 3, STT 9).
- Chỉ số `MRR@5` chính tính trên các mục có `groundtruth_arxiv_id` hợp lệ (`|Q|`, theo giải đáp thắc mắc Milestone 3, STT 4), trong khi các mục ngoài arXiv giữ nguyên với giá trị `null` và báo cáo kèm tỷ lệ quy đổi toàn bảng.

## Cách tải dữ liệu trong Python

Sử dụng thư viện `datasets` để tải từng bảng theo tham số `name`:

```python
from datasets import load_dataset

papers = load_dataset("{repo_hint}", name="papers", split="train")
references = load_dataset("{repo_hint}", name="references", split="train")
predictions = load_dataset("{repo_hint}", name="predictions", split="train")
```
"""


def build_slices_hub_readme(
    member_manifests: dict[str, dict[str, Any]],
    *,
    slices_repo_id: str,
) -> str:
    """Sinh README.md gốc cho repo chia sẻ 5 thư mục thành viên trên Hugging Face."""
    yaml_configs_lines: list[str] = []
    for mid in sorted(member_manifests):
        for tbl in TABLES_ORDER:
            yaml_configs_lines.append(
                f"- config_name: m{mid}_{tbl}\n  data_files:\n  - split: train\n    path: {mid}/data/{tbl}/*.parquet"
            )
    yaml_configs = "\n".join(yaml_configs_lines)

    summary_rows: list[str] = []
    for mid in sorted(member_manifests):
        meta = MEMBER_METADATA[mid]
        m = member_manifests[mid]
        t = m["tables"]
        total_mib = _fmt_mib_vi(m["total_bytes"])
        folder_url = f"https://huggingface.co/datasets/{slices_repo_id}/tree/main/{mid}"
        summary_rows.append(
            f"| `{mid}` | {meta['name']} | `{meta['range']}` | {_fmt_int_vi(t['papers']['rows'])} | "
            f"{_fmt_int_vi(t['references']['rows'])} | {_fmt_int_vi(t['elements']['rows'])} | {_fmt_int_vi(t['hierarchy']['rows'])} | "
            f"{_fmt_int_vi(t['bibtex']['rows'])} | {_fmt_int_vi(t['predictions']['rows'])} | {total_mib} | [Mở thư mục `{mid}/`]({folder_url}) |"
        )
    table_md = "\n".join(summary_rows)

    total_all_rows = sum(sum(t["rows"] for t in m["tables"].values()) for m in member_manifests.values())
    size_tag = hf_size_category(total_all_rows)
    return f"""---
configs:
{yaml_configs}
license: cc-by-4.0
tags:
- arxiv
- scientific-publications
- latex
- bibtex
- reference-matching
size_categories:
- {size_tag}
---

# arXiv Harvester: 5 gói dữ liệu tách riêng theo thành viên (5.000 bài mỗi thành viên)

Kho trung gian chứa sẵn **5 thư mục độc lập** (`24120237/`, `24120282/`, `24120438/`, `24120470/`, `24120474/`). Mỗi thư mục là một bộ dữ liệu Hugging Face **6 bảng Parquet hoàn chỉnh đã kiểm chuẩn** (gồm `README.md` kèm cấu hình YAML và `data/{{papers,references,elements,hierarchy,bibtex,predictions}}/*.parquet`) để từng thành viên tải về và đẩy lên tài khoản Hugging Face cá nhân nộp bài trên Moodle.

| MSSV | Thành viên | Dải mã arXiv | `papers` | `references` | `elements` | `hierarchy` | `bibtex` | `predictions` | Dung lượng | Liên kết tải trực tiếp |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---|
{table_md}

## Cách đẩy lên tài khoản Hugging Face cá nhân (chọn 1 trong 2 cách)

### Cách 1: Chạy một lệnh tự động (khuyến nghị)

```bash
git clone https://github.com/NguyenQuocDat06-AI/arxiv-harvester.git
cd arxiv-harvester
pip install huggingface_hub pyarrow

# Thay <MSSV>, <hf_username> và <hf_write_token> bằng thông tin cá nhân của bạn:
HF_TOKEN=<hf_write_token> python tools/split_hf_by_member.py publish-member \\
  --member-id <MSSV> \\
  --repo-id <hf_username>/arxiv-harvester-<MSSV>
```

### Cách 2: Chạy trực tiếp trên Google Colab (không cần cài đặt trên máy cá nhân)

Mở một tệp sổ tay Google Colab mới và chạy một ô lệnh sau (thay `MSSV`, `HF_USER`, `HF_TOKEN`):

```python
!pip -q install huggingface_hub
from huggingface_hub import HfApi, snapshot_download

MSSV = "24120237"                       # Đổi thành MSSV của bạn
HF_USER = "your-hf-username"            # Đổi thành tên tài khoản Hugging Face của bạn
HF_TOKEN = "hf_xxxxxxxxx"               # Mã token cá nhân có quyền ghi (Write)

local_dir = snapshot_download(
    repo_id="{slices_repo_id}",
    repo_type="dataset",
    allow_patterns=f"{{MSSV}}/**",
)
repo_id = f"{{HF_USER}}/arxiv-harvester-{{MSSV}}"
api = HfApi(token=HF_TOKEN)
api.create_repo(repo_id=repo_id, repo_type="dataset", private=False, exist_ok=True)
api.upload_folder(
    repo_id=repo_id,
    repo_type="dataset",
    folder_path=f"{{local_dir}}/{{MSSV}}",
    allow_patterns=["README.md", "data/**/*.parquet"],
    commit_message=f"Upload personal 6-table dataset for {{MSSV}}",
)
print("Hoàn tất:", f"https://huggingface.co/datasets/{{repo_id}}")
```
"""


def split_dataset_by_member(
    *,
    source_dir: str | Path,
    output_dir: str | Path,
    slices_repo_id: str = "nquocdat06/arxiv-harvester-member-slices",
    max_rows_per_shard: dict[str, int] | None = None,
) -> dict[str, Any]:
    """Tách luồng 6 bảng Parquet từ source_dir/data/ sang 5 thư mục output_dir/<member_id>/."""
    src_root = Path(source_dir).resolve()
    out_root = Path(output_dir).resolve()
    out_root.mkdir(parents=True, exist_ok=True)
    limits = {**DEFAULT_MAX_ROWS_PER_SHARD, **(max_rows_per_shard or {})}
    member_ids = sorted(MEMBER_METADATA.keys())

    # Chuẩn bị thống kê nguồn và kết quả theo thành viên
    source_totals: dict[str, int] = {}
    member_table_stats: dict[str, dict[str, dict[str, Any]]] = {mid: {} for mid in member_ids}

    for tbl in TABLES_ORDER:
        tdir = src_root / "data" / tbl
        shards = sorted(tdir.glob("*.parquet"))
        if not shards:
            raise FileNotFoundError(f"Không tìm thấy Parquet shard cho bảng '{tbl}' tại {tdir}")

        schema = TABLE_SCHEMAS[tbl]
        sinks = {
            mid: _ShardedParquetSink(out_root / mid / "data" / tbl, tbl, schema, limits[tbl])
            for mid in member_ids
        }

        src_rows = 0
        for sp in shards:
            pf = pq.ParquetFile(sp)
            for batch in pf.iter_batches(batch_size=65536):
                if batch.num_rows == 0:
                    continue
                casted = _cast_batch_to_schema(batch, schema)
                src_rows += casted.num_rows
                aids = casted.column("arxiv_id").to_pylist()
                idx_by_member: dict[str, list[int]] = defaultdict(list)
                for i, aid in enumerate(aids):
                    idx_by_member[assign_member_id(aid)].append(i)
                for mid, idxs in idx_by_member.items():
                    if mid not in sinks:
                        raise ValueError(f"Unexpected member_id '{mid}' while splitting {tbl}/{sp.name}")
                    if len(idxs) == casted.num_rows:
                        sub = casted
                    else:
                        sub = casted.take(pa.array(idxs, type=pa.int32()))
                    sinks[mid].write_batch(sub)

        source_totals[tbl] = src_rows
        split_sum = 0
        for mid in member_ids:
            st = sinks[mid].finalize()
            member_table_stats[mid][tbl] = st
            split_sum += st["rows"]

        if split_sum != src_rows:
            raise RuntimeError(
                f"Conservation check failed on table '{tbl}': source={src_rows} != sum(members)={split_sum}"
            )
        print(
            f"[split_hf_by_member] {tbl:12s}: {src_rows:>10,} rows split cleanly across 5 members",
            flush=True,
        )

    # Ghi README.md chuẩn 6 bảng và chạy validate_hf_staging cho từng thành viên
    member_manifests: dict[str, dict[str, Any]] = {}
    for mid in member_ids:
        mdir = out_root / mid
        card = build_member_dataset_card(mid, member_table_stats[mid])
        (mdir / "README.md").write_text(card, encoding="utf-8")

        report = validate_hf_staging(mdir)
        if not report["valid"]:
            raise RuntimeError(f"Validation failed for member {mid}: {report['errors']}")

        # Kiểm tra bổ sung: không lẫn arxiv_id của thành viên khác trong bất kỳ bảng nào
        for tbl in TABLES_ORDER:
            for sp in sorted((mdir / "data" / tbl).glob("*.parquet")):
                pf = pq.ParquetFile(sp)
                for batch in pf.iter_batches(batch_size=65536, columns=["arxiv_id"]):
                    bad = {aid for aid in batch.column("arxiv_id").to_pylist() if assign_member_id(aid) != mid}
                    if bad:
                        raise RuntimeError(f"Cross-member leak in {mid}/{tbl}/{sp.name}: {sorted(bad)[:3]}")

        member_manifests[mid] = {
            "member_id": mid,
            "name": MEMBER_METADATA[mid]["name"],
            "range": MEMBER_METADATA[mid]["range"],
            "total_bytes": sum(v["bytes"] for v in member_table_stats[mid].values()),
            **report,
        }
        print(
            f"[split_hf_by_member] Verified {mid} ({MEMBER_METADATA[mid]['name']}): "
            f"papers={member_table_stats[mid]['papers']['rows']:,}, "
            f"predictions={member_table_stats[mid]['predictions']['rows']:,}, "
            f"size={member_manifests[mid]['total_bytes'] / (1024 ** 2):.2f} MiB, valid=True",
            flush=True,
        )

    # Sinh README.md gốc cho repo chia sẻ 5 thư mục
    hub_readme = build_slices_hub_readme(member_manifests, slices_repo_id=slices_repo_id)
    (out_root / "README.md").write_text(hub_readme, encoding="utf-8")

    summary = {
        "generated_at_utc": datetime.now(timezone.utc).isoformat(),
        "source_totals": source_totals,
        "slices_repo_id": slices_repo_id,
        "members": member_manifests,
    }
    (out_root / "member_split_manifest.json").write_text(
        json.dumps(summary, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    return summary


def publish_member_from_slices(
    *,
    member_id: str,
    repo_id: str,
    slices_repo_id: str = "nquocdat06/arxiv-harvester-member-slices",
    local_member_dir: str | Path | None = None,
    token: str | None = None,
    private: bool = False,
) -> dict[str, Any]:
    """Tải thư mục tách sẵn của 1 thành viên (hoặc dùng thư mục cục bộ) và đẩy lên tài khoản HF cá nhân."""
    if member_id not in MEMBER_METADATA:
        raise ValueError(f"MSSV không hợp lệ: {member_id}. Chọn 1 trong {sorted(MEMBER_METADATA)}")

    resolved_token = resolve_hf_token(token)
    if not resolved_token:
        raise RuntimeError("Thiếu HF_TOKEN/HF_KEY có quyền Write của tài khoản Hugging Face cá nhân.")

    cleanup_dir: Path | None = None
    try:
        if local_member_dir is not None:
            staging = Path(local_member_dir).resolve()
        else:
            from huggingface_hub import snapshot_download

            tmp_base = Path(tempfile.mkdtemp(prefix=f"hf_member_{member_id}_"))
            cleanup_dir = tmp_base
            downloaded = snapshot_download(
                repo_id=slices_repo_id,
                repo_type="dataset",
                allow_patterns=[f"{member_id}/README.md", f"{member_id}/data/**/*.parquet"],
                local_dir=str(tmp_base),
            )
            staging = Path(downloaded) / member_id

        # Cập nhật ví dụ repo_id trong README.md khớp chính xác repo cá nhân đích
        readme_path = staging / "README.md"
        if readme_path.is_file():
            text = readme_path.read_text(encoding="utf-8")
            placeholder = MEMBER_METADATA[member_id]["default_repo"]
            if placeholder != repo_id and placeholder in text:
                readme_path.write_text(text.replace(placeholder, repo_id), encoding="utf-8")

        return upload_staging(
            staging_dir=staging,
            repo_id=repo_id,
            token=resolved_token,
            private=private,
            clean_legacy=False,
            dry_run=False,
        )
    finally:
        if cleanup_dir is not None and cleanup_dir.exists():
            shutil.rmtree(cleanup_dir, ignore_errors=True)


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(
        description="Tách bộ dữ liệu 6 bảng HF theo 5 thành viên và hỗ trợ upload lên tài khoản HF cá nhân.",
    )
    sub = parser.add_subparsers(dest="command", required=True)

    p_split = sub.add_parser("split", help="Tách bộ 25.000 bài thành 5 thư mục độc lập 5.000 bài/thành viên.")
    p_split.add_argument("--source-dir", default=None, help="Thư mục local chứa data/{6 bảng}/*.parquet")
    p_split.add_argument(
        "--source-repo",
        default="nquocdat06/arxiv-harvester-data",
        help="HF dataset repo nguồn (dùng khi không truyền --source-dir)",
    )
    p_split.add_argument("--output-dir", required=True, help="Thư mục đích chứa 5 thư mục <MSSV>/")
    p_split.add_argument(
        "--slices-repo-id",
        default="nquocdat06/arxiv-harvester-member-slices",
        help="HF repo chia sẻ 5 thư mục để ghi vào hướng dẫn README",
    )
    p_split.add_argument("--token", default=None, help="HF token (tùy chọn để tải nguồn nhanh hơn)")

    p_pub = sub.add_parser("publish-member", help="Đẩy gói 5.000 bài của 1 thành viên lên tài khoản HF cá nhân.")
    p_pub.add_argument("--member-id", required=True, choices=sorted(MEMBER_METADATA), help="MSSV của thành viên")
    p_pub.add_argument("--repo-id", required=True, help="Repo HF cá nhân đích (vd: <username>/arxiv-harvester-24120237)")
    p_pub.add_argument(
        "--slices-repo-id",
        default="nquocdat06/arxiv-harvester-member-slices",
        help="HF repo chứa sẵn 5 thư mục thành viên",
    )
    p_pub.add_argument("--local-dir", default=None, help="Đường dẫn thư mục <MSSV> cục bộ (nếu đã tách sẵn)")
    p_pub.add_argument("--token", default=None, help="HF write token cá nhân (hoặc đặt biến môi trường HF_TOKEN)")
    p_pub.add_argument("--private", action="store_true", help="Tạo repo ở chế độ private (mặc định: public)")

    args = parser.parse_args(argv)

    if args.command == "split":
        tmp_dl: Path | None = None
        try:
            if args.source_dir:
                src_dir = Path(args.source_dir)
            else:
                from huggingface_hub import snapshot_download

                resolved_token = resolve_hf_token(args.token)
                tmp_dl = Path(tempfile.mkdtemp(prefix="hf_full_source_"))
                print(f"[split_hf_by_member] Downloading {args.source_repo} -> {tmp_dl} ...", flush=True)
                snapshot_download(
                    repo_id=args.source_repo,
                    repo_type="dataset",
                    allow_patterns=["data/**/*.parquet"],
                    local_dir=str(tmp_dl),
                    token=resolved_token,
                    max_workers=8,
                )
                src_dir = tmp_dl
            split_dataset_by_member(
                source_dir=src_dir,
                output_dir=args.output_dir,
                slices_repo_id=args.slices_repo_id,
            )
        finally:
            if tmp_dl is not None and tmp_dl.exists():
                shutil.rmtree(tmp_dl, ignore_errors=True)
    elif args.command == "publish-member":
        publish_member_from_slices(
            member_id=args.member_id,
            repo_id=args.repo_id,
            slices_repo_id=args.slices_repo_id,
            local_member_dir=args.local_dir,
            token=args.token,
            private=args.private,
        )


if __name__ == "__main__":
    main()
