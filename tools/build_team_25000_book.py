"""Sinh báo cáo Jupyter Book học thuật tối giản cho 25.000 bài báo (Milestone 1 & Milestone 2)."""
from __future__ import annotations

import argparse
from collections import Counter, defaultdict
from concurrent.futures import ProcessPoolExecutor
import hashlib
import json
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
from textwrap import dedent

import nbformat
import pyarrow.compute as pc
import pyarrow.parquet as pq

SOURCE_REPO = "https://github.com/NguyenQuocDat06-AI/arxiv-harvester"
BOOK_REPO = "https://github.com/NguyenQuocDat06-AI/arxiv-harvester-book"
BOOK_URL = "https://nguyenquocdat06-ai.github.io/arxiv-harvester-book/"
HF_REPO = "https://huggingface.co/datasets/nquocdat06/arxiv-harvester-data"
QA_URL = "https://docs.google.com/spreadsheets/d/11UDWf52DitCDrV386WkYK0ZySqTGQSCRnEwQ37u9uyQ/edit"
ROOT_STMT = "https://hcmus-cs-ta.github.io/lab-book/intro-ds/statement/"
M1_STMT = "https://hcmus-cs-ta.github.io/lab-book/intro-ds/statement/crawling/"
M2_STMT = "https://hcmus-cs-ta.github.io/lab-book/intro-ds/statement/parsing/"
M3_STMT = "https://hcmus-cs-ta.github.io/lab-book/intro-ds/statement/matching/"

MEMBERS_META = [
    ("24120282", "DAT", "Nguyễn Quốc Đạt", "2412.18848 - 2501.02641"),
    ("24120237", "TUAN", "Nguyễn Đình Tuấn", "2502.03235 - 2502.08234"),
    ("24120438", "TAN", "Trần Nguyên Tân", "2407.12839 - 2407.17838"),
    ("24120470", "TRI", "Dương Phan Minh Trí", "2406.17938 - 2407.02838"),
    ("24120474", "TRIET", "Trịnh Vỹ Triết", "2406.12938 - 2406.17937"),
]

_MD_CODE_TOKEN_RE = re.compile(r"(`{3,}[\s\S]*?`{3,}|`+[^`\n]+?`+)")

_BIB_PARSE_ERR_SUFFIXES = (
    "Unclosed BibTeX quote",
    "Unclosed BibTeX entry",
    "BibTeX entry lacks key/fields",
    "Unsupported/malformed BibTeX field",
    "Expected balanced group",
    "Unclosed TeX group",
)


def vn_int(n: int | float) -> str:
    return f"{int(round(float(n))):,}".replace(",", ".")


def vn_float(x: float | int, digits: int = 2) -> str:
    return f"{float(x):,.{digits}f}".replace(",", "_").replace(".", ",").replace("_", ".")


COMMON_CELL = r"""
import html
from pathlib import Path
import json
import numpy as np
import pandas as pd
import matplotlib.pyplot as plt
from matplotlib.patches import FancyArrowPatch, Rectangle
from matplotlib.ticker import FuncFormatter
from IPython.display import display, Markdown, HTML

data = json.loads((Path.cwd().parent / "report_summary.json").read_text(encoding="utf-8"))
scope, m1, m2, bench = data["scope"], data["m1"], data["m2"], data["m2_benchmark"]

# Bảng màu học thuật tối giản: 1 tông xanh đậm chủ đạo kết hợp thang xám điềm đạm
BOOK_PALETTE = {
    "navy": "#1B365D",
    "steel": "#3B6E8C",
    "slate": "#64748B",
    "muted": "#94A3B8",
    "light": "#CBD5E1",
    "accent": "#2C5282",
    "grid": "#CBD5E1",
}
MEMBER_STYLES = {
    "DAT": ("#1B365D", "-"),
    "TUAN": ("#3B6E8C", "--"),
    "TAN": ("#4A5568", "-."),
    "TRI": ("#64748B", ":"),
    "TRIET": ("#94A3B8", "-"),
}

plt.rcParams.update({
    "font.family": "sans-serif",
    "font.sans-serif": ["Liberation Sans", "DejaVu Sans", "Arial"],
    "figure.figsize": (9.6, 4.0),
    "figure.dpi": 170,
    "savefig.dpi": 170,
    "savefig.bbox": "tight",
    "figure.facecolor": "#FFFFFF",
    "axes.facecolor": "#FFFFFF",
    "axes.spines.top": False,
    "axes.spines.right": False,
    "axes.edgecolor": "#94A3B8",
    "axes.linewidth": 0.85,
    "axes.titlesize": 10.5,
    "axes.titleweight": "bold",
    "axes.titlecolor": "#1B365D",
    "axes.labelsize": 9.2,
    "axes.labelcolor": "#1E293B",
    "xtick.labelsize": 8.6,
    "ytick.labelsize": 8.6,
    "xtick.color": "#334155",
    "ytick.color": "#334155",
    "grid.color": "#CBD5E1",
    "grid.linestyle": ":",
    "grid.alpha": 0.50,
})


def fmt_int(x) -> str:
    if x is None or pd.isna(x):
        return "-"
    return f"{int(round(float(x))):,}".replace(",", ".")


def fmt_num(x, digits: int = 2) -> str:
    if x is None or pd.isna(x):
        return "-"
    return f"{float(x):,.{digits}f}".replace(",", "X").replace(".", ",").replace("X", ".")


def fmt_pct(x, digits: int = 2, scale100: bool = False) -> str:
    if x is None or pd.isna(x):
        return "-"
    val = float(x) * (100.0 if scale100 else 1.0)
    return f"{val:.{digits}f}%".replace(".", ",")


def style_table(
    df: pd.DataFrame,
    caption: str | None = None,
    precision: int = 2,
    int_cols: list[str] | None = None,
    pct_cols: list[str] | None = None,
    pct_scale100: bool = False,
    col_formats: dict[str, object] | None = None,
    **_unused,
):
    # Bảng học thuật kiểu booktabs tối giản: không thanh màu nền, không nút sắp xếp, an toàn HTML 100%.
    out = df.copy()
    int_set = set(int_cols or [])
    pct_set = set(pct_cols or [])
    custom_fmt = dict(col_formats or {})

    num_cols: set[str] = set()
    for c in out.columns:
        if c in int_set or c in pct_set or pd.api.types.is_numeric_dtype(out[c]):
            num_cols.add(c)

    parts = ['<div class="ah-table-scroll"><table class="dataframe ah-clean-table">']
    if caption:
        parts.append(f"<caption>{html.escape(str(caption))}</caption>")

    parts.append("<thead><tr>")
    for col in out.columns:
        cls = ' class="num-col"' if col in num_cols else ""
        parts.append(f"<th{cls}>{html.escape(str(col))}</th>")
    parts.append("</tr></thead><tbody>")

    for _, row in out.iterrows():
        parts.append("<tr>")
        for col in out.columns:
            val = row[col]
            if col in custom_fmt:
                txt = custom_fmt[col](val)
            elif isinstance(val, (list, tuple)):
                txt = ", ".join(str(x) for x in val) if val else "-"
            elif val is None or (not isinstance(val, (str, bytes)) and pd.isna(val)):
                txt = "-"
            elif col in int_set or pd.api.types.is_integer_dtype(out[col]):
                txt = fmt_int(val)
            elif col in pct_set:
                txt = fmt_pct(val, precision, pct_scale100)
            elif pd.api.types.is_float_dtype(out[col]):
                txt = fmt_num(val, precision)
            else:
                txt = str(val)
            cls = ' class="num-col"' if col in num_cols else ""
            esc = html.escape(str(txt))
            if not cls and str(txt).startswith(("http://", "https://", "10.")):
                esc = f'<span class="ah-breakable">{esc}</span>'
            parts.append(f"<td{cls}>{esc}</td>")
        parts.append("</tr>")

    parts.append("</tbody></table></div>")
    return HTML("".join(parts))


def draw_pipeline_diagram(title: str, stages: list[tuple[str, str]]) -> None:
    # Sơ đồ khối quy trình tối giản chuẩn báo cáo khoa học.
    fig, ax = plt.subplots(figsize=(10.0, 2.05))
    ax.set_xlim(0, 10.0)
    ax.set_ylim(0, 2.05)
    ax.axis("off")
    n = len(stages)
    bw = 2.22
    gap = (9.70 - n * bw) / max(n - 1, 1)
    for idx, (st_title, st_desc) in enumerate(stages):
        x0 = 0.15 + idx * (bw + gap)
        ax.add_patch(Rectangle((x0, 0.18), bw, 1.56, facecolor="#FFFFFF", edgecolor="#CBD5E1", linewidth=1.0))
        ax.add_patch(Rectangle((x0, 1.32), bw, 0.42, facecolor="#EDF2F7", edgecolor="#CBD5E1", linewidth=0.8))
        ax.add_patch(Rectangle((x0, 1.32), 0.06, 0.42, facecolor="#1B365D", edgecolor="none"))
        ax.text(x0 + bw / 2 + 0.02, 1.53, st_title, ha="center", va="center", color="#1B365D", fontsize=8.8, fontweight="bold")
        ax.text(x0 + bw / 2, 0.74, st_desc, ha="center", va="center", color="#334155", fontsize=8.0, linespacing=1.35)
        if idx < n - 1:
            ax.add_patch(FancyArrowPatch(
                (x0 + bw + 0.04, 0.96),
                (x0 + bw + gap - 0.04, 0.96),
                arrowstyle="-|>,head_length=5,head_width=3.2",
                color="#64748B",
                lw=1.1,
            ))
    ax.set_title(title, pad=4, fontsize=10.0, fontweight="bold", color="#1B365D")
    plt.tight_layout()
    plt.show()
""".strip()


def md(text: str):
    """Bảo vệ 100% inline code `...` và fenced code ```...``` trước khi chuẩn hóa ký hiệu toán."""
    cleaned = dedent(text).strip()
    parts = _MD_CODE_TOKEN_RE.split(cleaned)
    for idx in range(0, len(parts), 2):
        parts[idx] = (
            parts[idx]
            .replace(r"\[", "\n$$\n")
            .replace(r"\]", "\n$$\n")
            .replace(r"\(", "$")
            .replace(r"\)", "$")
        )
    return nbformat.v4.new_markdown_cell("".join(parts))


def plot_cell(text: str):
    """Ô thực thi bảng/biểu đồ ẩn mã nguồn hoàn toàn để trang báo cáo sạch sẽ, không rối mắt."""
    return nbformat.v4.new_code_cell(dedent(text).strip(), metadata={"tags": ["remove-input"]})


def demo_code(text: str):
    """Ô mã nguồn minh họa thuật toán có thể bấm mở để kiểm chứng trực tiếp."""
    return nbformat.v4.new_code_cell(dedent(text).strip(), metadata={"tags": ["hide-input"]})


def ref_cell(stage: str, files: tuple[str, ...]):
    lines: list[str] = []
    if "M1" in stage:
        lines.append(f"- [Đặc tả chính thức Milestone 1: Thu thập dữ liệu]({M1_STMT}).")
    if "M2" in stage:
        lines.append(f"- [Đặc tả chính thức Milestone 2: Phân tích cấu trúc phân cấp và chuẩn hóa]({M2_STMT}).")
    lines.extend([
        "- [Tài liệu hướng dẫn arXiv API](https://info.arxiv.org/help/api/user-manual.html), [Điều khoản sử dụng arXiv API](https://info.arxiv.org/help/api/tou.html) và [chuyển đổi cổng OAI-PMH (`oaipmh.arxiv.org`)](https://info.arxiv.org/help/oa/index.html).",
        "- [Tài liệu Semantic Scholar Academic Graph API](https://api.semanticscholar.org/api-docs/graph).",
        *[f"- Mã nguồn triển khai: [`{f}`]({SOURCE_REPO}/blob/main/{f})." for f in files],
    ])
    return md("## Tài liệu và mã nguồn đối chiếu\n\n" + "\n".join(lines))


# ==================== TRÍCH XUẤT & SANITIZE DỮ LIỆU TỔNG HỢP ====================

def _sanitize_m2_diagnostic(msg: str) -> str:
    if msg.startswith("duplicate citation key in inline bibliography:"):
        return "duplicate citation key in inline bibliography: (khóa trích dẫn)"
    if msg.startswith("duplicate citation key in bibliography:"):
        return "duplicate citation key in bibliography: (khóa trích dẫn)"
    if msg.startswith("dynamic/unsupported include in "):
        return "dynamic/unsupported include in (tệp .tex)"
    if msg.startswith("missing include: "):
        return "missing include: (đường dẫn tương đối)"
    if msg.startswith("include escapes version directory:"):
        return "include escapes version directory: (đường dẫn)"
    if msg.startswith("include cycle:"):
        return "include cycle: (chu trình tệp)"
    if msg.startswith("missing/unsafe bibliography:"):
        return "missing/unsafe bibliography: (tệp .bib)"
    if msg.startswith("unsafe bibliography:"):
        return "unsafe bibliography: (tệp .bib)"
    if msg.startswith("unreadable compiled bibliography "):
        _, _, reason = msg.partition(": ")
        return f"unreadable compiled bibliography (tệp .bbl): {reason}" if reason else "unreadable compiled bibliography (tệp .bbl)"
    if msg.startswith("unsupported/empty compiled bibliography:"):
        return "unsupported/empty compiled bibliography: (tệp .bbl); original retained"
    if msg.startswith("Expected one compilation root"):
        return "Expected one compilation root (0 or >1 candidates)"
    if msg.startswith("unmatched end environment:"):
        return "unmatched end environment: (môi trường)"
    if msg.startswith("unmatched layout environment:"):
        return "unmatched layout environment: (môi trường)"
    if msg.startswith("unclosed environments:"):
        return "unclosed environments: (danh sách môi trường)"
    if msg.startswith("unclosed layout environments:"):
        return "unclosed layout environments: (danh sách môi trường)"
    if "Ambiguous duplicate citation key " in msg:
        return "Publication pipeline failed: Ambiguous duplicate citation key (khóa trích dẫn) inside version"
    if "Unclosed declared math wrapper:" in msg:
        return "Unclosed declared math wrapper: (lệnh toán)"
    if "Unclosed environment " in msg:
        return "Unclosed environment (môi trường)"
    for suf in _BIB_PARSE_ERR_SUFFIXES:
        if msg.endswith(": " + suf):
            return f"(tệp .bib): {suf}"
    return msg


def _scan_elements_shard(path_str: str) -> dict[str, int]:
    tbl = pq.ParquetFile(path_str).read(columns=["kind"])
    out: Counter[str] = Counter()
    for chunk in tbl["kind"].chunks:
        vc = pc.value_counts(chunk)
        for k, c in zip(vc.field("values").cast("string").to_pylist(), vc.field("counts").to_pylist()):
            if k is not None:
                out[k] += int(c)
    return dict(out)


def _scan_bibtex_shard(path_str: str) -> tuple[int, dict[str, int], dict[str, int]]:
    tbl = pq.ParquetFile(path_str).read(
        columns=["entry_type", "title", "authors", "year", "doi", "journal", "url"]
    )
    n = tbl.num_rows
    et: Counter[str] = Counter()
    for chunk in tbl["entry_type"].chunks:
        vc = pc.value_counts(chunk)
        for k, c in zip(vc.field("values").cast("string").to_pylist(), vc.field("counts").to_pylist()):
            if k is not None:
                et[k] += int(c)
    nn = {col: int(n - tbl[col].null_count) for col in ("title", "year", "doi", "journal", "url")}
    lens = pc.list_value_length(tbl["authors"])
    nn["authors"] = int(pc.sum(pc.greater(pc.fill_null(lens, 0), 0)).as_py())
    return n, dict(et), nn


def _load_m2_parquet_profiles(workspace: Path) -> dict:
    hf_dir = workspace.parent / "hf_member_datasets"
    split_mf = hf_dir / "member_split_manifest.json"
    if not split_mf.is_file():
        return {}
    digest = hashlib.sha256(split_mf.read_bytes()).hexdigest()[:12]
    cache_path = Path(tempfile.gettempdir()) / f"arxiv_m2_pq_profile_{digest}.json"
    if cache_path.is_file():
        return json.loads(cache_path.read_text(encoding="utf-8"))

    el_files = [str(p) for p in sorted(hf_dir.glob("2412*/data/elements/*.parquet"))]
    bi_files = [str(p) for p in sorted(hf_dir.glob("2412*/data/bibtex/*.parquet"))]
    kind_counts: Counter[str] = Counter()
    etype_counts: Counter[str] = Counter()
    bib_nonnull: Counter[str] = Counter()
    bib_total = 0
    with ProcessPoolExecutor(max_workers=4) as pool:
        el_futs = [pool.submit(_scan_elements_shard, p) for p in el_files]
        bi_futs = [pool.submit(_scan_bibtex_shard, p) for p in bi_files]
        for fut in el_futs:
            kind_counts.update(fut.result())
        for fut in bi_futs:
            n, et, nn = fut.result()
            bib_total += n
            etype_counts.update(et)
            bib_nonnull.update(nn)

    result = {
        "element_kind_counts": dict(kind_counts.most_common()),
        "bibtex_profile": {
            "total_rows": bib_total,
            "entry_types_top": dict(etype_counts.most_common(10)),
            "entry_types_other": sum(c for _, c in etype_counts.most_common()[10:]),
            "field_nonnull_counts": dict(bib_nonnull),
            "field_nonnull_rates": {k: round(bib_nonnull[k] / bib_total, 6) for k in bib_nonnull} if bib_total else {},
        },
    }
    cache_path.write_text(json.dumps(result, ensure_ascii=False), encoding="utf-8")
    return result


def build_report_summary(workspace: Path) -> dict:
    team_dir = workspace / "team_25000"
    agg = json.loads((team_dir / "book_aggregates_25000.json").read_text(encoding="utf-8"))
    cs = json.loads((team_dir / "consolidation_summary.json").read_text(encoding="utf-8"))
    bm = json.loads((team_dir / "m2_benchmark_sessions.json").read_text(encoding="utf-8"))
    overall_m1 = json.loads((team_dir / "m1_merged/overall_stats.json").read_text(encoding="utf-8"))
    val = json.loads((team_dir / "parsed/project_validation.json").read_text(encoding="utf-8"))
    m2_stats = json.loads((team_dir / "parsed/stats.json").read_text(encoding="utf-8"))
    manifest_rows = json.loads((team_dir / "parsed/manifest.json").read_text(encoding="utf-8"))
    inv = json.loads((workspace / "input_inventory.json").read_text(encoding="utf-8"))
    tri_resume_sum = json.loads((workspace / "m1_resume_24120470/resume_summary.json").read_text(encoding="utf-8"))
    tri_resume_st = json.loads((workspace / "m1_resume_24120470/shard_stats.json").read_text(encoding="utf-8"))

    hf_manifest_path = workspace.parent / "m3_workspace/hf_staging_manifest.json"
    hf_manifest = json.loads(hf_manifest_path.read_text(encoding="utf-8")) if hf_manifest_path.is_file() else {}
    hf_tables = hf_manifest.get("tables", {})

    per_member = []
    phase_totals: dict[str, dict[str, float | int]] = {}
    session_by_rev_or_time = {round(s["profiler_sec"], 3): s for s in bm.get("sessions", [])}

    for mssv, short, full_name, id_range in MEMBERS_META:
        st = json.loads((workspace / f"full_{mssv}/stats.json").read_text(encoding="utf-8"))
        aud = json.loads((workspace / f"full_{mssv}/source_audit.json").read_text(encoding="utf-8"))
        sc = st["status_counts"]
        tex_v = st["versions_with_tex"]
        succ_v = sc.get("success", 0)
        part_v = sc.get("partial", 0)
        dd = st["deduplication"]
        for pname, pinfo in (st.get("phases") or {}).items():
            entry = phase_totals.setdefault(pname, {"elapsed_sec": 0.0, "calls": 0})
            entry["elapsed_sec"] += float(pinfo.get("elapsed_sec", 0.0))
            entry["calls"] += int(pinfo.get("calls", 0))
        mem = st.get("memory") or {}
        per_member.append({
            "member": short,
            "full_name": full_name,
            "student_id": mssv,
            "id_range": id_range,
            "publications": st["publications"],
            "versions": st["versions"],
            "tex_verified": (aud.get("reasons") or {}).get("tex_verified", tex_v),
            "success": succ_v,
            "partial": part_v,
            "empty_no_tex": sc.get("empty_no_tex", 0),
            "error": sc.get("error", 0),
            "error_missing_source": sc.get("error_missing_source", 0),
            "tex_success_rate": succ_v / tex_v if tex_v else None,
            "tex_parsed_rate": (succ_v + part_v) / tex_v if tex_v else None,
            "elements_before": dd["elements"]["before"],
            "elements_after": dd["elements"]["after"],
            "elements_reduction": dd["elements"]["reduction_rate"],
            "bibtex_before": dd["bibtex"]["before"],
            "bibtex_after": dd["bibtex"]["after"],
            "bibtex_reduction": dd["bibtex"]["reduction_rate"],
            "unresolved_cites": st.get("unresolved_cites", 0),
            "bibliography_conflicts": st.get("bibliography_conflicts", 0),
            "runtime_sec": st["runtime_sec"],
            "avg_sec_per_pub": st.get("avg_sec_per_processed_publication"),
            "peak_rss_mib": mem.get("peak_rss_mb"),
            "os_reported_peak_rss_mib": mem.get("os_reported_peak_rss_mb"),
            "avg_rss_mib": mem.get("avg_rss_mb"),
            "final_output_bytes": st.get("final_output_bytes"),
            "disk_peak_bytes": (st.get("disk") or {}).get("peak_bytes"),
            "final_disk_bytes": (st.get("disk") or {}).get("final_bytes"),
            "colab_cpu": bool((st.get("environment") or {}).get("is_google_colab") and (st.get("environment") or {}).get("cpu_only")),
        })

    ov_by_mid = {m["member_id"]: m for m in overall_m1.get("member_breakdown", [])}
    inv_by_mid = {m["member_id"]: m for m in inv.get("members", [])}
    m1_per_member = []
    m1_sessions_full = []
    for mssv, short, full_name, id_range in MEMBERS_META:
        ov_m = ov_by_mid[mssv]
        inv_m = inv_by_mid[mssv]
        aud_m2 = json.loads((workspace / f"full_{mssv}/source_audit.json").read_text(encoding="utf-8"))
        reasons = aud_m2.get("reasons") or {}
        unm = ov_m.get("unmatched_run_stats") or {}
        res = ov_m["results"] if ov_m.get("stats_usable_for_shard") else (unm.get("results") or {})

        if mssv == "24120470":
            course_refs = int(tri_resume_sum["course_references_rows"])
            archives = int(inv_m["backup"]["reachable_generations"]) + len(tri_resume_sum["delta_generations_added"])
            end_disk = int((unm.get("disk") or {}).get("final_bytes") or 0)
            peak_disk = int((unm.get("disk") or {}).get("peak_bytes") or 0)
        else:
            course_refs = int(inv_m["latest_summary"]["course_export"]["references"])
            archives = int(inv_m["backup"]["reachable_generations"])
            end_disk = int(ov_m["disk_bytes"])
            peak_disk = None

        sb = int(res["source_size_before_bytes"])
        sa = int(res["source_size_after_bytes"])
        m1_per_member.append({
            "member": short,
            "full_name": full_name,
            "student_id": mssv,
            "id_range": id_range,
            "publications": int(ov_m["publications_count"]),
            "versions": int(aud_m2["version_count"]),
            "verified_versions": int(aud_m2["verified"]),
            "tex_verified": int(reasons.get("tex_verified", 0)),
            "empty_verified": int(reasons.get("empty_verified", 0)),
            "not_found_verified": int(reasons.get("not_found_verified", 0)),
            "pending_versions": int(reasons.get("source_pending_or_failed", 0)),
            "working_references": int(ov_m["references_count"]),
            "course_references": course_refs,
            "source_before_bytes": sb,
            "source_after_bytes": sa,
            "source_reduction_rate": round(1.0 - sa / sb, 6) if sb else None,
            "shard_disk_bytes": end_disk,
            "sampled_peak_disk_bytes": peak_disk,
            "backup_archives": archives,
        })

        r0 = inv_m["runs"][0]
        if mssv == "24120470":
            init_done = int(inv_m["latest_summary"]["publications_in_m1_validation"])
            init_sec = float(r0["runtime_sec"])
            m1_sessions_full.append({
                "session_label": f"M1-{short}-initial",
                "member": short,
                "assigned_papers": 5000,
                "completed_in_checkpoint": init_done,
                "processed_this_run": init_done,
                "stop_status": str(r0["status"]),
                "stop_reason": str(r0["stop_reason"]),
                "runtime_sec": init_sec,
                "avg_sec_per_processed": round(init_sec / init_done, 4),
                "peak_rss_mib": None,
                "os_reported_peak_rss_mib": None,
                "avg_rss_mib": None,
                "rss_samples": None,
                "end_disk_bytes": None,
                "sampled_peak_disk_bytes": None,
                "colab_cpu": True,
            })
            res_mem = tri_resume_st["memory"]
            res_res = tri_resume_st["results"]
            res_disk = tri_resume_st["disk"]
            res_proc = int(res_res["processed_this_run"])
            res_sec = float(tri_resume_st["runtime_sec"])
            m1_sessions_full.append({
                "session_label": f"M1-{short}-resume",
                "member": short,
                "assigned_papers": 5000,
                "completed_in_checkpoint": int(tri_resume_sum["checkpoint_done_ids"]),
                "processed_this_run": res_proc,
                "stop_status": str(tri_resume_st["status"]),
                "stop_reason": str(tri_resume_st["stop_reason"]),
                "runtime_sec": res_sec,
                "avg_sec_per_processed": round(res_sec / res_proc, 4),
                "peak_rss_mib": float(res_mem["peak_rss_mb"]),
                "os_reported_peak_rss_mib": float(res_mem["os_reported_peak_rss_mb"]),
                "avg_rss_mib": float(res_mem["avg_rss_mb"]),
                "rss_samples": int(res_mem["num_samples"]),
                "end_disk_bytes": int(res_disk["final_bytes"]),
                "sampled_peak_disk_bytes": int(res_disk["peak_bytes"]),
                "colab_cpu": bool(
                    tri_resume_st["environment"]["is_google_colab"]
                    and tri_resume_st["environment"]["cpu_only"]
                ),
            })
        else:
            proc = int(res["processed_this_run"])
            sec = float(ov_m["runtime_sec"])
            env = ov_m["environment"]
            m1_sessions_full.append({
                "session_label": f"M1-{short}",
                "member": short,
                "assigned_papers": 5000,
                "completed_in_checkpoint": int(inv_m["latest_summary"]["checkpoint_done_ids"]),
                "processed_this_run": proc,
                "stop_status": str(r0["status"]),
                "stop_reason": str(r0["stop_reason"]),
                "runtime_sec": sec,
                "avg_sec_per_processed": round(sec / proc, 4),
                "peak_rss_mib": float(ov_m["peak_rss_mb"]),
                "os_reported_peak_rss_mib": float(ov_m["os_reported_peak_rss_mb"]),
                "avg_rss_mib": float(ov_m["avg_rss_mb"]),
                "rss_samples": int(ov_m["num_samples"]),
                "end_disk_bytes": int(ov_m["disk_bytes"]),
                "sampled_peak_disk_bytes": None,
                "colab_cpu": bool(env["is_google_colab"] and env["cpu_only"]),
            })

    ph4 = overall_m1["phases_aggregated"]
    tri_ph = tri_resume_st.get("phases") or {}
    full4_wall_sec = round(
        sum(float(ov_by_mid[m]["runtime_sec"]) for m, _, _, _ in MEMBERS_META if ov_by_mid[m].get("stats_usable_for_shard")), 3
    )
    all5_wall_sec = round(sum(float(s["runtime_sec"]) for s in m1_sessions_full), 3)
    full4_phase_sum_sec = round(sum(float(v["elapsed_sec"]) for v in ph4.values()), 3)

    disc_per_call = ph4["discovery"]["elapsed_sec"] / ph4["discovery"]["calls"]
    dl_per_call = ph4["download_clean"]["elapsed_sec"] / ph4["download_clean"]["calls"]
    ext_per_call = ph4["extract_clean"]["elapsed_sec"] / ph4["extract_clean"]["calls"]
    s2b_per_call = ph4["s2_batch"]["elapsed_sec"] / ph4["s2_batch"]["calls"]
    st_per_call = ph4["storage"]["elapsed_sec"] / ph4["storage"]["calls"]

    single_cold_1ver_sec = round(disc_per_call + dl_per_call + ext_per_call + s2b_per_call + st_per_call, 4)
    single_amortized_1ver_sec = round(
        (ph4["discovery"]["elapsed_sec"] / 20000.0)
        + dl_per_call
        + ext_per_call
        + (ph4["s2_batch"]["elapsed_sec"] / 20000.0)
        + (ph4["storage"]["elapsed_sec"] / 20000.0),
        4,
    )

    rp_m1 = overall_m1.get("resource_performance") or {}
    papers_pq_bytes = int((hf_tables.get("papers") or {}).get("bytes") or 0) or None
    refs_pq_bytes = int((hf_tables.get("references") or {}).get("bytes") or 0) or None
    course_total_bytes = (papers_pq_bytes + refs_pq_bytes) if (papers_pq_bytes and refs_pq_bytes) else None

    m1_performance_summary = {
        "environment": {
            "platform": "Linux x86_64 (Google Colab tiêu chuẩn chỉ dùng CPU)",
            "python_version": str(tri_resume_st["environment"]["python_version"]),
            "is_google_colab": True,
            "cpu_only": True,
            "cpu_count_logical": int(tri_resume_st["environment"]["cpu_count_logical"]),
            "total_memory_mib": float(tri_resume_st["environment"]["total_memory_mb"]),
            "rss_unit": "MiB (bytes / 1024^2)",
        },
        "single_paper_cold_1ver_sec": single_cold_1ver_sec,
        "single_paper_amortized_1ver_sec": single_amortized_1ver_sec,
        "full_4shards_papers": 20000,
        "full_4shards_wall_sec": full4_wall_sec,
        "full_4shards_avg_sec_per_paper": round(full4_wall_sec / 20000.0, 4),
        "full_4shards_phase_sum_sec": full4_phase_sum_sec,
        "full_4shards_avg_phase_sec_per_paper": round(full4_phase_sum_sec / 20000.0, 4),
        "pipeline_overlap_factor": round(full4_phase_sum_sec / full4_wall_sec, 4),
        "all_5members_unique_papers": 25000,
        "all_5members_total_sessions": len(m1_sessions_full),
        "all_5members_wall_sec": all5_wall_sec,
        "all_5members_avg_sec_per_paper": round(all5_wall_sec / 25000.0, 4),
        "all_5members_avg_sec_per_version": round(all5_wall_sec / cs["m2_versions"], 4),
        "discovery_4shards_sec": float(ph4["discovery"]["elapsed_sec"]),
        "discovery_4shards_calls": int(ph4["discovery"]["calls"]),
        "discovery_tri_resume_sec": float((tri_ph.get("discovery") or {}).get("elapsed_sec", 0.0)),
        "discovery_tri_resume_calls": int((tri_ph.get("discovery") or {}).get("calls", 0)),
        "id_boundary_tri_resume_sec": float((tri_ph.get("id_generation") or {}).get("elapsed_sec", 0.0)),
        "discovery_measured_total_sec": round(
            float(ph4["discovery"]["elapsed_sec"]) + float((tri_ph.get("discovery") or {}).get("elapsed_sec", 0.0)), 3
        ),
        "peak_rss_mib": float(rp_m1["peak_rss_mb"]),
        "os_reported_peak_rss_mib": float(rp_m1["os_reported_peak_rss_mb"]),
        "weighted_avg_rss_mib": float(rp_m1["weighted_avg_rss_mb"]),
        "rss_total_samples_4shards": sum(
            int(ov_by_mid[m]["num_samples"]) for m, _, _, _ in MEMBERS_META if ov_by_mid[m].get("stats_usable_for_shard")
        ),
        "rss_samples_tri_resume": int(tri_resume_st["memory"]["num_samples"]),
        "max_member_end_disk_bytes": int(rp_m1["shard_end_disk_bytes"]),
        "tri_resume_sampled_peak_disk_bytes": int(tri_resume_st["disk"]["peak_bytes"]),
        "final_clean_corpus_bytes": int(overall_m1["total_source_size_after_bytes"]),
        "final_merged_working_parquet_bytes": int(rp_m1["final_output_disk_bytes"]),
        "final_course_papers_parquet_bytes": papers_pq_bytes,
        "final_course_references_parquet_bytes": refs_pq_bytes,
        "final_course_export_total_bytes": course_total_bytes,
    }

    cov_rows = m2_stats.get("publication_coverage") or []
    tiers: Counter[str] = Counter()
    parsed_cov_bins: Counter[str] = Counter()
    for row in cov_rows:
        exp = row["expected_versions"]
        succ = row["success_versions"]
        part = row["partial_versions"]
        emp = row["empty_versions"]
        err = row["error_versions"]
        if emp == exp:
            tiers["Mọi phiên bản đều không có TeX (chỉ có PDF)"] += 1
            parsed_cov_bins["Không có TeX (trống)"] += 1
        elif err > 0:
            tiers["Có ít nhất 1 phiên bản lỗi hoặc thiếu nguồn"] += 1
        elif part > 0:
            tiers["Dựng đủ cây (không lỗi, có bán phần)"] += 1
        elif succ + emp == exp:
            tiers["Hoàn tất sạch (mọi phiên bản thành công hoặc không có TeX)"] += 1
        else:
            tiers["Khác"] += 1

        if emp < exp:
            p_cov = row["parsed_version_coverage"]
            if p_cov == 1.0:
                parsed_cov_bins["100% phiên bản TeX dựng được cây"] += 1
            elif p_cov >= 0.5:
                parsed_cov_bins["50% đến dưới 100%"] += 1
            elif p_cov > 0.0:
                parsed_cov_bins["Trên 0% đến dưới 50%"] += 1
            else:
                parsed_cov_bins["0% (lỗi hoặc thiếu hết)"] += 1

    diag_cats: Counter[str] = Counter()
    occ_diag: Counter[str] = Counter()
    ver_diag: Counter[str] = Counter()
    diag_status: dict[str, Counter[str]] = defaultdict(Counter)
    root_sel: Counter[str] = Counter()
    file_bins: Counter[str] = Counter()
    max_comp_files = 0
    bib_file_refs = bbl_file_refs = inline_only_tex_versions = 0
    tex_elapsed: list[float] = []
    by_pub: dict[str, list[dict]] = defaultdict(list)

    for row in manifest_rows:
        by_pub[row["arxiv_id"]].append(row)
        cats = set()
        raw_msgs = row.get("diagnostics") or []
        san_list = [_sanitize_m2_diagnostic(m) for m in raw_msgs]
        occ_diag.update(san_list)
        for sm in set(san_list):
            ver_diag[sm] += 1
            diag_status[sm][row["status"]] += 1

        for msg in raw_msgs:
            if "bibliograph" in msg:
                cats.add("Tệp tài liệu tham khảo thiếu, lỗi đọc hoặc trùng khóa")
            elif "missing include" in msg:
                cats.add("Tệp chèn thêm bị thiếu hoặc tên tệp có dấu chấm phụ")
            elif "compilation root" in msg:
                cats.add("Tệp gốc biên dịch mơ hồ hoặc thiếu documentclass")
            elif "include" in msg:
                cats.add("Lệnh chèn thêm chứa lệnh tự định nghĩa động")
            elif "item" in msg or "environment" in msg:
                cats.add("Lệnh item hoặc môi trường TeX tùy biến")
            else:
                cats.add("Cảnh báo cú pháp khác (ngoặc chưa đóng, cạnh tự nối)")
        if row.get("unresolved_cites"):
            cats.add("Khóa trích dẫn chưa ánh xạ được sau hợp nhất")
        if row["status"] == "error_missing_source":
            cats.add("Thiếu nguồn M1 (169 HTTP 404 và 11 phiên bản chờ)")
        diag_cats.update(cats)

        if row.get("has_tex"):
            root_sel[row.get("root_selection") or "error_before_root"] += 1
            if row.get("elapsed_sec") is not None:
                tex_elapsed.append(float(row["elapsed_sec"]))
        files = row.get("files")
        if files is not None:
            nf = len(files)
            max_comp_files = max(max_comp_files, nf)
            if nf == 1:
                file_bins["1 tệp (.tex đơn)"] += 1
            elif nf <= 5:
                file_bins["2 - 5 tệp"] += 1
            elif nf <= 15:
                file_bins["6 - 15 tệp"] += 1
            else:
                file_bins["Từ 16 tệp trở lên"] += 1
        bfiles = row.get("bibliography_files")
        if bfiles is not None:
            if not bfiles:
                inline_only_tex_versions += 1
            for bf in bfiles:
                if bf.endswith(".bib"):
                    bib_file_refs += 1
                elif bf.endswith(".bbl"):
                    bbl_file_refs += 1

    tex_elapsed.sort()

    def _pct(arr: list[float], q: float) -> float | None:
        if not arr:
            return None
        return round(arr[min(len(arr) - 1, max(0, int(round(q * (len(arr) - 1)))))], 4)

    rev_groups = {"single_version": [0, 0, 0, 0, 0], "multi_version": [0, 0, 0, 0, 0]}
    for rows in by_pub.values():
        slot = rev_groups["single_version"] if len(rows) == 1 else rev_groups["multi_version"]
        slot[0] += 1
        slot[1] += sum(r.get("elements_before", 0) for r in rows)
        slot[2] += sum(r.get("elements_store_size", 0) for r in rows)
        slot[3] += sum(r.get("bibtex_before", 0) for r in rows)
        slot[4] += sum(r.get("bibtex_store_size", 0) for r in rows)

    def _fmt_rev_group(vals: list[int]) -> dict:
        pubs_c, eb, ea, bb, ba = vals
        return {
            "publications": pubs_c,
            "elements_before": eb,
            "elements_after": ea,
            "elements_reduction_rate": round((eb - ea) / eb, 6) if eb else 0.0,
            "bibtex_before": bb,
            "bibtex_after": ba,
            "bibtex_reduction_rate": round((bb - ba) / bb, 6) if bb else 0.0,
        }

    sanitized_top_diagnostics = [
        {
            "message": msg,
            "distinct_versions": vc,
            "occurrences": occ_diag[msg],
            "primary_status": diag_status[msg].most_common(1)[0][0] if msg in diag_status else "",
        }
        for msg, vc in sorted(ver_diag.items(), key=lambda kv: (-occ_diag[kv[0]], -kv[1]))[:15]
    ]

    pq_profiles = _load_m2_parquet_profiles(workspace)

    pv1 = json.loads((workspace / "pilot_24120282/stats.json").read_text(encoding="utf-8"))
    pv2 = json.loads((workspace / "pilot_24120282_v2/stats.json").read_text(encoding="utf-8"))
    pilot_cmp = {
        "papers": 250,
        "versions": pv2["versions"],
        "v1": {
            "status_counts": pv1["status_counts"],
            "tex_success_rate": pv1["status_counts"]["success"] / pv1["versions_with_tex"],
            "unresolved_cites": pv1["unresolved_cites"],
            "runtime_sec": pv1["runtime_sec"],
            "avg_sec_per_pub": pv1["avg_sec_per_processed_publication"],
            "peak_rss_mb": pv1["memory"]["peak_rss_mb"],
            "avg_rss_mb": pv1["memory"]["avg_rss_mb"],
        },
        "v2": {
            "status_counts": pv2["status_counts"],
            "tex_success_rate": pv2["status_counts"]["success"] / pv2["versions_with_tex"],
            "unresolved_cites": pv2["unresolved_cites"],
            "runtime_sec": pv2["runtime_sec"],
            "avg_sec_per_pub": pv2["avg_sec_per_processed_publication"],
            "peak_rss_mb": pv2["memory"]["peak_rss_mb"],
            "avg_rss_mb": pv2["memory"]["avg_rss_mb"],
            "deduplication": pv2["deduplication"],
        },
    }

    sanitized_sessions = []
    for idx, row in enumerate(per_member, 1):
        match_s = session_by_rev_or_time.get(round(row["runtime_sec"], 3), {})
        sanitized_sessions.append({
            "session": f"S{idx} ({row['member']})",
            "member": row["member"],
            "status": match_s.get("status", "completed_with_errors"),
            "colab_cpu": row["colab_cpu"],
            "cpu_count_logical": match_s.get("cpu_count_logical", 2),
            "python_version": match_s.get("python_version", "3.13.18"),
            "processed_attempts": row["publications"],
            "publications_reused": 0,
            "profiler_sec": row["runtime_sec"],
            "avg_sec_per_pub": row["avg_sec_per_pub"],
            "peak_rss_mib": row["peak_rss_mib"],
            "os_reported_peak_rss_mib": row["os_reported_peak_rss_mib"],
            "avg_rss_mib": row["avg_rss_mib"],
            "peak_disk_bytes": row["disk_peak_bytes"],
            "final_disk_bytes": row["final_disk_bytes"],
            "final_output_bytes": row["final_output_bytes"],
        })

    sum_member_pq_bytes = sum(int(r["final_output_bytes"] or 0) for r in per_member)
    hf_m2_3tables_bytes = sum(int((hf_tables.get(t) or {}).get("bytes") or 0) for t in ("elements", "hierarchy", "bibtex"))
    hf_total_6tables_bytes = int(hf_manifest.get("total_bytes") or 0)

    storage_reconciliation = [
        {
            "tier": "1. Tổng 75.000 tệp Parquet thuần của 5 phiên M2 (elements, hierarchy, bibtex)",
            "bytes": sum_member_pq_bytes,
            "gib": round(sum_member_pq_bytes / 1024**3, 4),
            "note": "Tổng dung lượng đầu ra thuần (final_output_bytes) của 5 thành viên (25.000 bài nhân 3 tệp Parquet).",
        },
        {
            "tier": "2. Thư mục parsed/ hợp nhất toàn nhóm trên Colab (tổng dung lượng đầu ra)",
            "bytes": int(bm["final_output_bytes"]),
            "gib": round(bm["final_output_bytes"] / 1024**3, 4),
            "note": "Cộng thêm 35.584.032 byte của 3 tệp quản trị (manifest.json, stats.json, project_validation.json).",
        },
        {
            "tier": "3. Ba bảng M2 sau khi gộp thành 35 phân mảnh chuẩn Hugging Face (16 + 16 + 3)",
            "bytes": hf_m2_3tables_bytes,
            "gib": round(hf_m2_3tables_bytes / 1024**3, 4),
            "note": "Loại bỏ 74.965 phần đuôi tệp Parquet nhỏ lẻ và tăng hiệu quả nén Snappy (giảm 55,33 MiB).",
        },
        {
            "tier": "4. Trọn bộ 6 bảng Parquet xuất bản trên Hugging Face (38 phân mảnh)",
            "bytes": hf_total_6tables_bytes,
            "gib": round(hf_total_6tables_bytes / 1024**3, 4),
            "note": (
                f"Gồm papers ({vn_float((hf_tables.get('papers') or {}).get('bytes', 0) / 1048576, 2)} MiB), "
                f"references ({vn_float((hf_tables.get('references') or {}).get('bytes', 0) / 1048576, 2)} MiB), "
                f"3 bảng M2 ({vn_float(hf_m2_3tables_bytes / 1024**3, 2)} GiB) và "
                f"predictions ({vn_float((hf_tables.get('predictions') or {}).get('bytes', 0) / 1048576, 2)} MiB)."
            ),
        },
        {
            "tier": "5. Đĩa đỉnh không gian làm việc tạm thời lúc chạy M2 trên Google Colab chỉ dùng CPU (phiên TUAN)",
            "bytes": int(bm["max_session_peak_disk_bytes"]),
            "gib": round(bm["max_session_peak_disk_bytes"] / 1024**3, 4),
            "note": "Gồm Parquet, working/*.json và chỉ mục tạm SQLite ngoài bộ nhớ (~2,80 GiB, tự xóa sau kiểm chuẩn).",
        },
    ]

    m1_section = {
        **agg["m1"],
        "source_status_breakdown": overall_m1.get("source_status_breakdown"),
        "per_member": m1_per_member,
        "avg_versions_per_paper": overall_m1.get("avg_versions_per_paper"),
        "paper_crawl_success_rate": overall_m1.get("paper_crawl_success_rate"),
        "source_version_coverage_rate": overall_m1.get("source_version_coverage_rate"),
        "total_source_size_before_bytes": overall_m1.get("total_source_size_before_bytes"),
        "total_source_size_after_bytes": overall_m1.get("total_source_size_after_bytes"),
        "duplicate_publications_removed": overall_m1.get("duplicate_publications_removed"),
        "duplicate_references_removed": overall_m1.get("duplicate_references_removed"),
        "orphan_references_count": overall_m1.get("orphan_references_count"),
        "reference_identity_conflicts_count": overall_m1.get("reference_identity_conflicts_count"),
        "phases_aggregated": overall_m1.get("phases_aggregated"),
        "colab_sessions": agg.get("m1_colab_sessions", []),
        "colab_sessions_full": m1_sessions_full,
        "max_member_peak_rss_mb": rp_m1.get("peak_rss_mb"),
        "weighted_avg_rss_mb": rp_m1.get("weighted_avg_rss_mb"),
        "performance_summary": m1_performance_summary,
    }

    return {
        "report_date": "2026-11-24",
        "scope": {
            "papers": cs["m1_publications"],
            "versions": cs["m2_versions"],
            "group_assigned": 25000,
            "member_assigned": 5000,
            "members": 5,
            "archives_used": 1713,
            "selection": "Toàn bộ dải 25.000 bài của 5 thành viên (DAT, TUAN, TAN, TRI, TRIET); phân vùng TRI đã chạy bù --resume trên Google Colab chỉ dùng CPU từ 4.425 lên đủ 5.000 bài trước khi bước sang M2.",
        },
        "m1": m1_section,
        "m2": {
            "status": m2_stats["status"],
            "code_hash": m2_stats["code_hash"],
            "status_counts": m2_stats["status_counts"],
            "versions_with_tex": m2_stats["versions_with_tex"],
            "versions_with_unmeasured_counts": m2_stats["versions_with_unmeasured_counts"],
            "unresolved_cites": m2_stats["unresolved_cites"],
            "bibliography_conflicts": m2_stats["bibliography_conflicts"],
            "deduplication": m2_stats["deduplication"],
            "rows": val["m2"]["rows"],
            "structural_valid": val["structural_valid"],
            "processing_complete": val["processing_complete"],
            "validation_errors": val["errors"],
            "coverage_fraction": val["coverage"]["fraction"],
            "missing_versions": val["coverage"]["missing_versions"],
            "per_member": per_member,
            "coverage_tiers": dict(tiers),
            "parsed_coverage_buckets": dict(parsed_cov_bins),
            "diagnostic_categories": dict(diag_cats.most_common()),
            "top_diagnostics": sanitized_top_diagnostics,
            "gathering_stats": {
                "root_selection": dict(root_sel.most_common()),
                "file_bins": dict(file_bins),
                "max_comp_files": max_comp_files,
                "bib_file_refs": bib_file_refs,
                "bbl_file_refs": bbl_file_refs,
                "inline_only_tex_versions": inline_only_tex_versions,
            },
            "tex_elapsed_percentiles": {
                "p50": _pct(tex_elapsed, 0.50),
                "p90": _pct(tex_elapsed, 0.90),
                "p95": _pct(tex_elapsed, 0.95),
                "p99": _pct(tex_elapsed, 0.99),
                "max": round(tex_elapsed[-1], 4) if tex_elapsed else None,
                "mean": round(sum(tex_elapsed) / len(tex_elapsed), 4) if tex_elapsed else None,
            },
            "dedup_by_revision_group": {
                "single_version": _fmt_rev_group(rev_groups["single_version"]),
                "multi_version": _fmt_rev_group(rev_groups["multi_version"]),
            },
            **pq_profiles,
            "pilot_v1_vs_v2": pilot_cmp,
        },
        "m2_benchmark": {
            "environment": {
                "platform": "Linux x86_64 (Google Colab tiêu chuẩn chỉ dùng CPU)",
                "python_version": "3.13.18",
                "is_google_colab": True,
                "cpu_only": True,
                "cpu_count_logical": 2,
                "total_memory_mib": 12975.52,
                "code_hash": m2_stats["code_hash"],
            },
            "sessions": sanitized_sessions,
            "totals": {
                "all_sessions_colab_cpu": bm["all_sessions_colab_cpu"],
                "sessions_overlap": bm["sessions_overlap"],
                "duplicate_run_files_skipped": bm["duplicate_run_files_skipped"],
                "processed_attempts": bm["processed_attempts"],
                "unique_publications": bm["unique_publications"],
                "total_profiler_sec": bm["total_profiler_sec"],
                "avg_sec_per_unique_publication": bm["avg_sec_per_unique_publication"],
                "max_session_peak_rss_mib": bm["max_session_peak_rss_mib"],
                "session_time_weighted_avg_rss_mib": bm["session_time_weighted_avg_rss_mib"],
                "max_session_peak_disk_bytes": bm["max_session_peak_disk_bytes"],
                "final_output_bytes": bm["final_output_bytes"],
            },
            "storage_reconciliation": storage_reconciliation,
            "phases_aggregated": {k: {"elapsed_sec": round(v["elapsed_sec"], 3), "calls": v["calls"]} for k, v in phase_totals.items()},
            "resource_profiles": agg.get("m2_resource_profiles", {}),
        },
    }


def _make_nb(cells):
    nb = nbformat.v4.new_notebook(cells=cells)
    nb.metadata.kernelspec = {"display_name": "Python 3", "language": "python", "name": "python3"}
    return nb


# ==================== NỘI DUNG 13 CHƯƠNG NOTEBOOK HỌC THUẬT TỐI GIẢN ====================

def chapter_builders(summary: dict | None = None):
    def m1_overview():
        return [
            md("""
            # Tổng quan Milestone 1: Thu thập dữ liệu đa phiên bản trên 25.000 bài báo

            ## 1. Mục tiêu và quy trình thu thập 4 giai đoạn

            Milestone 1 xây dựng quy trình thu thập dữ liệu cho toàn bộ 25.000 bài báo của 5 thành viên (mỗi thành viên phụ trách một dải 5.000 mã arXiv liên tiếp trong giai đoạn từ tháng 06/2024 đến tháng 02/2025). Quy trình tách biệt hai cấp độ thống kê theo đúng yêu cầu của đề bài:
            - **Cấp bài báo (`publication`)**: lưu trữ thông tin định danh tổng hợp (`title`, `authors`, `submission_date`, `revised_dates`, `venue`) và danh sách tài liệu tham khảo thu thập từ Semantic Scholar (S2).
            - **Cấp phiên bản (`(paper, version)`)**: tải gói nguồn `/src/<id>vN`, lọc bỏ các tệp hình ảnh/nhị phân ngay trên luồng giải nén và kiểm toán độc lập toàn bộ lịch sử phiên bản từ v1 đến vN.

            ```{note}
            **Hoàn tất 100% dải bài báo trên Google Colab chỉ dùng CPU trước khi phân tích sang Milestone 2:**
            Ở lượt chạy đầu, phân vùng của thành viên TRI (24120470) dừng ở mức 4.425/5.000 bài báo do chạm giới hạn thời gian 11,5 giờ của phiên máy ảo. Nhóm đã thực thi phiên chạy tiếp nối (`--resume`) trên Google Colab chỉ dùng CPU để thu thập đủ 575 bài còn lại cùng 69 bài chờ xử lý, hoàn tất 5.000/5.000 bài và xác minh 8.338/8.338 phiên bản nguồn trước khi hợp nhất toàn nhóm.
            ```
            """),
            plot_cell(COMMON_CELL),
            plot_cell(r"""
            draw_pipeline_diagram(
                "Hình M1.0. Sơ đồ quy trình thu thập dữ liệu 4 giai đoạn của Milestone 1",
                [
                    ("1. Khám phá danh mục", "Atom XML lô 50-100 mã\nkết hợp OAI-PMH mới\n25.000 bài, 41.498 bản"),
                    ("2. Tải và lọc nguồn", "export.arxiv.org/src/<id>vN\nGiãn cách tối thiểu 3,0 giây\nLọc ảnh giảm 89,30%"),
                    ("3. Trích dẫn S2", "POST /paper/batch (50 bài)\nvà phân trang limit=1000\n976.351 dòng, 0 mồ côi"),
                    ("4. Kiểm toán và xuất bảng", "1.713 gói sao lưu SHA-256\nHợp nhất 5 phân vùng\npapers và references"),
                ],
            )
            """),
            plot_cell(r"""
            df_m1_1 = pd.DataFrame([
                ("Tổng số bài báo được phân công (5 thành viên)", scope["group_assigned"], "bài báo"),
                ("Số bài báo hợp nhất duy nhất (không trùng chéo)", scope["papers"], "bài báo"),
                ("Tổng số phiên bản ghi nhận (v1 đến vN)", scope["versions"], "phiên bản"),
                ("Số gói sao lưu gia tăng có kiểm tra mã băm SHA-256", scope["archives_used"], "gói sao lưu"),
                ("Tổng số dòng trích dẫn tầng trung gian (working)", m1["working_reference_rows"], "cạnh trích dẫn"),
                ("Số cạnh trích dẫn có đích arXiv (bảng references chuẩn)", m1["arxiv_reference_rows"], "cạnh trích dẫn"),
            ], columns=["Chỉ tiêu tổng hợp", "Số lượng", "Đơn vị"])
            display(style_table(df_m1_1, caption="Bảng M1.1. Quy mô kho dữ liệu hợp nhất của 5 thành viên sau khử trùng.", int_cols=["Số lượng"]))
            """),
            plot_cell(r"""
            sa = m1["source_audit"]
            metrics = pd.DataFrame([
                ("Phiên bản có mã nguồn TeX xác minh (tex_verified)", sa.get("tex_verified", 0), scope["versions"]),
                ("Phiên bản đã kiểm toán hợp lệ (gồm cả bản chỉ có PDF)", m1["source_verified"], scope["versions"]),
                ("Bài báo xác minh hợp lệ đủ 100% phiên bản", m1["papers_with_all_sources_verified"], scope["papers"]),
                ("Bài báo có phản hồi S2 xác minh (success hoặc empty)", m1["verified_reference_papers"], scope["papers"]),
                ("Bài báo hoàn tất cả kiểm toán nguồn và trích dẫn S2", m1["papers_with_sources_and_s2_verified"], scope["papers"]),
            ], columns=["Chỉ tiêu độ phủ", "Số lượng đạt", "Mẫu số"])
            metrics["Tỷ lệ (%)"] = 100.0 * metrics["Số lượng đạt"] / metrics["Mẫu số"]
            display(style_table(
                metrics,
                caption="Bảng M1.2. Độ phủ kiểm toán nguồn và tài liệu tham khảo trên 25.000 bài báo.",
                int_cols=["Số lượng đạt", "Mẫu số"],
                pct_cols=["Tỷ lệ (%)"],
            ))

            fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(10.4, 3.8), gridspec_kw={"width_ratios": [1.32, 1.0]})
            y_pos = np.arange(len(metrics))
            bars = ax1.barh(y_pos, metrics["Tỷ lệ (%)"].to_numpy(dtype=float), color=BOOK_PALETTE["navy"], height=0.55)
            ax1.set_yticks(y_pos)
            ax1.set_yticklabels([str(v) for v in metrics["Chỉ tiêu độ phủ"]], fontsize=8.4)
            ax1.invert_yaxis()
            ax1.set_xlim(0, 118)
            ax1.grid(axis="x")
            ax1.set_xlabel("Tỷ lệ đạt (%)")
            ax1.set_title("Hình M1.1a. Tỷ lệ đạt trên 5 chỉ tiêu độ phủ M1")
            for b, r in zip(bars, metrics.to_dict("records")):
                ax1.text(r["Tỷ lệ (%)"] + 1.2, b.get_y() + b.get_height() / 2,
                         f"{fmt_int(r['Số lượng đạt'])} ({fmt_pct(r['Tỷ lệ (%)'])})", va="center", fontsize=8.0)

            ssb = pd.Series(m1["source_status_breakdown"]).sort_values(ascending=True)
            ssb_lbl = {
                "success": "Đủ TeX mọi phiên bản",
                "pdf_only": "Chỉ nộp PDF (pdf_only)",
                "partial_success": "Có TeX một phần",
                "not_found": "HTTP 404 trên arXiv",
                "no_latex": "Gói nguồn không có TeX",
                "error": "Chờ hoặc lỗi tải nguồn",
            }
            y_s = np.arange(len(ssb))
            ax2.barh(y_s, ssb.to_numpy(dtype=float), color=BOOK_PALETTE["steel"], height=0.55)
            ax2.set_yticks(y_s)
            ax2.set_yticklabels([ssb_lbl.get(str(k), str(k)) for k in ssb.index], fontsize=8.4)
            ax2.set_xscale("symlog", linthresh=50)
            ax2.set_xlim(0, 80000)
            ax2.grid(axis="x")
            ax2.set_xlabel("Số bài báo (thang logarit đối xứng)")
            ax2.set_title("Hình M1.1b. Phân loại nguồn theo bài báo")
            for i, v in enumerate(ssb.values):
                ax2.text(float(v) * 1.15 + 2, i, fmt_int(v), va="center", fontsize=8.0)
            plt.tight_layout()
            plt.show()
            """),
            plot_cell(r"""
            pm1 = pd.DataFrame(m1["per_member"])
            view_m1 = pd.DataFrame({
                "Thành viên": pm1["member"],
                "Dải mã arXiv": pm1["id_range"],
                "Số bài": pm1["publications"],
                "Phiên bản": pm1["versions"],
                "Có TeX": pm1["tex_verified"],
                "Chỉ PDF": pm1["empty_verified"],
                "Trích dẫn S2": pm1["working_references"],
                "Đích arXiv": pm1["course_references"],
                "Giảm ảnh (%)": 100.0 * pm1["source_reduction_rate"],
            })
            display(style_table(
                view_m1,
                caption="Bảng M1.3. Kết quả thu thập Milestone 1 theo từng thành viên (mỗi phân vùng 5.000 bài, không trùng chéo).",
                int_cols=["Số bài", "Phiên bản", "Có TeX", "Chỉ PDF", "Trích dẫn S2", "Đích arXiv"],
                pct_cols=["Giảm ảnh (%)"],
            ))
            """),
            ref_cell("M1", ("src/crawler/main.py", "src/crawler/merge_shards.py", "src/crawler/validate_sources.py")),
        ]

    def ch01():
        return [
            md(r"""
            # 1.1. Khám phá danh mục bài báo và lịch sử phiên bản

            ## 1. Giao thức truy vấn Atom XML và OAI-PMH

            1. **Truy vấn theo lô `id_list` qua Atom XML (`export.arxiv.org/api/query`)**: Mô-đun `discovery.py` sử dụng `requests.Session` truy vấn theo dải mã chỉ định từ 50 đến 100 mã mỗi lượt (vừa giảm số lần gọi API so với từng bài đơn lẻ, vừa tránh tràn độ dài URL GET và nghẽn chỉ mục tìm kiếm khi dùng `max_results` lớn), giữ thời gian nghỉ tối thiểu 3,0 giây cho mọi lượt arXiv kể cả trong `source_downloader.py`, đồng thời kiểm tra các bản ghi lỗi trong luồng XML và đọc hậu tố phiên bản mới nhất (`vN`) để sinh đầy đủ danh sách các phiên bản từ v1 đến vN cho từng bài báo.
            2. **Tìm kiếm nhị phân biên tháng và đối soát qua `oaipmh.arxiv.org`**: Hai phân vùng thành viên nằm vắt qua ranh giới tháng (từ tháng 12/2024 sang 01/2025 của DAT và từ tháng 06/2024 sang 07/2024 của TRI). Hàm `id_range.py:find_last_id_of_month` dùng tìm kiếm nhị phân xác định mã số cuối cùng của tháng và gọi `discovery.py:confirm_missing_id` tới địa chỉ OAI-PMH mới `https://oaipmh.arxiv.org/oai` (`metadataPrefix=arXivRaw`, áp dụng từ đợt nâng cấp hạ tầng tháng 03/2025 của arXiv) nhằm phân biệt rõ mã `idDoesNotExist` với lỗi mạng tạm thời, đồng thời đối chiếu ngày nộp từng phiên bản trong `version_history.py`.

            ## 2. Phân bố số phiên bản và tỷ lệ khuyết trường thông tin
            """),
            plot_cell(COMMON_CELL),
            plot_cell(r"""
            hist_s = pd.Series({int(k): int(v) for k, v in m1["version_histogram"].items()}).sort_index()
            df_hist = pd.DataFrame({
                "Số phiên bản / bài": hist_s.index,
                "Số bài báo": hist_s.values,
            })
            df_hist["Tỷ lệ (%)"] = 100.0 * df_hist["Số bài báo"] / scope["papers"]
            df_hist["Tích lũy (%)"] = df_hist["Tỷ lệ (%)"].cumsum()
            display(style_table(
                df_hist,
                caption="Bảng 1.1. Phân bố số phiên bản trên 25.000 bài báo.",
                int_cols=["Số phiên bản / bài", "Số bài báo"],
                pct_cols=["Tỷ lệ (%)", "Tích lũy (%)"],
            ))

            fig, ax1 = plt.subplots(figsize=(9.8, 4.0))
            x = np.arange(len(df_hist))
            bars = ax1.bar(x, df_hist["Số bài báo"].to_numpy(dtype=float), color=BOOK_PALETTE["navy"], width=0.64)
            ax1.set_xticks(x)
            ax1.set_xticklabels([str(int(v)) for v in df_hist["Số phiên bản / bài"]], rotation=0)
            ax1.set_xlabel("Số phiên bản của một bài báo")
            ax1.set_ylabel("Số bài báo")
            ax1.set_ylim(0, float(df_hist["Số bài báo"].max()) * 1.18)
            ax1.grid(axis="y")
            for idx_b, (b, cnt, pct) in enumerate(zip(bars, df_hist["Số bài báo"], df_hist["Tỷ lệ (%)"])):
                if idx_b < 5:
                    ax1.text(b.get_x() + b.get_width() / 2, float(cnt) + 220, f"{fmt_int(cnt)}\n({fmt_pct(pct, 1)})",
                             ha="center", va="bottom", fontsize=7.7)

            ax2 = ax1.twinx()
            ax2.spines["top"].set_visible(False)
            ax2.plot(x, df_hist["Tích lũy (%)"].to_numpy(dtype=float), color=BOOK_PALETTE["steel"], marker="o", lw=1.8, markersize=4.2)
            ax2.set_ylabel("Tỷ lệ tích lũy (%)", color=BOOK_PALETTE["steel"])
            ax2.set_ylim(50, 103)

            ins = ax1.inset_axes([0.46, 0.36, 0.46, 0.46])
            tail = df_hist[df_hist["Số phiên bản / bài"] >= 5]
            tx = np.arange(len(tail))
            ins.bar(tx, tail["Số bài báo"].to_numpy(dtype=float), color=BOOK_PALETTE["slate"], width=0.62)
            ins.set_xticks(tx)
            ins.set_xticklabels([str(int(v)) for v in tail["Số phiên bản / bài"]])
            ins.set_yscale("log")
            ins.set_title("Nhóm từ 5 đến 17 phiên bản (thang logarit)", fontsize=8.2)
            ins.tick_params(labelsize=7.5)
            for i_t, v_t in enumerate(tail["Số bài báo"]):
                ins.text(i_t, float(v_t) * 1.18, str(int(v_t)), ha="center", fontsize=7.1)

            ax1.set_title("Hình 1.1. Phân bố số phiên bản trên mỗi bài báo và đường tích lũy (trung bình 1,66 phiên bản/bài)")
            plt.tight_layout()
            plt.show()
            """),
            plot_cell(r"""
            miss_m1 = pd.Series(m1["metadata_missing_fraction"])
            df_meta = pd.DataFrame({
                "Trường siêu dữ liệu": [str(k) for k in miss_m1.index],
                "Tỷ lệ có giá trị (%)": (1.0 - miss_m1.values) * 100.0,
                "Tỷ lệ khuyết (%)": miss_m1.values * 100.0,
            })
            display(style_table(
                df_meta,
                caption="Bảng 1.2. Tỷ lệ đầy đủ của các trường siêu dữ liệu cấp bài báo trên 25.000 bài.",
                pct_cols=["Tỷ lệ có giá trị (%)", "Tỷ lệ khuyết (%)"],
            ))

            fig, ax = plt.subplots(figsize=(9.2, 2.8))
            y = np.arange(len(df_meta))
            v_ok = df_meta["Tỷ lệ có giá trị (%)"].to_numpy(dtype=float)
            v_na = df_meta["Tỷ lệ khuyết (%)"].to_numpy(dtype=float)
            ax.barh(y, v_ok, color=BOOK_PALETTE["navy"], height=0.50, label="Có giá trị (%)")
            ax.barh(y, v_na, left=v_ok, color="#E2E8F0", edgecolor="#94A3B8", height=0.50, label="Khuyết trên luồng Atom XML (%)")
            ax.set_yticks(y)
            ax.set_yticklabels([str(v) for v in df_meta["Trường siêu dữ liệu"]])
            ax.invert_yaxis()
            ax.set_xlim(0, 100)
            ax.set_xlabel("Tỷ lệ (%)")
            ax.set_title("Hình 1.2. Độ đầy đủ các trường thông tin cấp bài báo (giai đoạn 06/2024 đến 02/2025)")
            ax.legend(loc="lower right", frameon=True, fontsize=8.2)
            for idx_m, row_m in enumerate(df_meta.to_dict("records")):
                full_v = row_m["Tỷ lệ có giá trị (%)"]
                if full_v > 50:
                    ax.text(full_v / 2, idx_m, fmt_pct(full_v), ha="center", va="center", color="white", fontweight="bold", fontsize=8.2)
                else:
                    ax.text(full_v + 2.0, idx_m, f"Có giá trị {fmt_pct(full_v)} | Khuyết {fmt_pct(row_m['Tỷ lệ khuyết (%)'])}",
                            va="center", color="#1E293B", fontsize=8.1)
            plt.tight_layout()
            plt.show()
            """),
            md(r"""
            ```{note}
            **Giải thích số lượng 5.565 mốc ngày phiên bản trung gian mang giá trị rỗng (`null`):**
            Trên 25.000 bài báo có 14.067 bài chỉ gồm 1 phiên bản (v1 nhận mốc `atom:published`) và 10.933 bài có từ 2 phiên bản trở lên (v1 nhận `published`, vN nhận `updated`). Tổng số mốc thời gian mà Atom XML cung cấp trực tiếp là $14.067 \times 1 + 10.933 \times 2 = 35.933$ phiên bản. Phần chênh lệch $41.498 - 35.933 = 5.565$ khớp chính xác với các phiên bản trung gian $v_2 \dots v_{N-1}$ của 3.667 bài báo có từ 3 phiên bản trở lên (hệ thống giữ nguyên `null`, không nội suy ngày giả). Tương tự, trường `doi` khuyết 77,70% và `venue` khuyết 82,54% do phần lớn bản thảo mới nộp giai đoạn 2024-2025 chưa qua xuất bản tạp chí chính thức.
            ```
            """),
            ref_cell("M1", (
                "src/crawler/id_range.py",
                "src/crawler/discovery.py",
                "src/crawler/version_history.py",
                "src/crawler/request_policy.py",
                "src/crawler/rate_limiter.py",
            )),
        ]

    def ch02():
        return [
            md(r"""
            # 1.2. Tải nguồn đa phiên bản, lọc tệp nhị phân và kiểm toán

            ## 1. Cơ chế tải tuần tự, nối tiếp HTTP `Range` và lọc trực tiếp trên luồng giải nén

            - **Quản lý nhịp yêu cầu (`source_downloader.py`, `rate_limiter.py`)**: Mọi yêu cầu tải gói nguồn đi qua `https://export.arxiv.org/src/<id>vN` với `Accept-Encoding: identity` (tránh giải nén kép đối với gói `.tar.gz`), khóa đơn luồng đảm bảo khoảng nghỉ tối thiểu 3,0 giây tính từ thời điểm hoàn tất lượt tải trước và tuân thủ trường `Retry-After` từ máy chủ.
            - **Tải nối tiếp qua HTTP `Range` (`206 Partial Content`) và sao lưu gia tăng**: Các gói lớn bị ngắt kết nối giữa chừng được lưu tạm vào tệp `.part` và đối chiếu `Content-Range` để tải tiếp phần còn thiếu; các gói nặng từ 20 MiB trở lên nếu gặp lỗi mạng lặp lại được dời về cuối phiên. Tiến độ thu thập được sao lưu định kỳ mỗi 25 bài thành 1.713 gói nén có kiểm tra mã băm SHA-256 (`drive_backup.py`).
            - **Lọc bỏ hình ảnh ngay trong luồng đọc tar (`_safe_extract_tar`)**: Trình đọc duyệt trực tiếp từng thành phần của gói nén trong bộ nhớ đệm, cộng kích thước gốc vào `size_before_bytes`, kiểm tra chống thoát thư mục và chỉ ghi xuống đĩa các tệp văn bản thuộc tập cho phép `{.tex, .bib, .bbl}`, đồng thời giữ nguyên toàn bộ câu lệnh `\includegraphics` và môi trường `figure`/`table` bên trong tệp `.tex` để phục vụ Milestone 2.

            ## 2. Kết quả kiểm toán 41.498 phiên bản và dung lượng lưu trữ trước/sau khi lọc
            """),
            plot_cell(COMMON_CELL),
            plot_cell(r"""
            sa = m1["source_audit"]
            vs = m1["version_status"]
            audit_rows = [
                ("Có mã nguồn TeX xác minh (tex_verified)", sa["tex_verified"], 100.0 * sa["tex_verified"] / scope["versions"], "Đủ tệp .tex/.bib/.bbl sạch cho bộ phân tích M2"),
                ("Chỉ nộp tệp PDF (pdf_only)", vs["pdf_only"], 100.0 * vs["pdf_only"] / scope["versions"], "Ngắt sớm sau khi kiểm tra chữ ký %PDF- ở đầu luồng"),
                ("Gói nguồn không chứa tệp .tex (no_latex)", vs["no_latex"], 100.0 * vs["no_latex"] / scope["versions"], "Thuộc nhóm empty_verified (2.756 + 8 = 2.764 phiên bản)"),
                ("Máy chủ arXiv trả về HTTP 404 (not_found_verified)", sa["not_found_verified"], 100.0 * sa["not_found_verified"] / scope["versions"], "Nguồn bị tác giả rút hoặc không công khai trên arXiv"),
                ("Còn chờ hoặc lỗi tải nguồn (source_pending_or_failed)", sa["source_pending_or_failed"], 100.0 * sa["source_pending_or_failed"] / scope["versions"], "11 phiên bản cuối phiên thuộc phân vùng TRIET; gộp với 169 bản 404 thành 180 mục thiếu nguồn ở M2"),
            ]
            df_aud = pd.DataFrame(audit_rows, columns=["Phân loại kiểm toán phiên bản", "Số phiên bản", "Tỷ lệ (%)", "Ghi chú kiểm toán"])
            display(style_table(
                df_aud,
                caption="Bảng 2.1. Kết quả kiểm toán độc lập trên 41.498 phiên bản (xác minh hợp lệ 41.487/41.498 phiên bản, đạt 99,97%).",
                int_cols=["Số phiên bản"],
                pct_cols=["Tỷ lệ (%)"],
            ))

            tot_before_b = m1["total_source_size_before_bytes"]
            tot_after_b = m1["total_source_size_after_bytes"]
            saved_b = tot_before_b - tot_after_b
            df_size = pd.DataFrame([
                ("Kích thước trung bình 1 bài trước lọc ảnh (22.748 bài có TeX)", f"{fmt_num(m1['mean_before_bytes'], 2)} byte", f"{fmt_num(m1['mean_before_bytes']/1048576, 3)} MiB/bài"),
                ("Kích thước trung bình 1 bài sau lọc chỉ giữ .tex, .bib, .bbl", f"{fmt_num(m1['mean_after_bytes'], 2)} byte", f"{fmt_num(m1['mean_after_bytes']/1048576, 3)} MiB/bài"),
                ("Kích thước trung bình tính trên toàn tập 25.000 bài (trước và sau)", f"{fmt_num(tot_before_b/scope['papers'], 2)} còn {fmt_num(tot_after_b/scope['papers'], 2)} byte", f"{fmt_num(tot_before_b/scope['papers']/1048576, 3)} còn {fmt_num(tot_after_b/scope['papers']/1048576, 3)} MiB/bài"),
                ("Tổng dung lượng toàn kho 25.000 bài trước khi lọc", f"{fmt_int(tot_before_b)} byte", f"{fmt_num(tot_before_b/1024**3, 2)} GiB ({fmt_num(tot_before_b/1e9, 2)} GB)"),
                ("Tổng dung lượng toàn kho 25.000 bài sau khi lọc", f"{fmt_int(tot_after_b)} byte", f"{fmt_num(tot_after_b/1024**3, 2)} GiB ({fmt_num(tot_after_b/1e9, 2)} GB)"),
                ("Dung lượng tệp nhị phân loại bỏ được (tỷ lệ giảm)", f"{fmt_int(saved_b)} byte", f"{fmt_num(saved_b/1024**3, 2)} GiB (-{fmt_pct(m1['source_reduction'], 2, True)})"),
            ], columns=["Chỉ tiêu dung lượng mã nguồn", "Giá trị đo (byte)", "Quy đổi (MiB / GiB)"])
            display(style_table(df_size, caption="Bảng 2.2. Kích thước trung bình bài báo tính bằng byte và tổng dung lượng trước/sau khi lọc bỏ hình ảnh."))

            fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(10.4, 3.8), gridspec_kw={"width_ratios": [1.25, 1.0]})
            y_a = np.arange(len(df_aud))
            ax1.barh(y_a, df_aud["Số phiên bản"].to_numpy(dtype=float), color=BOOK_PALETTE["navy"], height=0.54)
            ax1.set_yticks(y_a)
            ax1.set_yticklabels(["TeX xác minh", "Chỉ có PDF", "Không có .tex", "HTTP 404", "Chờ tải nguồn"])
            ax1.invert_yaxis()
            ax1.set_xscale("symlog", linthresh=30)
            ax1.set_xlim(0, 120000)
            ax1.grid(axis="x")
            ax1.set_xlabel("Số phiên bản (thang logarit đối xứng)")
            ax1.set_title("Hình 2.1a. Kiểm toán 41.498 phiên bản nguồn")
            for i_a, r_a in enumerate(df_aud.to_dict("records")):
                ax1.text(float(r_a["Số phiên bản"]) * 1.16 + 2, i_a, f"{fmt_int(r_a['Số phiên bản'])} ({fmt_pct(r_a['Tỷ lệ (%)'])})",
                         va="center", fontsize=8.0)

            sx = np.arange(2)
            bars_s = ax2.bar(sx, [m1["mean_before_bytes"] / 1e6, m1["mean_after_bytes"] / 1e6],
                             color=[BOOK_PALETTE["slate"], BOOK_PALETTE["navy"]], width=0.48)
            ax2.set_xticks(sx)
            ax2.set_xticklabels(["Trước lọc ảnh\n(gói nguồn gốc)", "Sau lọc giữ\n.tex / .bib / .bbl"])
            ax2.set_ylabel("Triệu byte / bài báo (MB)")
            ax2.set_ylim(0, 12.0)
            ax2.grid(axis="y")
            ax2.set_title("Hình 2.1b. Giảm 89,30% kích thước trung bình bài báo")
            ax2.text(bars_s[0].get_x() + bars_s[0].get_width() / 2, 10.2,
                     f"{fmt_int(m1['mean_before_bytes'])} B\n(9,484 MiB)", ha="center", fontsize=8.1)
            ax2.text(bars_s[1].get_x() + bars_s[1].get_width() / 2, 1.4,
                     f"{fmt_int(m1['mean_after_bytes'])} B\n(1,015 MiB, -89,30%)",
                     ha="center", fontsize=8.1, fontweight="bold", color=BOOK_PALETTE["navy"])
            plt.tight_layout()
            plt.show()
            """),
            ref_cell("M1", (
                "src/crawler/source_downloader.py",
                "src/crawler/retry_sources.py",
                "src/crawler/validate_sources.py",
                "src/crawler/drive_backup.py",
            )),
        ]

    def ch03():
        return [
            md(r"""
            # 1.3. Thu thập tài liệu tham khảo từ Semantic Scholar

            ## 1. Kết hợp truy vấn lô, phân trang đầy đủ và bảo toàn mã arXiv trước năm 2007

            - **Truy vấn lô (`POST /graph/v1/paper/batch`)**: Gửi tối đa 50 bài mỗi lượt (nhịp nghỉ 5,0 giây, tự động chia đôi lô nếu phản hồi vượt 10 MB hoặc gặp mã 413) với danh sách trường phẳng chuẩn và đối chiếu ngược `externalIds.ArXiv` để tránh ánh xạ nhầm bài báo.
            - **Phân trang theo `referenceCount` và cứu hộ từ tệp nguồn**: Khi danh sách trả về ít hơn `referenceCount`, hệ thống tự động gọi phân trang `GET /paper/arXiv:<id>/references?limit=1000` đến hết con trỏ `next`. Biểu thức chính quy nhận diện đầy đủ cả định dạng mã arXiv cũ trước năm 2007 (ví dụ `hep-th/9901001`) và chỉ giữ `publicationDate` đúng định dạng `YYYY-MM-DD`. Các bài báo mới chưa kịp lập chỉ mục trên Semantic Scholar (S2) được trích xuất bổ sung từ tệp `.bib`/`.bbl` thực tế trong bài (`bib_fallback`).

            ## 2. Thống kê mật độ trích dẫn và độ đầy đủ của các trường thông tin
            """),
            plot_cell(COMMON_CELL),
            plot_cell(r"""
            df_ref_kpi = pd.DataFrame([
                ("Bài báo có kết quả S2 xác minh hoàn chỉnh (success và empty)", f"{fmt_int(m1['verified_reference_papers'])} / 25.000", fmt_pct(m1["verified_reference_papers"] / scope["papers"], 2, True)),
                ("Bài báo có dữ liệu tham khảo hợp lệ (gồm cả partial và bib_fallback)", f"{fmt_int(m1['verified_reference_papers'] + m1['reference_status'].get('partial', 0) + m1['reference_status'].get('bib_fallback', 0))} / 25.000", fmt_pct((m1["verified_reference_papers"] + 93 + 14) / scope["papers"], 2, True)),
                ("Số trích dẫn trung bình mỗi bài đã xác minh (tầng trung gian)", f"{fmt_num(m1['mean_references_verified_papers'], 2)} trích dẫn/bài", f"Tổng {fmt_int(m1['working_reference_rows'])} dòng (0 mồ côi)"),
                ("Số trích dẫn có đích arXiv trung bình mỗi bài (bảng references)", f"{fmt_num(m1['arxiv_reference_rows'] / scope['papers'], 2)} cạnh arXiv/bài", f"{fmt_int(m1['arxiv_reference_rows'])} cạnh ({fmt_pct(m1['arxiv_reference_rows']/m1['working_reference_rows'], 2, True)})"),
            ], columns=["Chỉ tiêu trích dẫn M1", "Kết quả đo", "Tỷ lệ / Quy mô"])
            display(style_table(df_ref_kpi, caption="Bảng 3.1. Độ phủ và số lượng tài liệu tham khảo trung bình trên 25.000 bài báo."))

            rs = pd.Series(m1["reference_status"]).sort_values(ascending=False)
            rs_vi = {
                "success": "Đủ danh sách tham khảo (success)",
                "empty": "Xác nhận 0 tham khảo trên S2 (empty)",
                "bib_pending": "Tạm trích từ .bib/.bbl do giới hạn 429 cuối phiên",
                "api_error": "Lỗi tạm thời API hoặc hết lượt thử lại",
                "partial": "Lệch nhẹ bộ đếm referenceCount (partial)",
                "bib_fallback": "S2 trả 404, trích xuất từ .bib/.bbl",
                "not_indexed": "S2 trả 404 và bài chỉ có PDF (not_indexed)",
            }
            df_rs = pd.DataFrame({
                "Trạng thái thu thập": [rs_vi.get(str(k), str(k)) for k in rs.index],
                "Mã trạng thái": [str(k) for k in rs.index],
                "Số bài báo": rs.values,
                "Tỷ lệ (%)": 100.0 * rs.values / scope["papers"],
            })
            display(style_table(
                df_rs,
                caption="Bảng 3.2. Phân bố trạng thái truy vấn Semantic Scholar trên 25.000 bài báo.",
                int_cols=["Số bài báo"],
                pct_cols=["Tỷ lệ (%)"],
            ))

            miss_r = pd.Series(m1["references_missing_fraction"])
            df_miss_r = pd.DataFrame({
                "Trường dữ liệu (tầng trung gian)": [str(k) for k in miss_r.index],
                "Có dữ liệu (%)": (1.0 - miss_r.values) * 100.0,
                "Khuyết (%)": miss_r.values * 100.0,
            })
            display(style_table(
                df_miss_r,
                caption="Bảng 3.3. Tỷ lệ có dữ liệu của từng trường trên 976.351 dòng trích dẫn.",
                pct_cols=["Có dữ liệu (%)", "Khuyết (%)"],
            ))

            fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(10.4, 3.8), gridspec_kw={"width_ratios": [1.15, 1.0]})
            y1 = np.arange(len(df_rs))
            ax1.barh(y1, df_rs["Số bài báo"].to_numpy(dtype=float), color=BOOK_PALETTE["navy"], height=0.55)
            ax1.set_yticks(y1)
            ax1.set_yticklabels([str(v) for v in df_rs["Mã trạng thái"]])
            ax1.invert_yaxis()
            ax1.set_xscale("symlog", linthresh=30)
            ax1.set_xlim(0, 80000)
            ax1.grid(axis="x")
            ax1.set_xlabel("Số bài báo (thang logarit đối xứng)")
            ax1.set_title("Hình 3.1a. Trạng thái S2 theo bài báo")
            for i_r, v_r in enumerate(df_rs["Số bài báo"]):
                ax1.text(float(v_r) * 1.16 + 1.5, i_r, fmt_int(v_r), va="center", fontsize=8.0)

            y2 = np.arange(len(df_miss_r))
            ax2.barh(y2, df_miss_r["Có dữ liệu (%)"].to_numpy(dtype=float), color=BOOK_PALETTE["steel"], height=0.52)
            ax2.set_yticks(y2)
            ax2.set_yticklabels([str(v) for v in df_miss_r["Trường dữ liệu (tầng trung gian)"]])
            ax2.invert_yaxis()
            ax2.set_xlim(0, 116)
            ax2.grid(axis="x")
            ax2.set_xlabel("Tỷ lệ có dữ liệu (%)")
            ax2.set_title("Hình 3.1b. Độ đầy đủ trường trên 976.351 dòng")
            for i_m, v_m in enumerate(df_miss_r["Có dữ liệu (%)"]):
                ax2.text(float(v_m) + 1.5, i_m, fmt_pct(v_m), va="center", fontsize=8.0)
            plt.tight_layout()
            plt.show()
            """),
            md("""
            ```{note}
            **Giải thích nguyên nhân thực tế của các trạng thái và trường khuyết:**
            - **3.245 bài `empty` (12,98%) và 18 bài HTTP 404**: Phát sinh do độ trễ bóc tách tài liệu tham khảo từ PDF của Semantic Scholar đối với các bản thảo mới nộp cuối năm 2024 và đầu năm 2025.
            - **93 bài `partial` (0,37%)**: Xảy ra khi chỉ số `referenceCount` nội bộ của API lớn hơn danh sách trả về thực tế từ 1 đến 2 mục dù đã duyệt hết các trang (`next = null`); hệ thống giữ nguyên các mục thu được và đánh dấu `partial` để đảm bảo tính minh bạch.
            - **Trường `ref_arxiv_id` đạt 46,72% (456.149/976.351 dòng)**: Hơn một nửa tài liệu được trích dẫn là sách chuyên khảo, tiêu chuẩn kỹ thuật hoặc bài đăng tạp chí/kỷ yếu không có bản thảo trên arXiv.
            - **Xử lý `3` ca xung đột định danh trích dẫn (`reference_identity_conflicts_count = 3`)**: Phát hiện 3 trường hợp bản ghi Semantic Scholar cùng trỏ tới một mã arXiv đích nhưng sai khác nhẹ chuỗi siêu dữ liệu giữa các lượt gọi; bước chuẩn hóa khóa chính `(arxiv_id, ref_arxiv_id)` hợp nhất về một cạnh duy nhất không trùng lặp.
            ```
            """),
            ref_cell("M1", (
                "src/crawler/reference_scraper.py",
                "src/crawler/reference_batch.py",
                "src/crawler/reference_retry.py",
                "src/crawler/enrich_references.py",
                "src/crawler/observations.py",
            )),
        ]

    def ch04():
        return [
            md("""
            # 1.4. Mô hình dữ liệu 5 bảng và kiểm chuẩn toàn cục

            ## 1. Cấu trúc bảng dữ liệu và cơ chế kiểm chuẩn ngoài bộ nhớ bằng SQLite

            Hệ thống tách riêng tầng trung gian nội bộ (`working`) với 5 bảng Parquet chuẩn hóa xuyên suốt Milestone 1 và Milestone 2 (`papers`, `references`, `elements`, `hierarchy`, `bibtex`). Trên quy mô 25.000 bài báo (41.498 phiên bản), công cụ `src/parser/validation.py` xây dựng chỉ mục khóa trên đĩa bằng SQLite để kiểm tra tính duy nhất của khóa chính, toàn vẹn khóa ngoại xuyên bảng, tính duy nhất của nút gốc `document` và tính phi chu trình (DAG) cho từng phiên bản với mức tiêu thụ RAM thấp và ổn định.
            """),
            plot_cell(COMMON_CELL),
            plot_cell(r"""
            for name, rows in m1["schemas"].items():
                df_sc = pd.DataFrame(rows).rename(columns={"column": "Tên cột", "name": "Tên cột", "type": "Kiểu dữ liệu PyArrow", "nullable": "Cho phép rỗng"})
                display(style_table(df_sc, caption=f"Cấu trúc cột chuẩn của bảng {name}."))

            row_summary = pd.DataFrame([
                {"Giai đoạn": "M1", "Tên bảng": "papers", "Số bản ghi": scope["papers"], "Khóa chính và ràng buộc kiểm chuẩn": "Khóa (arxiv_id); không trùng lặp chéo giữa 5 thành viên"},
                {"Giai đoạn": "M1", "Tên bảng": "references", "Số bản ghi": m1["arxiv_reference_rows"], "Khóa chính và ràng buộc kiểm chuẩn": "Khóa (arxiv_id, ref_arxiv_id); 0 trích dẫn mồ côi, giữ cả mã trước 2007"},
                {"Giai đoạn": "M2", "Tên bảng": "elements", "Số bản ghi": m2["rows"]["elements"], "Khóa chính và ràng buộc kiểm chuẩn": "Khóa (element_id); khử trùng mã băm SHA-256 xuyên phiên bản (-35,04%)"},
                {"Giai đoạn": "M2", "Tên bảng": "hierarchy", "Số bản ghi": m2["rows"]["hierarchy"], "Khóa chính và ràng buộc kiểm chuẩn": "Khóa (arxiv_id, version, element_id, parent_id); cây DAG 1 gốc, 0 chu trình"},
                {"Giai đoạn": "M2", "Tên bảng": "bibtex", "Số bản ghi": m2["rows"]["bibtex"], "Khóa chính và ràng buộc kiểm chuẩn": "Khóa (arxiv_id, citation_key); hợp nhất trường và đồng bộ khóa trích dẫn (-35,83%)"},
            ])
            display(style_table(
                row_summary,
                caption="Bảng 4.1. Quy mô 5 bảng dữ liệu hợp nhất (tổng cộng 39.196.741 bản ghi ở M1 và M2).",
                int_cols=["Số bản ghi"],
            ))

            df_val = pd.DataFrame([
                ("Toàn vẹn cấu trúc và khóa ngoại 5 bảng (structural_valid)", str(m2["structural_valid"]), "0 lỗi khóa chính, khóa ngoại, gốc document hoặc chu trình"),
                ("Độ phủ phiên bản từ M1 sang M2 (kỳ vọng so với ghi nhận)", f"{fmt_int(scope['versions'])} / {fmt_int(scope['versions'])}", f"missing_versions = {m2['missing_versions']} (độ phủ 100,00%)"),
                ("Bài báo trùng lặp / trích dẫn mồ côi sau hợp nhất", f"{m1['duplicate_publications_removed']} / {m1['orphan_references_count']}", "Xác minh bảo toàn khóa trên toàn bộ 5 phân vùng"),
                ("Số lỗi cấu trúc phát hiện bởi validate_project", str(len(m2["validation_errors"])), "Đối soát toàn cục bằng chỉ mục SQLite trên đĩa"),
            ], columns=["Hạng mục kiểm chuẩn", "Kết quả", "Chi tiết xác minh"])
            display(style_table(df_val, caption="Bảng 4.2. Kết quả kiểm chuẩn toàn cục validate_project trên 25.000 bài báo."))

            fig, ax = plt.subplots(figsize=(9.4, 3.1))
            y = np.arange(len(row_summary))
            cols_t = [BOOK_PALETTE["navy"] if g == "M1" else BOOK_PALETTE["steel"] for g in row_summary["Giai đoạn"]]
            ax.barh(y, row_summary["Số bản ghi"].to_numpy(dtype=float), color=cols_t, height=0.54)
            ax.set_yticks(y)
            ax.set_yticklabels([f"{r['Tên bảng']} ({r['Giai đoạn']})" for r in row_summary.to_dict("records")])
            ax.invert_yaxis()
            ax.set_xscale("log")
            ax.set_xlim(1e4, 8e7)
            ax.grid(axis="x")
            ax.set_xlabel("Số bản ghi (thang logarit cơ số 10)")
            ax.set_title("Hình 4.1. Quy mô 5 bảng dữ liệu chuẩn hóa M1 và M2 (39,20 triệu dòng)")
            for i_t, v_t in enumerate(row_summary["Số bản ghi"]):
                ax.text(float(v_t) * 1.18, i_t, fmt_int(v_t), va="center", fontsize=8.2)
            plt.tight_layout()
            plt.show()
            """),
            ref_cell("M1+M2", (
                "src/crawler/storage.py",
                "src/crawler/merge_shards.py",
                "src/parser/storage.py",
                "src/parser/validation.py",
                "tools/m2_team_consolidator.py",
            )),
        ]

    def ch05():
        return [
            md("""
            # 1.5. Đánh giá hiệu năng thu thập dữ liệu trên Google Colab chỉ dùng CPU

            ## 1. Môi trường đo và 7 chỉ số hiệu năng bắt buộc của Milestone 1

            Toàn bộ 6 phiên thu thập của 5 thành viên (gồm 4 phiên chạy trọn vẹn 5.000 bài và cặp phiên chạy gốc 4.425 bài kèm phiên `--resume` hoàn tất 5.000 bài của thành viên TRI) đều thực thi trên máy ảo Google Colab tiêu chuẩn chỉ dùng CPU (`is_google_colab = True`, `cpu_only = True`, 2 vCPU, tổng RAM 12.975,52 MiB). Bộ đo `ResourceProfiler` lấy mẫu cây tiến trình mỗi 0,5 giây (kèm đối chiếu `ru_maxrss` từ nhân Linux) và ghi nhận dung lượng đĩa mỗi 30 giây.

            ```{note}
            **Quy ước đơn vị bộ nhớ nhị phân `MiB` và `GiB`:**
            Trong `src/crawler/profiler.py` (`BYTES_PER_MB = 1024**2 = 1.048.576`), mọi thông số bộ nhớ đều được chia theo cơ số nhị phân $1024^2$ byte (`MiB`). Các bảng dưới đây trình bày thống nhất theo đơn vị `MiB`, `GiB` và `byte`.
            ```
            """),
            plot_cell(COMMON_CELL),
            plot_cell(r"""
            ps = m1["performance_summary"]
            df_7m = pd.DataFrame([
                ("1. Thời gian xử lý 1 bài đơn lẻ (1 phiên bản, tuần tự lạnh / khấu hao lô)",
                 f"{fmt_num(ps['single_paper_cold_1ver_sec'], 2)}s (lạnh) | {fmt_num(ps['single_paper_amortized_1ver_sec'], 2)}s (khấu hao lô)",
                 "Đo đơn bài thực tế trên Google Colab chỉ dùng CPU đạt trung vị p50 từ 3,08 đến 4,82s (sát giới hạn nghỉ 3,0s của arXiv)"),
                ("2. Thời gian trung bình mỗi bài báo trên tập yêu cầu",
                 f"{fmt_num(ps['full_4shards_avg_sec_per_paper'], 4)}s/bài (4 phiên đầy đủ) | {fmt_num(ps['all_5members_avg_sec_per_paper'], 4)}s/bài (đủ 25.000 bài)",
                 f"Tổng thời gian thực 6 phiên = {fmt_num(ps['all_5members_wall_sec'], 1)}s ({fmt_num(ps['all_5members_wall_sec']/3600, 2)} giờ, trung bình {fmt_num(ps['all_5members_avg_sec_per_version'], 2)}s/phiên bản)"),
                ("3. Tổng thời gian khám phá danh mục",
                 f"{fmt_num(ps['discovery_4shards_sec'], 2)}s (4 phiên đầy đủ) | {fmt_num(ps['discovery_measured_total_sec'], 2)}s (cộng phiên chạy bù TRI)",
                 f"{fmt_int(ps['discovery_4shards_calls'])} lô Atom (~0,105s/bài, chiếm 1,30% tổng thời gian) và {fmt_num(ps['id_boundary_tri_resume_sec'], 2)}s dò biên tháng"),
                ("4. RAM đỉnh (bộ nhớ cực đại)",
                 f"{fmt_num(ps['peak_rss_mib'], 2)} MiB (hệ điều hành ru_maxrss: {fmt_num(ps['os_reported_peak_rss_mib'], 2)} MiB)",
                 "Chiếm 9,46% trên tổng dung lượng 12.975,52 MiB RAM của máy ảo Google Colab chỉ dùng CPU"),
                ("5. RAM trung bình gia quyền theo thời gian",
                 f"{fmt_num(ps['weighted_avg_rss_mib'], 2)} MiB",
                 f"Tính trên {fmt_int(ps['rss_total_samples_4shards'])} mẫu chu kỳ 0,5s (phiên chạy bù TRI đạt trung bình 625,73 MiB trên {fmt_int(ps['rss_samples_tri_resume'])} mẫu)"),
                ("6. Đĩa đỉnh yêu cầu trên 1 phiên Colab",
                 f"Từ {fmt_num(ps['tri_resume_sampled_peak_disk_bytes']/1024**3, 2)} đến {fmt_num(ps['max_member_end_disk_bytes']/1024**3, 2)} GiB",
                 f"Đỉnh lấy mẫu phiên chạy bù TRI: {fmt_int(ps['tri_resume_sampled_peak_disk_bytes'])} B; cuối phiên lớn nhất (TRIET): {fmt_int(ps['max_member_end_disk_bytes'])} B"),
                ("7. Dung lượng đầu ra cuối",
                 f"Nguồn TeX/Bib sạch: {fmt_num(ps['final_clean_corpus_bytes']/1024**3, 2)} GiB | Bảng chuẩn M1: {fmt_num(ps['final_course_export_total_bytes']/1048576, 2)} MiB",
                 f"Parquet tầng trung gian hợp nhất: {fmt_num(ps['final_merged_working_parquet_bytes']/1048576, 2)} MiB; papers (3,52 MiB) + references (74,23 MiB) = {fmt_int(ps['final_course_export_total_bytes'])} B"),
            ], columns=["Chỉ số hiệu năng bắt buộc (M1)", "Giá trị đo trên Google Colab chỉ dùng CPU", "Chi tiết kỹ thuật"])
            display(style_table(df_7m, caption="Bảng 5.1. Tổng hợp 7 chỉ số hiệu năng bắt buộc của trình thu thập Milestone 1 trên Google Colab chỉ dùng CPU."))
            """),
            plot_cell(r"""
            sess_m1 = pd.DataFrame(m1["colab_sessions_full"])
            view_s1 = pd.DataFrame({
                "Phiên chạy": sess_m1["session_label"],
                "Xử lý": sess_m1["processed_this_run"],
                "Lũy kế": sess_m1["completed_in_checkpoint"],
                "Thời gian (h)": sess_m1["runtime_sec"] / 3600.0,
                "Giây/bài": sess_m1["avg_sec_per_processed"],
                "RAM đỉnh (MiB)": sess_m1["peak_rss_mib"],
                "RAM trung bình (MiB)": sess_m1["avg_rss_mib"],
                "Đĩa cuối (GiB)": sess_m1["end_disk_bytes"] / (1024**3),
                "Lý do dừng": sess_m1["stop_reason"],
            })
            display(style_table(
                view_s1,
                caption="Bảng 5.2. Thông số vận hành của 6 phiên Google Colab chỉ dùng CPU ở giai đoạn Milestone 1.",
                int_cols=["Xử lý", "Lũy kế"],
            ))

            ph_raw = m1["phases_aggregated"]
            df_ph = pd.DataFrame([
                {
                    "Pha xử lý M1": str(k),
                    "Số lượt gọi": int(v["calls"]),
                    "Tổng giây cộng dồn": float(v["elapsed_sec"]),
                    "Tổng giờ": float(v["elapsed_sec"]) / 3600.0,
                    "Trung bình (s/lượt)": float(v["elapsed_sec"]) / max(int(v["calls"]), 1),
                }
                for k, v in ph_raw.items()
            ]).sort_values("Tổng giây cộng dồn", ascending=False)
            display(style_table(
                df_ph,
                caption="Bảng 5.3. Phân rã thời gian 12 pha xử lý M1 trên 4 phiên đầy đủ (tổng các pha gấp 1,115 lần thời gian thực nhờ chạy đa luồng gối đầu).",
                int_cols=["Số lượt gọi"],
            ))

            fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(10.4, 3.8))
            xs = np.arange(len(sess_m1))
            ax1.bar(xs, sess_m1["avg_sec_per_processed"].to_numpy(dtype=float), color=BOOK_PALETTE["navy"], width=0.54)
            ax1.axhline(ps["all_5members_avg_sec_per_paper"], color=BOOK_PALETTE["slate"], ls="--", lw=1.2,
                        label=f"Trung bình toàn nhóm ({fmt_num(ps['all_5members_avg_sec_per_paper'], 2)}s/bài)")
            ax1.set_xticks(xs)
            ax1.set_xticklabels([str(v) for v in sess_m1["session_label"]], rotation=20, ha="right")
            ax1.set_ylim(0, 11.5)
            ax1.grid(axis="y")
            ax1.set_ylabel("Giây / bài xử lý")
            ax1.set_title("Hình 5.1a. Tốc độ trung bình từng phiên M1")
            ax1.legend(fontsize=8.0)
            for idx_s, v_s in enumerate(sess_m1["avg_sec_per_processed"]):
                ax1.text(idx_s, float(v_s) + 0.22, f"{fmt_num(v_s, 2)}s", ha="center", fontsize=7.8)

            mem_s = sess_m1.dropna(subset=["peak_rss_mib"]).reset_index(drop=True)
            xm = np.arange(len(mem_s))
            wm = 0.34
            ax2.bar(xm - wm / 2, mem_s["avg_rss_mib"].to_numpy(dtype=float), wm, color=BOOK_PALETTE["steel"], label="RAM trung bình (MiB)")
            ax2.bar(xm + wm / 2, mem_s["peak_rss_mib"].to_numpy(dtype=float), wm, color=BOOK_PALETTE["navy"], label="RAM đỉnh (MiB)")
            ax2.set_xticks(xm)
            ax2.set_xticklabels([str(v) for v in mem_s["session_label"]], rotation=20, ha="right")
            ax2.set_ylim(0, 1480)
            ax2.grid(axis="y")
            ax2.set_ylabel("Bộ nhớ RAM (MiB)")
            ax2.set_title("Hình 5.1b. Tiêu thụ RAM trên Google Colab chỉ dùng CPU (< 10% trần 12,7 GiB)")
            ax2.legend(fontsize=8.0)
            for idx_m, r_m in mem_s.iterrows():
                ax2.text(idx_m + wm / 2, float(r_m["peak_rss_mib"]) + 25, fmt_num(r_m["peak_rss_mib"], 0), ha="center", fontsize=7.8)
            plt.tight_layout()
            plt.show()

            fig, ax = plt.subplots(figsize=(9.8, 3.9))
            ph_plot = df_ph.sort_values("Tổng giây cộng dồn", ascending=True)
            yp = np.arange(len(ph_plot))
            cols_p = [BOOK_PALETTE["steel"] if p == "discovery" else BOOK_PALETTE["navy"] for p in ph_plot["Pha xử lý M1"]]
            ax.barh(yp, ph_plot["Tổng giây cộng dồn"].to_numpy(dtype=float), color=cols_p, height=0.58)
            ax.set_yticks(yp)
            ax.set_yticklabels([str(v) for v in ph_plot["Pha xử lý M1"]])
            ax.set_xscale("log")
            ax.set_xlim(0.18, 6e5)
            ax.grid(axis="x")
            ax.set_xlabel("Tổng giây cộng dồn (thang logarit cơ số 10)")
            ax.set_title("Hình 5.2. Thời gian cộng dồn của 12 pha xử lý M1 (pha khám phá danh mục chiếm 2.094,9s)")
            for idx_p, r_p in enumerate(ph_plot.to_dict("records")):
                ax.text(max(float(r_p["Tổng giây cộng dồn"]), 0.22) * 1.18, idx_p,
                        f"{fmt_num(r_p['Tổng giây cộng dồn'], 1)}s ({fmt_int(r_p['Số lượt gọi'])} lượt)",
                        va="center", fontsize=7.9)
            plt.tight_layout()
            plt.show()
            """),
            ref_cell("M1", ("src/crawler/profiler.py", "src/crawler/benchmark_sessions.py", "tools/m1_colab_tri_resume.py")),
        ]

    def m2_overview():
        return [
            md("""
            # Tổng quan Milestone 2: Phân tích cấu trúc phân cấp, chuẩn hóa và khử trùng

            ## 1. Thực thi đồng nhất trên 25.000 bài báo bằng Google Colab chỉ dùng CPU

            Toàn bộ 25.000 bài báo (41.498 phiên bản) của 5 thành viên được chạy mới hoàn toàn từ đầu (`publications_reused = 0`, cùng phiên bản mã nguồn `code_hash = cf2de7a143c8...`) thông qua 5 phiên Google Colab tiêu chuẩn chỉ dùng CPU độc lập, sau đó hợp nhất và kiểm chuẩn toàn cục 5 bảng dữ liệu bằng [`tools/m2_team_consolidator.py`](https://github.com/NguyenQuocDat06-AI/arxiv-harvester/blob/main/tools/m2_team_consolidator.py).
            """),
            plot_cell(COMMON_CELL),
            plot_cell(r"""
            draw_pipeline_diagram(
                "Hình M2.0. Quy trình phân tích cấu trúc LaTeX, chuẩn hóa và khử trùng 2 tầng của Milestone 2",
                [
                    ("1. Gom tệp nguồn", "Xác định tệp gốc biên dịch\nĐối sánh tiêu đề M1 (1.706 bản)\nMở rộng \\input và \\include"),
                    ("2. Dựng cây phân cấp", "Tài liệu, mục, danh sách\nCâu, công thức, hình/bảng\nLoại tài liệu tham khảo, giữ phụ lục"),
                    ("3. Chuẩn hóa và BibTeX", "Đồng nhất ký hiệu toán học\nHợp nhất .bib, \\bibitem, .bbl\nĐổi khóa \\cite{} xuyên bản"),
                    ("4. Khử trùng và kiểm chuẩn", "Kho elements SHA-256 (-35,04%)\nHợp nhất bibtex (-35,83%)\nKiểm chuẩn SQLite DAG 0 lỗi"),
                ],
            )
            """),
            plot_cell(r"""
            tex_total = m2["versions_with_tex"]
            labels = [
                ("success", "Thành công hoàn toàn (success)", True),
                ("partial", "Phân tích bán phần (partial, giữ cây hợp lệ)", True),
                ("empty_no_tex", "Không có TeX (chỉ có PDF hoặc thiếu .tex)", False),
                ("error", "Lỗi cú pháp TeX nặng hoặc thiếu tệp gốc (error)", True),
                ("error_missing_source", "Thiếu nguồn từ M1 (169 HTTP 404 và 11 bản chờ)", False),
            ]
            rows_st = []
            for k, lbl, in_tex in labels:
                cnt = int(m2["status_counts"].get(k, 0))
                rows_st.append({
                    "Trạng thái phân tích": lbl,
                    "Số phiên bản": cnt,
                    "Tỷ lệ / 41.498 phiên bản (%)": 100.0 * cnt / scope["versions"],
                    "Tỷ lệ / 38.554 bản TeX (%)": (100.0 * cnt / tex_total) if in_tex else np.nan,
                })
            st_df = pd.DataFrame(rows_st)
            display(style_table(
                st_df,
                caption="Bảng M2.1. Phân bố trạng thái phân tích trên 41.498 phiên bản và trên 38.554 phiên bản có mã nguồn TeX (97,34% dựng được cây).",
                int_cols=["Số phiên bản"],
                pct_cols=["Tỷ lệ / 41.498 phiên bản (%)", "Tỷ lệ / 38.554 bản TeX (%)"],
            ))

            pm = pd.DataFrame(m2["per_member"])
            view_m2 = pd.DataFrame({
                "Thành viên": pm["member"],
                "Phiên bản": pm["versions"],
                "Có TeX": pm["tex_verified"],
                "Thành công": pm["success"],
                "Bán phần": pm["partial"],
                "Không TeX": pm["empty_no_tex"],
                "Lỗi": pm["error"],
                "Thành công / TeX": 100.0 * pm["tex_success_rate"],
                "Dựng cây / TeX": 100.0 * pm["tex_parsed_rate"],
                "Thời gian (s)": pm["runtime_sec"],
                "RAM đỉnh (MiB)": pm["peak_rss_mib"],
            })
            display(style_table(
                view_m2,
                caption="Bảng M2.2. Kết quả phân tích và thông số tài nguyên trên Google Colab chỉ dùng CPU của 5 thành viên.",
                int_cols=["Phiên bản", "Có TeX", "Thành công", "Bán phần", "Không TeX", "Lỗi"],
                pct_cols=["Thành công / TeX", "Dựng cây / TeX"],
            ))

            dd_rows = []
            for k, name_vi in [("elements", "Phần tử cấu trúc (elements)"), ("bibtex", "Mục tài liệu tham khảo (bibtex)")]:
                info = m2["deduplication"][k]
                dd_rows.append({
                    "Bảng dữ liệu": name_vi,
                    "Trước khử trùng": int(info["before"]),
                    "Sau khử trùng (duy nhất)": int(info["after"]),
                    "Số bản sao loại bỏ": int(info["before"] - info["after"]),
                    "Tỷ lệ giảm (%)": 100.0 * float(info["reduction_rate"]),
                })
            display(style_table(
                pd.DataFrame(dd_rows),
                caption="Bảng M2.3. Hiệu quả khử trùng hai tầng xuyên phiên bản trên 25.000 bài báo.",
                int_cols=["Trước khử trùng", "Sau khử trùng (duy nhất)", "Số bản sao loại bỏ"],
                pct_cols=["Tỷ lệ giảm (%)"],
            ))

            fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(10.4, 3.8), gridspec_kw={"width_ratios": [1.18, 1.0]})
            y1 = np.arange(len(st_df))
            c1 = ["#1B365D", "#3B6E8C", "#94A3B8", "#64748B", "#CBD5E1"]
            ax1.barh(y1, st_df["Số phiên bản"].to_numpy(dtype=float), color=c1, height=0.55)
            ax1.set_yticks(y1)
            ax1.set_yticklabels(["Thành công", "Bán phần", "Chỉ có PDF", "Lỗi cú pháp", "Thiếu nguồn M1"])
            ax1.invert_yaxis()
            ax1.set_xlim(0, 44000)
            ax1.grid(axis="x")
            ax1.set_xlabel("Số phiên bản")
            ax1.set_title("Hình M2.1a. Kết quả trên 41.498 phiên bản")
            for idx_r, r in enumerate(st_df.to_dict("records")):
                ax1.text(float(r["Số phiên bản"]) + 450, idx_r,
                         f"{fmt_int(r['Số phiên bản'])} ({fmt_pct(r['Tỷ lệ / 41.498 phiên bản (%)'])})",
                         va="center", fontsize=8.0)

            y2 = np.arange(len(pm))
            tot_v = pm["versions"].to_numpy(dtype=float)
            s_p = 100.0 * pm["success"].to_numpy(dtype=float) / tot_v
            p_p = 100.0 * pm["partial"].to_numpy(dtype=float) / tot_v
            e_p = 100.0 * pm["empty_no_tex"].to_numpy(dtype=float) / tot_v
            err_p = 100.0 * (pm["error"].to_numpy(dtype=float) + pm["error_missing_source"].to_numpy(dtype=float)) / tot_v
            ax2.barh(y2, s_p, color="#1B365D", height=0.54, label="Thành công")
            ax2.barh(y2, p_p, left=s_p, color="#3B6E8C", height=0.54, label="Bán phần")
            ax2.barh(y2, e_p, left=s_p + p_p, color="#94A3B8", height=0.54, label="Không TeX")
            ax2.barh(y2, err_p, left=s_p + p_p + e_p, color="#CBD5E1", height=0.54, label="Lỗi / 404")
            ax2.set_yticks(y2)
            ax2.set_yticklabels([str(v) for v in pm["member"]])
            ax2.invert_yaxis()
            ax2.set_xlim(0, 100)
            ax2.set_xlabel("Tỷ trọng phiên bản (%)")
            ax2.set_title("Hình M2.1b. Độ đồng đều giữa 5 phân vùng")
            ax2.legend(ncol=4, fontsize=7.6, loc="lower center", bbox_to_anchor=(0.5, -0.28), frameon=False)
            for i_m, sp in enumerate(s_p):
                ax2.text(sp / 2, i_m, fmt_pct(sp, 1), ha="center", va="center", color="white", fontsize=7.9, fontweight="bold")
            plt.tight_layout()
            plt.show()
            """),
            ref_cell("M2", ("src/parser/main.py", "src/parser/statistics.py", "tools/m2_colab_runner.py", "tools/m2_team_consolidator.py")),
        ]

    def ch06():
        return [
            md(r"""
            # 2.1. Gom tệp nguồn đa tệp và dựng cây cấu trúc phân cấp

            ## 1. Xác định tệp gốc biên dịch và mở rộng `\input` / `\include`

            - **Phân giải tệp gốc khi có nhiều ứng viên (`gather.py`)**: Sau khi loại bỏ chú thích `%` (có bảo vệ ký tự thoát `\%`, `\verb|...|` và các môi trường nguyên văn như `verbatim`, `lstlisting`, `minted`), trình quét tìm các tệp chứa `\documentclass` hoặc `\documentstyle`. Khi một gói nguồn có nhiều tệp ứng viên (ví dụ đi kèm `supplement.tex` hoặc `rebuttal.tex`), hệ thống xét theo thứ tự: cấu hình [`configs/parser_roots.json`](https://github.com/NguyenQuocDat06-AI/arxiv-harvester/blob/main/configs/parser_roots.json), ứng viên duy nhất, và sau cùng là đối sánh độ trùng khớp từ khóa trong `\title{...}` với tiêu đề bài báo ở M1 (giúp xác định đúng tệp gốc cho 1.706 phiên bản đa tệp).
            - **Quy tắc dựng cây phân cấp (`hierarchy.py`)**: Cây bắt đầu từ nút gốc `document`, phân nhánh xuống `chapter`/`section`/`subsection`..., `paragraph`, `list` và `item`, cùng ba loại nút lá nội dung là `sentence`, `block_formula` và `figure` (gộp chung `figure`, `figure*`, `table`, `table*`). Khi gặp đề mục tài liệu tham khảo (`References`, `Bibliography`), biến trạng thái `skip_level` loại bỏ phần danh mục tham khảo khỏi cây nội dung nhưng tự động khôi phục khi gặp đề mục ngang cấp hoặc `\appendix` ở phía sau, nhờ đó giữ đầy đủ `Acknowledgements` và `Appendix`.

            ## 2. Minh họa trực tiếp quá trình gom tệp và dựng cây phân cấp từ mã nguồn
            """),
            plot_cell(COMMON_CELL),
            demo_code(r'''
            import tempfile
            from collections import defaultdict
            from parser.gather import gather
            from parser.hierarchy import parse_hierarchy

            main_tex = r"""\documentclass{article}
            \title{Demo Multi-file Paper}
            \begin{document}
            % \input{ignored_comment}
            \input{sections/intro}
            \section*{Acknowledgements}
            We thank the team.
            \appendix
            \section{Appendix Proof}
            Extra proof detail.
            \section*{References}
            \begin{thebibliography}{9}
            \bibitem{k1} A. Author. Title. 2020.
            \end{thebibliography}
            \end{document}"""

            intro_tex = r"""\section{Introduction}
            First sentence with Fig. 1 and value 3.14.
            \begin{itemize}\item First point.\item Second point.\end{itemize}
            \begin{align}x + y = z\end{align}
            \begin{table}[htpb]\centering\begin{tabular}{cc}\toprule A & B \\ \midrule 1 & 2 \\ \bottomrule\end{tabular}\end{table}
            """

            with tempfile.TemporaryDirectory() as tmp:
                root = Path(tmp)
                (root / "sections").mkdir()
                (root / "main.tex").write_text(main_tex, encoding="utf-8")
                (root / "sections/intro.tex").write_text(intro_tex, encoding="utf-8")
                (root / "redundant.tex").write_text("Ignored standalone file.", encoding="utf-8")
                g = gather(root)
                tree = parse_hierarchy(g.text)

            df_ast = pd.DataFrame([
                {"node_id": n.node_id, "parent_id": -1 if n.parent_id is None else n.parent_id, "kind": n.kind, "content": n.content[:85]}
                for n in tree.nodes
            ])
            display(style_table(df_ast, caption="Bảng 6.1. Danh sách nút cây cấu trúc trích xuất từ bài báo đa tệp minh họa (bỏ qua tệp rời redundant.tex và mục References).", int_cols=["node_id", "parent_id"]))

            children = defaultdict(list)
            by_id = {n.node_id: n for n in tree.nodes}
            for n in tree.nodes:
                if n.parent_id is not None:
                    children[n.parent_id].append(n.node_id)

            pos, leaf_cursor = {}, [0]
            def _layout_ast(nid: int, depth: int = 0) -> float:
                ch = children.get(nid, [])
                if not ch:
                    y = -float(leaf_cursor[0])
                    leaf_cursor[0] += 1
                else:
                    ys = [_layout_ast(c, depth + 1) for c in ch]
                    y = sum(ys) / len(ys)
                pos[nid] = (depth, y)
                return y
            _layout_ast(0)

            fig, ax = plt.subplots(figsize=(10.2, 5.2))
            x_step = 2.35
            for nid, (d, y) in pos.items():
                x = d * x_step
                for cid in children.get(nid, []):
                    cd, cy = pos[cid]
                    ax.plot([x + 1.86, cd * x_step - 0.02], [y, cy], color="#94A3B8", lw=1.0, zorder=1)
                n = by_id[nid]
                snippet = n.content.replace("\n", " ").strip()
                snippet = (snippet[:24] + "...") if len(snippet) > 25 else snippet
                label = f"[{n.node_id}] {n.kind}\n{snippet}"
                is_leaf = n.kind in ("sentence", "block_formula", "figure")
                bg = "#EDF2F7" if is_leaf else "#FFFFFF"
                ec = "#3B6E8C" if is_leaf else "#1B365D"
                ax.add_patch(Rectangle((x, y - 0.35), 1.86, 0.70, facecolor=bg, edgecolor=ec, lw=0.95, zorder=2))
                ax.text(x + 0.93, y, label, ha="center", va="center", color="#1E293B", fontsize=7.4, zorder=3)

            max_d = max(d for d, _ in pos.values())
            ax.set_xlim(-0.15, (max_d + 1) * x_step)
            ax.set_ylim(-leaf_cursor[0] + 0.2, 0.8)
            ax.axis("off")
            ax.set_title("Hình 6.1. Sơ đồ cây phân cấp sinh tự động từ đối tượng tree.nodes", pad=8)
            plt.tight_layout()
            plt.show()
            '''),
            md("""
            ## 3. Thống kê chọn tệp gốc, so sánh tập thử nghiệm 250 bài và phân bố 15.006.000 phần tử
            """),
            plot_cell(r"""
            gs = m2["gathering_stats"]
            rs_df = pd.DataFrame([
                {"Cơ chế chọn tệp gốc biên dịch": str(k), "Số phiên bản TeX": int(v), "Tỷ lệ / 38.554 bản TeX (%)": 100.0 * v / m2["versions_with_tex"]}
                for k, v in gs["root_selection"].items()
            ])
            display(style_table(
                rs_df,
                caption=f"Bảng 6.2. Phân bố cơ chế xác định tệp gốc trên 38.554 phiên bản TeX (nhiều nhất {gs['max_comp_files']} tệp .tex trong một phiên bản).",
                int_cols=["Số phiên bản TeX"],
                pct_cols=["Tỷ lệ / 38.554 bản TeX (%)"],
            ))

            pv = m2["pilot_v1_vs_v2"]
            all_st_keys = ["success", "partial", "empty_no_tex", "error", "error_missing_source"]
            comp = pd.DataFrame([
                {
                    "Trạng thái": k,
                    "Thử nghiệm v1 (trước cải tiến)": int(pv["v1"]["status_counts"].get(k, 0)),
                    "Thử nghiệm v2 (sau cải tiến)": int(pv["v2"]["status_counts"].get(k, 0)),
                    "Chênh lệch": int(pv["v2"]["status_counts"].get(k, 0)) - int(pv["v1"]["status_counts"].get(k, 0)),
                }
                for k in all_st_keys
            ])
            display(style_table(
                comp,
                caption="Bảng 6.3. Kết quả đối chứng trên tập thử nghiệm 250 bài (536 phiên bản) trước và sau khi bổ sung xử lý ngoại lệ LaTeX (giảm 80,0% số phiên bản lỗi).",
                int_cols=["Thử nghiệm v1 (trước cải tiến)", "Thử nghiệm v2 (sau cải tiến)", "Chênh lệch"],
            ))

            fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(10.4, 3.8))
            xp = np.arange(len(comp))
            wp = 0.35
            ax1.bar(xp - wp / 2, comp["Thử nghiệm v1 (trước cải tiến)"].to_numpy(dtype=float), wp, color=BOOK_PALETTE["slate"], label="Thử nghiệm v1 (72,6% thành công)")
            ax1.bar(xp + wp / 2, comp["Thử nghiệm v2 (sau cải tiến)"].to_numpy(dtype=float), wp, color=BOOK_PALETTE["navy"], label="Thử nghiệm v2 (83,9% thành công)")
            ax1.set_xticks(xp)
            ax1.set_xticklabels(["Thành công", "Bán phần", "Không TeX", "Lỗi", "HTTP 404"])
            ax1.set_ylim(0, 470)
            ax1.grid(axis="y")
            ax1.legend(fontsize=8.0)
            ax1.set_ylabel("Số phiên bản")
            ax1.set_title("Hình 6.2a. So sánh tập thử nghiệm 250 bài (lỗi giảm từ 70 xuống 14)")
            for idx_c, r_c in comp.iterrows():
                ax1.text(idx_c + wp / 2, float(r_c["Thử nghiệm v2 (sau cải tiến)"]) + 8, str(r_c["Thử nghiệm v2 (sau cải tiến)"]),
                         ha="center", fontsize=7.8)

            diag_s = pd.Series(m2["diagnostic_categories"]).sort_values(ascending=True)
            yd = np.arange(len(diag_s))
            ax2.barh(yd, diag_s.to_numpy(dtype=float), color=BOOK_PALETTE["steel"], height=0.55)
            ax2.set_yticks(yd)
            ax2.set_yticklabels([str(k) for k in diag_s.index], fontsize=8.2)
            ax2.set_xlim(0, float(diag_s.max()) * 1.25)
            ax2.grid(axis="x")
            ax2.set_xlabel("Số phiên bản ghi nhận cảnh báo")
            ax2.set_title("Hình 6.2b. Phân nhóm cảnh báo trên 41.498 phiên bản")
            for idx_d, v_d in enumerate(diag_s.values):
                ax2.text(float(v_d) + 90, idx_d, fmt_int(v_d), va="center", fontsize=7.9)
            plt.tight_layout()
            plt.show()
            """),
            plot_cell(r"""
            if "element_kind_counts" in m2:
                ek = pd.Series(m2["element_kind_counts"])
                df_ek = pd.DataFrame({
                    "Loại phần tử cấu trúc (kind)": [str(k) for k in ek.index],
                    "Số phần tử duy nhất": ek.values,
                    "Tỷ trọng (%)": 100.0 * ek.values / ek.sum(),
                })
                display(style_table(
                    df_ek,
                    caption="Bảng 6.4. Phân bố 13 loại nút cấu trúc trên tổng số 15.006.000 phần tử của bảng elements.",
                    int_cols=["Số phần tử duy nhất"],
                    pct_cols=["Tỷ trọng (%)"],
                ))
                fig, ax = plt.subplots(figsize=(9.6, 3.9))
                ek_sorted = df_ek.sort_values("Số phần tử duy nhất", ascending=True)
                yk = np.arange(len(ek_sorted))
                ax.barh(yk, ek_sorted["Số phần tử duy nhất"].to_numpy(dtype=float), color=BOOK_PALETTE["navy"], height=0.58)
                ax.set_yticks(yk)
                ax.set_yticklabels([str(v) for v in ek_sorted["Loại phần tử cấu trúc (kind)"]])
                ax.set_xscale("symlog", linthresh=100)
                ax.set_xlim(0, 3e7)
                ax.grid(axis="x")
                ax.set_xlabel("Số phần tử duy nhất sau khử trùng (thang logarit đối xứng)")
                ax.set_title("Hình 6.3. Phân bố 13 loại phần tử trong bảng elements (15.006.000 dòng)")
                for i_k, r_k in enumerate(ek_sorted.to_dict("records")):
                    ax.text(float(r_k["Số phần tử duy nhất"]) * 1.15 + 2, i_k,
                            f"{fmt_int(r_k['Số phần tử duy nhất'])} ({fmt_pct(r_k['Tỷ trọng (%)'])})",
                            va="center", fontsize=7.9)
                plt.tight_layout()
                plt.show()
            """),
            ref_cell("M2", (
                "src/parser/gather.py",
                "src/parser/latex.py",
                "src/parser/hierarchy.py",
                "src/parser/main.py",
                "configs/parser_roots.json",
            )),
        ]

    def ch07():
        m2_sum = (summary or {}).get("m2") or {}
        unresolved_cites_txt = vn_int(m2_sum.get("unresolved_cites", 40179))
        bib_conflicts_txt = vn_int(m2_sum.get("bibliography_conflicts", 64021))
        return [
            md(r"""
            # 2.2. Chuẩn hóa văn bản, ký hiệu toán học và khử trùng xuyên phiên bản

            ## 1. Quy tắc làm sạch LaTeX và đồng nhất biểu thức toán (`normalize.py`)

            - **Gỡ lệnh trình bày và giữ nguyên ngữ nghĩa**: Bóc đệ quy các lệnh định dạng chữ (`\textbf`, `\emph`, `\caption`, `\footnote`...) để lấy phần nội dung văn bản; đổi `\href{url}{text}` thành `text (url)`; loại bỏ các lệnh căn chỉnh bố cục thuần túy (`\centering`, `\toprule`, `\midrule`, `\bottomrule`, `\vspace`, `\label`...) và chuẩn hóa bảng mã Unicode về dạng `NFC`.
            - **Đồng nhất ký hiệu toán học**: Giữ nguyên khoảng trắng bên trong `\text{...}` và `\mbox{...}`, rút gọn khoảng trắng thừa quanh toán tử để tăng tỷ lệ khớp mã băm giữa các phiên bản, đưa toàn bộ công thức nội dòng (`$...$`, `\(...\)`) về `$...$` và đưa toàn bộ công thức khối (`$$...$$`, `\[...\]`, `equation*`, `align`, `gather`, `multline`...) về `\begin{equation}...\end{equation}`.

            ## 2. Khử trùng hai tầng xuyên phiên bản (`bibliography.py` và `deduplicate.py`)

            - **Tầng 1: Hợp nhất mục tham khảo và đồng bộ khóa `\cite{}`**: Ghép nối các mục từ `.bib`, `\bibitem` và tệp `.bbl` dựa trên định danh (`doi`, `eprint` arXiv) hoặc cặp khóa chuẩn hóa `(title, authors)`, hợp nhất đầy đủ các trường thông tin từ mọi phiên bản và cập nhật lại toàn bộ lệnh `\cite{}` (bao gồm cả lệnh nằm trong công thức toán) về một khóa đại diện duy nhất.
            - **Tầng 2: Kho phần tử `elements` dùng chung theo mã băm SHA-256**: Sau khi chuẩn hóa văn bản và đồng bộ khóa trích dẫn, mỗi phần tử được tính mã băm theo bộ ba `(arxiv_id, kind, normalized_content)` để lưu đúng một bản duy nhất trong bảng `elements`, trong khi cấu trúc cây của từng phiên bản được biểu diễn bằng các cạnh `(version, element_id, parent_id)` trong bảng `hierarchy`.
            """),
            plot_cell(COMMON_CELL),
            demo_code(r'''
            from parser.normalize import normalize
            from parser.bibliography import parse_bibitems, parse_bibtex, unify_entries
            from parser.hierarchy import parse_hierarchy
            from parser.deduplicate import deduplicate

            norm_samples = [
                ("Lệnh định dạng chữ, \\href và \\cite", r"We follow \textbf{Vaswani et al.} \href{https://arxiv.org/abs/1706.03762}{\emph{Transformer}} \cite{vit_transformer}.", "sentence"),
                ("Bảng biểu và xóa lệnh kẻ khung trang trí", r"\centering\begin{tabular}{cc}\toprule A & B \\ \midrule 1 & 2 \\ \bottomrule\end{tabular}", "figure"),
                ("Đồng nhất công thức nội dòng và toán tử", r"Given \( a + b = c \) and $x_1 + x_2 = y$.", "sentence"),
                ("Đồng nhất công thức khối và bảo vệ \\text{}", r"E = m c^2 + p c \quad \text{in Eq.} ~ \cite{vit_transformer}", "block_formula"),
            ]
            df_norm = pd.DataFrame([
                {
                    "Trường hợp minh họa": name,
                    "Đầu vào LaTeX gốc": raw,
                    "Đầu ra sau chuẩn hóa và đổi khóa": normalize(raw, {"vit_transformer": "vaswani2017"}, kind=k),
                }
                for name, raw, k in norm_samples
            ])
            display(style_table(df_norm, caption="Bảng 7.1. Đối chiếu đầu vào LaTeX gốc và kết quả sau chuẩn hóa bằng hàm normalize()."))

            v1_tex = r"""\documentclass{article}\title{Citation Demo v1}\begin{document}
            \section{Introduction}
            We study \(a + b = c\) following \textbf{Vaswani et al.} \cite{vaswani2017}.
            \begin{thebibliography}{9}
            \bibitem{vaswani2017} A. Vaswani and N. Shazeer.\newblock Attention Is All You Need.\newblock 2017.
            \end{thebibliography}\end{document}"""

            v2_tex = r"""\documentclass{article}\title{Citation Demo v2}\begin{document}
            \section{Background and Model}
            We study $a+b=c$ following {Vaswani et al.} \cite{vit_transformer}.
            \begin{align*}E = m c^2 + p c \quad \text{in Eq.} ~ \cite{vit_transformer}\end{align*}
            \end{document}"""
            v2_bib = r"""@article{vit_transformer,
              author = {A. Vaswani and N. Shazeer},
              title = {Attention Is All You Need},
              year = {2017},
              doi = {10.5555/3295222.3295349}
            }"""

            v3_tex = r"""\documentclass{article}\title{Citation Demo v3}\begin{document}
            \section{Background and Model}
            We study $a + b = c$ following \emph{Vaswani et al.} \cite{vit_transformer}.
            \[ E=m c^2+p c \quad \text{in Eq.} ~ \cite{vit_transformer} \]
            \end{document}"""
            v3_bib = r"""@inproceedings{vit_transformer,
              author = {Vaswani, A. and Shazeer, N.},
              title = {Attention Is All You Need},
              journal = {NeurIPS},
              url = {https://arxiv.org/abs/1706.03762}
            }"""

            h1, h2, h3 = parse_hierarchy(v1_tex), parse_hierarchy(v2_tex), parse_hierarchy(v3_tex)
            raw_entries = [*parse_bibitems(v1_tex, 1), *parse_bibtex(v2_bib, 2), *parse_bibtex(v3_bib, 3)]
            bib_rows, mappings, conflicts = unify_entries("2310.12345", raw_entries)
            els, edges, _ = deduplicate("2310.12345", {1: h1, 2: h2, 3: h3}, mappings)

            display(style_table(
                pd.DataFrame(bib_rows).drop(columns=["arxiv_id"]),
                caption="Bảng 7.2. Bản ghi bibtex duy nhất sau khi hợp nhất đầy đủ trường thông tin từ ba phiên bản.",
                col_formats={"year": lambda v: "-" if pd.isna(v) else str(int(v))},
            ))

            short_id = {e["element_id"]: e["element_id"][:21] + "..." for e in els}
            display(style_table(
                pd.DataFrame([{"element_id (rút gọn)": short_id[e["element_id"]], "kind": e["kind"], "content": e["content"]} for e in els]),
                caption=f"Bảng 7.3. Kho phần tử dùng chung xuyên ba phiên bản ({len(h1.nodes)+len(h2.nodes)+len(h3.nodes)} nút ban đầu giảm còn {len(els)} phần tử duy nhất).",
            ))

            kind_by_id = {e["element_id"]: e["kind"] for e in els}
            display(style_table(
                pd.DataFrame([
                    {
                        "version": ed["version"],
                        "child_kind": kind_by_id[ed["element_id"]],
                        "element_id": short_id[ed["element_id"]],
                        "parent_kind": kind_by_id[ed["parent_id"]],
                        "parent_id": short_id[ed["parent_id"]],
                    }
                    for ed in edges
                ]),
                caption="Bảng 7.4. Bảng cạnh hierarchy theo từng phiên bản: cùng một câu văn gắn vào mục Introduction ở v1 và gắn vào Background and Model ở v2, v3.",
                int_cols=["version"],
            ))
            '''),
            md("""
            ## 3. So sánh tỷ lệ khử trùng giữa nhóm bài đơn phiên bản và nhóm bài đa phiên bản
            """),
            plot_cell(r"""
            rg = m2["dedup_by_revision_group"]
            df_rg = pd.DataFrame([
                {
                    "Nhóm bài báo": "Bài chỉ có 1 phiên bản (v1 duy nhất)",
                    "Số bài báo": rg["single_version"]["publications"],
                    "Elements trước": rg["single_version"]["elements_before"],
                    "Elements sau": rg["single_version"]["elements_after"],
                    "Giảm Elements (%)": 100.0 * rg["single_version"]["elements_reduction_rate"],
                    "BibTeX trước": rg["single_version"]["bibtex_before"],
                    "BibTeX sau": rg["single_version"]["bibtex_after"],
                    "Giảm BibTeX (%)": 100.0 * rg["single_version"]["bibtex_reduction_rate"],
                },
                {
                    "Nhóm bài báo": "Bài có từ 2 phiên bản trở lên (v1 đến vN)",
                    "Số bài báo": rg["multi_version"]["publications"],
                    "Elements trước": rg["multi_version"]["elements_before"],
                    "Elements sau": rg["multi_version"]["elements_after"],
                    "Giảm Elements (%)": 100.0 * rg["multi_version"]["elements_reduction_rate"],
                    "BibTeX trước": rg["multi_version"]["bibtex_before"],
                    "BibTeX sau": rg["multi_version"]["bibtex_after"],
                    "Giảm BibTeX (%)": 100.0 * rg["multi_version"]["bibtex_reduction_rate"],
                },
                {
                    "Nhóm bài báo": "Toàn tập hợp nhất (25.000 bài báo)",
                    "Số bài báo": scope["papers"],
                    "Elements trước": m2["deduplication"]["elements"]["before"],
                    "Elements sau": m2["deduplication"]["elements"]["after"],
                    "Giảm Elements (%)": 100.0 * m2["deduplication"]["elements"]["reduction_rate"],
                    "BibTeX trước": m2["deduplication"]["bibtex"]["before"],
                    "BibTeX sau": m2["deduplication"]["bibtex"]["after"],
                    "Giảm BibTeX (%)": 100.0 * m2["deduplication"]["bibtex"]["reduction_rate"],
                },
            ])
            display(style_table(
                df_rg,
                caption="Bảng 7.5. Tỷ lệ khử trùng phân tách theo số phiên bản: trên 10.933 bài đa phiên bản, số dòng giảm 46,95% ở elements và 50,41% ở bibtex.",
                int_cols=["Số bài báo", "Elements trước", "Elements sau", "BibTeX trước", "BibTeX sau"],
                pct_cols=["Giảm Elements (%)", "Giảm BibTeX (%)"],
            ))

            fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(10.4, 3.8))
            xr = np.arange(3)
            wr = 0.34
            ax1.bar(xr - wr / 2, df_rg["Giảm Elements (%)"].to_numpy(dtype=float), wr, color=BOOK_PALETTE["navy"], label="Giảm Elements (%)")
            ax1.bar(xr + wr / 2, df_rg["Giảm BibTeX (%)"].to_numpy(dtype=float), wr, color=BOOK_PALETTE["steel"], label="Giảm BibTeX (%)")
            ax1.set_xticks(xr)
            ax1.set_xticklabels(["1 phiên bản\n(14.067 bài)", "Từ 2 phiên bản\n(10.933 bài)", "Toàn tập\n(25.000 bài)"])
            ax1.set_ylim(0, 60)
            ax1.grid(axis="y")
            ax1.legend(fontsize=8.1)
            ax1.set_ylabel("Tỷ lệ bản sao loại bỏ (%)")
            ax1.set_title("Hình 7.1a. Hiệu quả khử trùng theo nhóm bài báo")
            for idx_g, r_g in df_rg.iterrows():
                ax1.text(idx_g - wr / 2, float(r_g["Giảm Elements (%)"]) + 1.1, fmt_pct(r_g["Giảm Elements (%)"], 1), ha="center", fontsize=7.9)
                ax1.text(idx_g + wr / 2, float(r_g["Giảm BibTeX (%)"]) + 1.1, fmt_pct(r_g["Giảm BibTeX (%)"], 1), ha="center", fontsize=7.9)

            if "bibtex_profile" in m2:
                bp = m2["bibtex_profile"]["field_nonnull_rates"]
                s_bp = pd.Series({str(k): float(v) * 100.0 for k, v in bp.items()}).sort_values(ascending=True)
                yb = np.arange(len(s_bp))
                ax2.barh(yb, s_bp.to_numpy(dtype=float), color=BOOK_PALETTE["navy"], height=0.52)
                ax2.set_yticks(yb)
                ax2.set_yticklabels([str(k) for k in s_bp.index])
                ax2.set_xlim(0, 115)
                ax2.grid(axis="x")
                ax2.set_xlabel("Tỷ lệ có dữ liệu (%)")
                ax2.set_title("Hình 7.1b. Độ phủ trường trên 1.177.293 mục BibTeX")
                for i_b, v_b in enumerate(s_bp.values):
                    ax2.text(float(v_b) + 1.5, i_b, fmt_pct(v_b, 1), va="center", fontsize=8.0)
            plt.tight_layout()
            plt.show()
            """),
            md(f"""
            ```{{note}}
            **Ghi nhận các trường hợp biên trong quá trình hợp nhất:**
            Trên toàn tập 25.000 bài báo có 1.206 phiên bản (1.026 phiên bản lỗi cú pháp và 180 phiên bản thiếu nguồn từ M1) được tách riêng vào bộ đếm `versions_with_unmeasured_counts` để không làm sai lệch mẫu số trước và sau khử trùng. Hệ thống cũng ghi nhận {unresolved_cites_txt} khóa trích dẫn không có mục tương ứng trong tệp tài liệu tham khảo của tác giả và {bib_conflicts_txt} trường hợp khác biệt giá trị trường giữa các phiên bản (ưu tiên giữ giá trị xuất hiện ở phiên bản sớm nhất kèm nhật ký đối soát).
            ```
            """),
            ref_cell("M2", ("src/parser/normalize.py", "src/parser/bibliography.py", "src/parser/deduplicate.py", "src/parser/statistics.py")),
        ]

    def ch08():
        return [
            md("""
            # 2.3. Đánh giá hiệu năng phân tích cấu trúc trên Google Colab chỉ dùng CPU

            ## 1. Kết quả đo 5 phiên độc lập và đối chiếu dung lượng lưu trữ

            Cả 5 phiên phân tích thành viên (mỗi phiên chạy mới hoàn toàn 5.000 bài báo, `publications_reused = 0`, `sessions_overlap = False`) đều thực thi trên máy ảo Google Colab tiêu chuẩn chỉ dùng CPU (2 vCPU Intel x86_64, tổng RAM 12.975,52 MiB, Python 3.13.18) và được kiểm tra tự động qua `src/crawler/benchmark_sessions.py`.
            """),
            plot_cell(COMMON_CELL),
            plot_cell(r"""
            tot = bench["totals"]
            ep = m2["tex_elapsed_percentiles"]
            df_b8 = pd.DataFrame([
                ("Môi trường xác minh trên cả 5 phiên", "Google Colab chỉ dùng CPU (cpu_only = True), 2 vCPU, 12.975,52 MiB RAM"),
                ("Kiểm tra gối giờ và trùng tệp thống kê", f"sessions_overlap = {tot['sessions_overlap']} | duplicate_skipped = {tot['duplicate_run_files_skipped']}"),
                ("Tổng số bài báo chạy mới hoàn toàn (reused = 0)", f"{fmt_int(tot['unique_publications'])} bài báo ({fmt_int(scope['versions'])} phiên bản)"),
                ("Tổng thời gian thực thi và kiểm chuẩn (5 phiên)", f"{fmt_num(tot['total_profiler_sec'], 2)} giây (5 giờ 11 phút 32 giây)"),
                ("Thời gian trung bình mỗi bài báo", f"{fmt_num(tot['avg_sec_per_unique_publication'], 4)} giây/bài (0,4504 giây/phiên bản)"),
                ("Phân vị thời gian xử lý một phiên bản có TeX", f"p50 = {fmt_num(ep['p50'], 3)}s | p90 = {fmt_num(ep['p90'], 3)}s | p99 = {fmt_num(ep['p99'], 3)}s | cực đại = {fmt_num(ep['max'], 2)}s"),
                ("RAM đỉnh lớn nhất quan sát được", f"{fmt_num(tot['max_session_peak_rss_mib'], 2)} MiB (dưới 6,6% trần RAM máy ảo Colab)"),
                ("RAM trung bình gia quyền theo thời gian", f"{fmt_num(tot['session_time_weighted_avg_rss_mib'], 2)} MiB"),
                ("Đĩa đỉnh không gian làm việc tạm thời (kèm SQLite)", f"{fmt_num(tot['max_session_peak_disk_bytes']/1024**3, 2)} GiB ({fmt_int(tot['max_session_peak_disk_bytes'])} byte)"),
                ("Dung lượng đầu ra cuối thư mục parsed/ hợp nhất toàn nhóm", f"{fmt_num(tot['final_output_bytes']/1024**3, 2)} GiB ({fmt_int(tot['final_output_bytes'])} byte)"),
            ], columns=["Chỉ tiêu hiệu năng Milestone 2", "Giá trị xác minh"])
            display(style_table(df_b8, caption="Bảng 8.1. Tổng hợp hiệu năng Milestone 2 trên Google Colab chỉ dùng CPU (25.000 bài báo)."))

            df_sess = pd.DataFrame(bench["sessions"])
            view_s2 = pd.DataFrame({
                "Phiên": df_sess["session"],
                "Số bài": df_sess["processed_attempts"],
                "Thời gian (phút)": df_sess["profiler_sec"] / 60.0,
                "Giây/bài": df_sess["avg_sec_per_pub"],
                "RAM trung bình (MiB)": df_sess["avg_rss_mib"],
                "RAM đỉnh lấy mẫu (MiB)": df_sess["peak_rss_mib"],
                "RAM đỉnh hệ điều hành (MiB)": df_sess["os_reported_peak_rss_mib"],
                "Đĩa đỉnh (GiB)": df_sess["peak_disk_bytes"] / (1024**3),
                "Parquet (GiB)": df_sess["final_output_bytes"] / (1024**3),
            })
            display(style_table(
                view_s2,
                caption="Bảng 8.2. Thông số tài nguyên từng phiên Google Colab chỉ dùng CPU của 5 thành viên (0 bài tái sử dụng).",
                int_cols=["Số bài"],
            ))

            ph_m2 = pd.DataFrame([
                {
                    "Pha xử lý nội bộ M2": str(k),
                    "Số lượt gọi": int(v["calls"]),
                    "Tổng thời gian (giây)": float(v["elapsed_sec"]),
                    "Tỷ trọng (%)": 100.0 * float(v["elapsed_sec"]) / bench["totals"]["total_profiler_sec"],
                }
                for k, v in bench["phases_aggregated"].items()
            ]).sort_values("Tổng thời gian (giây)", ascending=False)
            display(style_table(
                ph_m2,
                caption="Bảng 8.3. Phân rã thời gian các pha xử lý nội bộ M2 cộng dồn qua 5 phiên.",
                int_cols=["Số lượt gọi"],
                pct_cols=["Tỷ trọng (%)"],
            ))

            df_rec = pd.DataFrame(bench["storage_reconciliation"]).rename(columns={
                "tier": "Bậc lưu trữ và đóng gói",
                "bytes": "Dung lượng chính xác (byte)",
                "gib": "Quy đổi (GiB)",
                "note": "Giải thích kỹ thuật",
            })
            display(style_table(
                df_rec,
                caption="Bảng 8.4. Đối chiếu dung lượng lưu trữ giữa các bậc đầu ra từ M2 sang bộ dữ liệu 6 bảng trên Hugging Face.",
                int_cols=["Dung lượng chính xác (byte)"],
            ))
            """),
            plot_cell(r"""
            df_s = pd.DataFrame(bench["sessions"])
            fig, axes = plt.subplots(1, 3, figsize=(11.6, 3.7))

            xb = np.arange(len(df_s))
            m_lbls = [str(v) for v in df_s["member"]]
            axes[0].bar(xb, df_s["avg_sec_per_pub"].to_numpy(dtype=float), color=BOOK_PALETTE["navy"], width=0.52)
            axes[0].axhline(bench["totals"]["avg_sec_per_unique_publication"], color=BOOK_PALETTE["slate"], ls="--", lw=1.2, label="Trung bình 0,7477s/bài")
            axes[0].set_xticks(xb)
            axes[0].set_xticklabels(m_lbls)
            axes[0].set_ylim(0, 0.96)
            axes[0].grid(axis="y")
            axes[0].legend(fontsize=7.8)
            axes[0].set_ylabel("Giây / bài báo")
            axes[0].set_title("Hình 8.1a. Tốc độ trung bình mỗi bài")
            for idx_i, v_i in enumerate(df_s["avg_sec_per_pub"]):
                axes[0].text(idx_i, float(v_i) + 0.02, fmt_num(v_i, 3), ha="center", fontsize=7.6)

            wb = 0.25
            axes[1].bar(xb - wb, df_s["avg_rss_mib"].to_numpy(dtype=float), wb, color="#94A3B8", label="RAM trung bình")
            axes[1].bar(xb, df_s["peak_rss_mib"].to_numpy(dtype=float), wb, color="#3B6E8C", label="RAM đỉnh lấy mẫu")
            axes[1].bar(xb + wb, df_s["os_reported_peak_rss_mib"].to_numpy(dtype=float), wb, color="#1B365D", label="RAM đỉnh hệ điều hành")
            axes[1].set_xticks(xb)
            axes[1].set_xticklabels(m_lbls)
            axes[1].set_ylim(0, 1050)
            axes[1].grid(axis="y")
            axes[1].legend(fontsize=7.5, loc="upper right")
            axes[1].set_ylabel("RAM (MiB)")
            axes[1].set_title("Hình 8.1b. Bộ nhớ RAM (< 6,6% trần Colab)")

            axes[2].bar(xb - wb, (df_s["peak_disk_bytes"] / 1024**3).to_numpy(dtype=float), wb, color="#94A3B8", label="Đĩa đỉnh tạm thời")
            axes[2].bar(xb, (df_s["final_disk_bytes"] / 1024**3).to_numpy(dtype=float), wb, color="#3B6E8C", label="Cuối phiên")
            axes[2].bar(xb + wb, (df_s["final_output_bytes"] / 1024**3).to_numpy(dtype=float), wb, color="#1B365D", label="Parquet thuần")
            axes[2].set_xticks(xb)
            axes[2].set_xticklabels(m_lbls)
            axes[2].set_ylim(0, 9.6)
            axes[2].grid(axis="y")
            axes[2].legend(fontsize=7.5, loc="upper right")
            axes[2].set_ylabel("Dung lượng đĩa (GiB)")
            axes[2].set_title("Hình 8.1c. Dung lượng đĩa mỗi phiên")
            plt.tight_layout()
            plt.show()
            """),
            plot_cell(r"""
            profiles = bench.get("resource_profiles") or {}
            avail = {k: v for k, v in profiles.items() if v and v.get("rows")}
            if avail:
                fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(11.0, 3.9))
                for label, prof in avail.items():
                    f = pd.DataFrame(prof["rows"])
                    t_min = (f["window_end_sec"] / 60.0).to_numpy(dtype=float)
                    m_key = label.split()[-1].strip("()")
                    col, ls = MEMBER_STYLES.get(m_key, ("#1B365D", "-"))
                    ax1.plot(t_min, f["rss_sample_mean_mib"].to_numpy(dtype=float), label=label, color=col, ls=ls, lw=1.4)
                    disk_rows = f.dropna(subset=["disk_peak_bytes"])
                    if not disk_rows.empty:
                        ax2.plot((disk_rows["window_end_sec"] / 60.0).to_numpy(dtype=float),
                                 (disk_rows["disk_peak_bytes"] / 1024**3).to_numpy(dtype=float),
                                 label=label, color=col, ls=ls, lw=1.4)
                ax1.set_xlabel("Thời gian chạy (phút)")
                ax1.set_ylabel("RAM trung bình cửa sổ 60 giây (MiB)")
                ax1.set_title("Hình 8.2a. Chuỗi thời gian RAM trung bình (4 phiên có nhật ký 60s)")
                ax1.grid(True)
                ax1.legend(fontsize=7.8)

                ax2.set_xlabel("Thời gian chạy (phút)")
                ax2.set_ylabel("Dung lượng không gian làm việc (GiB)")
                ax2.set_title("Hình 8.2b. Biến thiên đĩa khi tạo chỉ mục SQLite cuối phiên")
                ax2.grid(True)
                ax2.legend(fontsize=7.8)
                plt.tight_layout()
                plt.show()
            """),
            ref_cell("M2", ("src/parser/main.py", "src/crawler/profiler.py", "src/crawler/benchmark_sessions.py", "tools/m2_colab_runner.py")),
        ]

    def discussion():
        return [
            md("""
            # Thảo luận, phân tích lỗi và kết luận

            ## 1. Tổng hợp kết quả thực nghiệm trên 25.000 bài báo

            1. **Thu thập dữ liệu và kiểm toán nguồn (Milestone 1)**: Sau khi hoàn tất phiên chạy bù `--resume` trên Google Colab chỉ dùng CPU cho phân vùng 24120470, kho dữ liệu hợp nhất đạt đủ 25.000/25.000 bài báo duy nhất (không trùng chéo giữa 5 thành viên), gồm 41.498 phiên bản (xác minh hợp lệ 41.487 phiên bản; lọc bỏ tệp hình ảnh trên luồng giải nén giúp giảm 89,30% dung lượng, còn 22,72 GiB), 976.351 dòng trích dẫn ở tầng trung gian (0 trích dẫn mồ côi) và 456.149 cạnh có đích arXiv trong bảng `references`.
            2. **Phân tích cấu trúc LaTeX và khử trùng xuyên phiên bản (Milestone 2)**: Trên 38.554 phiên bản có mã nguồn TeX xác minh, trình phân tích đạt 33.025 phiên bản thành công hoàn toàn (85,66%) và 4.503 phiên bản bán phần (tổng cộng 37.528 phiên bản dựng được cây cấu trúc, đạt 97,34%), chỉ còn 1.026 phiên bản (2,66%) gặp lỗi cú pháp nặng; 2.764 phiên bản `empty_no_tex` khớp chính xác với kết quả kiểm toán M1. Khử trùng hai tầng giúp giảm 35,04% số dòng bảng `elements` (từ 23.099.589 xuống 15.006.000 dòng; giảm 46,95% trên nhóm bài đa phiên bản) và giảm 35,83% số dòng bảng `bibtex` (từ 1.834.650 xuống 1.177.293 dòng; giảm 50,41% trên nhóm bài đa phiên bản).
            3. **Kiểm chuẩn toàn cục và tài nguyên tính toán**: Công cụ `validate_project` xác nhận `structural_valid = True` (0 lỗi khóa chính, khóa ngoại hoặc chu trình trên 22.532.299 cạnh `hierarchy`) với mức bộ nhớ RAM trung bình 240,00 MiB (RAM đỉnh 845,34 MiB) và tổng thời gian chạy 5 phiên trên Google Colab chỉ dùng CPU là 18.692,09 giây (trung bình 0,7477 giây/bài).

            ## 2. Phân tích 15 mẫu thông điệp chẩn đoán phổ biến nhất

            Bảng và biểu đồ dưới đây tách rõ **số phiên bản phân biệt bị ảnh hưởng** (`distinct_versions`) và **tổng số lượt cảnh báo phát sinh** (`occurrences`) trên 41.498 phiên bản, đồng thời thay thế tên tệp cụ thể bằng nhãn khái quát:
            """),
            plot_cell(COMMON_CELL),
            plot_cell(r"""
            top_d = pd.DataFrame(m2["top_diagnostics"])
            top_d["Tỷ lệ / 41.498 bản (%)"] = 100.0 * top_d["distinct_versions"] / scope["versions"]
            top_view = top_d.rename(columns={
                "message": "Mẫu thông điệp chẩn đoán",
                "distinct_versions": "Số phiên bản phân biệt",
                "occurrences": "Tổng số lượt cảnh báo",
                "primary_status": "Trạng thái chính",
            })[["Mẫu thông điệp chẩn đoán", "Số phiên bản phân biệt", "Tỷ lệ / 41.498 bản (%)", "Tổng số lượt cảnh báo", "Trạng thái chính"]]
            display(style_table(
                top_view,
                caption="Bảng 12.1. Mười lăm mẫu thông điệp chẩn đoán xuất hiện nhiều nhất trên 41.498 phiên bản.",
                int_cols=["Số phiên bản phân biệt", "Tổng số lượt cảnh báo"],
                pct_cols=["Tỷ lệ / 41.498 bản (%)"],
            ))

            top10 = top_d.head(10).iloc[::-1]
            short_lbl = [str(m)[:44] + ("..." if len(str(m)) > 44 else "") for m in top10["message"]]
            yt = np.arange(len(top10))
            fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(11.0, 4.0), sharey=True)
            ax1.barh(yt, top10["distinct_versions"].to_numpy(dtype=float), color=BOOK_PALETTE["navy"], height=0.58)
            ax1.set_yticks(yt)
            ax1.set_yticklabels(short_lbl, fontsize=8.2)
            ax1.set_xlim(0, float(top10["distinct_versions"].max()) * 1.25)
            ax1.grid(axis="x")
            ax1.set_xlabel("Số phiên bản phân biệt bị ảnh hưởng")
            ax1.set_title("Hình 12.1a. Theo số phiên bản phân biệt")
            for idx_v, v_v in enumerate(top10["distinct_versions"]):
                ax1.text(float(v_v) + 18, idx_v, fmt_int(v_v), va="center", fontsize=7.9)

            ax2.barh(yt, top10["occurrences"].to_numpy(dtype=float), color=BOOK_PALETTE["steel"], height=0.58)
            ax2.set_xscale("log")
            ax2.set_xlim(10, 25000)
            ax2.grid(axis="x")
            ax2.set_xlabel("Tổng số lượt cảnh báo phát sinh (thang logarit cơ số 10)")
            ax2.set_title("Hình 12.1b. Theo tổng số lượt xuất hiện")
            for idx_o, v_o in enumerate(top10["occurrences"]):
                ax2.text(float(v_o) * 1.15, idx_o, fmt_int(v_o), va="center", fontsize=7.9)
            plt.tight_layout()
            plt.show()
            """),
            md(r"""
            - **`item outside supported list` (9.087 lượt cảnh báo trên 791 phiên bản phân biệt, trạng thái `partial`)**: Xuất hiện khi tác giả đặt nhiều lệnh `\item` bên trong các môi trường danh sách hoặc khung thuật toán tự định nghĩa bằng lệnh tự định nghĩa riêng ngoài các môi trường chuẩn (`itemize`, `enumerate`, `description`, `compactitem`, `inparaenum`, `list`, `trivlist`). Trình phân tích chuyển 791 phiên bản này (1,91% tổng số phiên bản) sang trạng thái `partial` để giữ lại toàn bộ phần cây cấu trúc hợp lệ còn lại.
            - **`Unclosed TeX group` (285 phiên bản, trạng thái `error`) và `unmatched end environment: (môi trường)` (331 lượt trên 90 phiên bản phân biệt)**: Phát sinh do dấu ngoặc nhọn không cân bằng hoặc đóng/mở môi trường tùy biến không khớp trong mã nguồn gốc của tác giả.
            - **Các cảnh báo về tệp tham khảo và tệp con**: Gồm `missing include: (đường dẫn tương đối)` (3.477 lượt trên 805 phiên bản), `missing/unsafe bibliography: (tệp .bib)` (765 lượt trên 637 phiên bản khai báo tệp `.bib` không đính kèm trong gói nộp), `unsupported/empty compiled bibliography: (tệp .bbl)` (621 phiên bản), `Expected one compilation root` (614 phiên bản) và `dynamic/unsupported include in (tệp .tex)` (574 lượt trên 271 phiên bản dùng lệnh tự định nghĩa trong đường dẫn `\input`).

            ## 3. Liên kết với giai đoạn khớp trích dẫn (Milestone 3) và bộ dữ liệu công khai

            ```{note}
            **Ứng dụng trực tiếp đầu ra M1 và M2 vào Milestone 3 và kho dữ liệu 6 bảng trên Hugging Face:**
            - **Khớp trích dẫn sử dụng ngữ cảnh cây cấu trúc M2**: Nhờ đồng bộ khóa `\cite{}` xuyên phiên bản ở M2, 98,55% mục BibTeX trong thực nghiệm Milestone 3 truy vết được câu văn trích dẫn và tiêu đề mục cha từ hai bảng `elements` và `hierarchy`. Bộ 25 đặc trưng học máy truyền thống (không dùng LLM hay mô hình ngôn ngữ tiền huấn luyện) huấn luyện trên 3.022 bài báo gán nhãn (25 bài gán nhãn thủ công chia đều 5 thành viên thỏa `Q >= 20` gồm 1.903 mục với 1.044 cặp khớp trong `labels/manual_labels_reviewed.jsonl` và 2.997 bài gán nhãn tự động gồm 162.424 mục, tổng cộng 164.327 dòng trong bảng `predictions` từ 6,27 triệu cặp ứng viên) giúp cả LightGBM xếp hạng và Logistic Regression dẫn đầu với MRR@5 = 0,9974 trên tập kiểm thử cố định 10 bài (`|Q| = 194/577`, khoảng tin cậy 95% `[0,9953; 1,0000]`, Recall@1 = 99,48%, Recall@5 = 100%; vượt mô hình cơ sở quy tắc 0,9356 tới +0,0619 và Random Forest 0,9871; quy đổi trên toàn bộ 577 dòng bằng 0,3354). Trên kiểm thử suy giảm siêu dữ liệu `.bbl` của tập kiểm thử (`S2` rút gọn tiêu đề: `0,9974`, `S3` ẩn hoàn toàn tiêu đề: `0,9974`) và kiểm định chéo 5 phần ở kịch bản S2 (`0,9968 ± 0,0024`), LightGBM với đủ 25 biến (nhóm đặc trưng A3, gồm siêu dữ liệu cơ bản A1, đặc trưng tương đối trong tập ứng viên A2 và ngữ cảnh cây cấu trúc M2) giữ độ ổn định cao nhất; riêng kịch bản S3 ẩn hoàn toàn tiêu đề trên kiểm định chéo 5 phần (`|Q| = 1.044`), các khoảng tin cậy 95% giao nhau (từ `0,9645` đến `0,9888`) với A3 đạt Recall@5 đồng hạng nhất cùng Random Forest (99,84%, tăng dần từ A1 99,43% qua A2 99,62% lên A3 99,84%), còn Random Forest (`0,9812`) và A2 (`0,9813`) nhỉnh nhẹ ở điểm trung bình MRR@5 so với A3 (`0,9793`).
            - **Bộ dữ liệu 6 bảng Parquet trên Hugging Face (38 phân mảnh, 39.361.068 dòng, 3,92 GiB)**: Xuất bản tại [nquocdat06/arxiv-harvester-data](https://huggingface.co/datasets/nquocdat06/arxiv-harvester-data) (và 5 gói cá nhân theo thành viên). Như đã đối chiếu tại Bảng 8.4, việc gộp 75.000 tệp Parquet nhỏ của M2 (3,89 GiB thuần; 3,93 GiB nếu tính cả 3 tệp JSON quản trị trong thư mục `parsed/`) thành 35 phân mảnh lớn nén Snappy giúp giảm 55,33 MiB chi phí lưu trữ, nên trọn bộ 6 bảng (`papers`, `references`, `elements`, `hierarchy`, `bibtex`, `predictions` 5,56 MiB) có tổng dung lượng 3,92 GiB (4.209.114.060 byte).
            - **Mã nguồn và sổ tay thực nghiệm M3**: Xem tại [NguyenQuocDat06-AI/arxiv-harvester](https://github.com/NguyenQuocDat06-AI/arxiv-harvester) và [`docs/09_m3_feature_eda_and_matching.ipynb`](https://github.com/NguyenQuocDat06-AI/arxiv-harvester/blob/main/docs/09_m3_feature_eda_and_matching.ipynb).
            ```
            """),
            ref_cell("M2", (
                "src/parser/validation.py",
                "tools/m2_team_consolidator.py",
                "tools/package_hf_dataset.py",
                "docs/09_m3_feature_eda_and_matching.ipynb",
                "tools/build_team_25000_book.py",
            )),
        ]

    def app_repro():
        return [
            md("""
            # Phụ lục A: Hướng dẫn tái lập thực nghiệm

            ## A.1. Biên dịch lại báo cáo Jupyter Book

            Toàn bộ bảng số liệu và biểu đồ trong báo cáo này được sinh tự động từ tệp tổng hợp `report_summary.json` cùng các đoạn mã gọi trực tiếp thư viện `parser` ngay trong quá trình biên dịch (`execute_notebooks: force` với cờ kiểm tra cảnh báo `-W`), không yêu cầu tải lại 22,72 GiB mã nguồn thô:

            ```bash
            # Cách 1: Biên dịch trực tiếp từ kho lưu trữ Jupyter Book
            python -m pip install -r requirements.txt
            jupyter-book build . --all -W

            # Cách 2: Sinh lại toàn bộ mã nguồn Jupyter Book từ kho mã nguồn chính (nhánh main)
            git clone https://github.com/NguyenQuocDat06-AI/arxiv-harvester.git
            cd arxiv-harvester
            python -m pip install -e ".[report]"
            python tools/build_team_25000_book.py --workspace build/m2_workspace --output build/m2_book_staging --build
            ```

            ## A.2. Tái lập thu thập dữ liệu Milestone 1 (dòng lệnh và Google Colab chỉ dùng CPU)

            Trên máy cục bộ hoặc máy ảo Google Colab chỉ dùng CPU (`colab_crawler.ipynb`, `kaggle_crawler.ipynb`, `tools/m1_colab_tri_resume.py`), cài đặt gói bằng `pip install -e .` để sử dụng các lệnh dòng lệnh:

            ```bash
            # 1. Thu thập đa phiên bản và trích dẫn cho dải mã arXiv của một thành viên (hỗ trợ --resume)
            arxiv-harvester \
              --member-id 24120282 \
              --start-month 2024-12 --start-id 18848 \
              --end-month 2025-01 --end-id 2641 \
              --raw-dir data/raw \
              --output-dir data/shards/24120282 \
              --export-course --resume

            # 2. Kiểm toán độc lập mã nguồn TeX/Bib/BBL và tải bù qua HTTP Range
            arxiv-audit-sources --publications data/shards --raw-dir data/raw --output data/audits/sources.parquet
            arxiv-retry-sources --manifest data/audits/sources.retry.jsonl --output-dir data/repaired_sources --limit 20 --execute

            # 3. Hợp nhất 5 phân vùng thành viên (25.000 bài) và xuất 2 bảng chuẩn M1 (papers, references)
            python -m crawler.merge_shards --shards-dir data/shards --output-dir data/processed
            ```

            ## A.3. Tái lập phân tích cấu trúc và kiểm chuẩn Milestone 2 (Google Colab chỉ dùng CPU)

            1. **Thực thi theo từng phân vùng trên Google Colab tiêu chuẩn chỉ dùng CPU**: mở `colab_parser_full.ipynb` để chạy `tools/m2_colab_runner.py` kèm `configs/parser_roots.json`, hoặc gọi trực tiếp qua dòng lệnh:

            ```bash
            arxiv-parser \
              --publications data/processed/publications.parquet \
              --raw-dir data/raw \
              --output-dir data/parsed \
              --root-overrides configs/parser_roots.json \
              --resume

            arxiv-validate-project \
              --course-dir data/course_export \
              --parsed-dir data/parsed \
              --publications data/processed/publications.parquet \
              --output data/parsed/project_validation.json \
              --require-full
            ```

            2. **Hợp nhất và tổng hợp thông số 25.000 bài báo**: chạy `tools/m2_team_consolidator.py` để gộp kết quả 5 thành viên, kiểm chuẩn toàn vẹn 5 bảng bằng SQLite (`structural_valid = True`), sau đó chạy `tools/extract_book_aggregates_colab.py` (trích xuất từ các phân mảnh Parquet sang `report_summary.json`) và tổng hợp nhật ký 5 phiên Google Colab tiêu chuẩn chỉ dùng CPU (**Python 3.13.18**, Linux x86_64, 2 vCPU, 12.975,52 MiB RAM) qua `src/crawler/benchmark_sessions.py`.
            """),
            plot_cell(COMMON_CELL),
            demo_code(r"""
            import sys, importlib.metadata
            pkgs = ["jupyter-book", "pandas", "pyarrow", "matplotlib", "nbformat", "arxiv-harvester"]
            rows = [{"Thành phần": "Python", "Phiên bản khi biên dịch": sys.version.split()[0]}]
            for p in pkgs:
                try:
                    ver = importlib.metadata.version(p)
                except importlib.metadata.PackageNotFoundError:
                    ver = "editable / PYTHONPATH"
                rows.append({"Thành phần": p, "Phiên bản khi biên dịch": ver})
            display(style_table(pd.DataFrame(rows), caption="Bảng A.1. Phiên bản môi trường Python và các thư viện sử dụng khi biên dịch báo cáo."))
            """),
            ref_cell("M1+M2", (
                "pyproject.toml",
                "colab_crawler.ipynb",
                "colab_parser_full.ipynb",
                "configs/parser_roots.json",
                "tools/m1_colab_tri_resume.py",
                "tools/m2_colab_runner.py",
                "tools/m2_team_consolidator.py",
                "tools/extract_book_aggregates_colab.py",
            )),
        ]

    def app_limits():
        return [
            md("""
            # Phụ lục B: Đối chiếu yêu cầu đồ án và giới hạn thực nghiệm

            Bảng dưới đây đối chiếu các yêu cầu kỹ thuật của Milestone 1, Milestone 2, yêu cầu trình bày Jupyter Book và các giới hạn thực tế ghi nhận trên tập dữ liệu 25.000 bài báo:
            """),
            plot_cell(COMMON_CELL),
            plot_cell(r"""
            sa = m1["source_audit"]
            rows = [
                ("M1", "Khám phá đủ dải mã của 5 thành viên và tích hợp OAI-PMH 2025", "Đạt 25.000 / 25.000 bài (0 trùng chéo)", "Sử dụng oaipmh.arxiv.org và chạy bù --resume trên Google Colab chỉ dùng CPU cho phân vùng TRI (24120470)"),
                ("M1", "Tải nguồn đa phiên bản, lọc ảnh và kiểm toán độc lập", f"{fmt_int(m1['source_verified'])} / {fmt_int(scope['versions'])} phiên bản xác minh", f"Giảm 89,30% dung lượng (byte); còn 11 phiên bản chờ từ TRIET và {fmt_int(sa.get('not_found_verified', 0))} bản HTTP 404"),
                ("M1", "Thu thập trích dẫn Semantic Scholar theo lô/phân trang và xuất bảng chuẩn", f"{fmt_int(m1['verified_reference_papers'])} / {fmt_int(scope['papers'])} bài Semantic Scholar xác minh", f"{fmt_int(m1['working_reference_rows'])} dòng tầng trung gian (0 mồ côi) và {fmt_int(m1['arxiv_reference_rows'])} cạnh có đích arXiv"),
                ("M1", "Đo đầy đủ 7 chỉ số hiệu năng trình thu thập trên Google Colab chỉ dùng CPU", "Đạt đủ 7/7 chỉ số bắt buộc", "Trung bình 8,06s/bài (4 phiên đầy đủ) và 8,35s/bài (đủ 25.000 bài); RAM đỉnh 1.227,73 MiB"),
                ("M2", "Gom tệp đa nguồn và phân giải nhiều tệp gốc biên dịch", "Xác định thêm 1.706 bản đa tệp nhờ đối sánh tiêu đề", "26 phiên bản thiếu \\documentclass; 271 phiên bản chứa lệnh tự định nghĩa trong đường dẫn \\input"),
                ("M2", "Xây dựng cây phân cấp (sentence, formula, figure, list)", "97,34% phiên bản có TeX dựng được cây hợp lệ (13 loại kind)", "791 phiên bản (9.087 lượt cảnh báo) đặt \\item trong môi trường tự định nghĩa được giữ ở mức partial"),
                ("M2", "Quy ước thiết kế nút paragraph và khử trùng trong phiên bản", "Giữ nguyên cấu trúc 3 bảng M2 3,84 GiB (5 bảng M1+M2 là 3,91 GiB)", "Giới hạn đã kiểm chứng: (1) tiêu đề \\paragraph{} dùng chung kind='paragraph' với đoạn văn thường; (2) khử trùng theo (kind, content) dùng chung một element_id cho các đoạn trùng hệt nhau trong cùng phiên bản và không tách cột sibling_order trong hierarchy"),
                ("M2", "Chuẩn hóa LaTeX/toán học và khử trùng hai tầng", f"Elements -{fmt_pct(m2['deduplication']['elements']['reduction_rate'], 2, True)}; BibTeX -{fmt_pct(m2['deduplication']['bibtex']['reduction_rate'], 2, True)}", "Giảm 46,95% elements và 50,41% bibtex trên nhóm bài đa phiên bản; giữ .bbl và đồng bộ khóa \\cite{}"),
                ("M2", "Kiểm chuẩn 5 bảng ngoài bộ nhớ bằng chỉ mục SQLite", "structural_valid = True (0 lỗi)", f"Elements {fmt_int(m2['rows']['elements'])}; Hierarchy {fmt_int(m2['rows']['hierarchy'])}; BibTeX {fmt_int(m2['rows']['bibtex'])}"),
                ("M2", "Đo hiệu năng 5 phiên độc lập trên Google Colab chỉ dùng CPU", "Đạt 5/5 phiên chạy mới hoàn toàn (reused = 0)", f"Tổng {fmt_num(bench['totals']['total_profiler_sec'], 2)}s ({fmt_num(bench['totals']['avg_sec_per_unique_publication'], 4)}s/bài); RAM đỉnh {fmt_num(bench['totals']['max_session_peak_rss_mib'], 2)} MiB"),
                ("Book", "Báo cáo thực thi động bằng Tiếng Việt trên GitHub Pages", "Biên dịch --all -W đạt 0 cảnh báo", "Thực thi trực tiếp mã nguồn parser, bảng biểu chuẩn học thuật và biểu đồ trực quan ở cùng địa chỉ URL cố định"),
            ]
            display(style_table(
                pd.DataFrame(rows, columns=["Giai đoạn", "Hạng mục yêu cầu", "Kết quả xác minh (25.000 bài)", "Ghi chú kỹ thuật và giới hạn thực nghiệm"]),
                caption="Bảng B.1. Đối chiếu yêu cầu đồ án và các giới hạn thực nghiệm trên 25.000 bài báo.",
            ))
            """),
            ref_cell("M1+M2", ("README.md", "src/parser/validation.py")),
        ]

    return [
        ("00_m1_overview", m1_overview),
        ("01_discovery_and_versions", ch01),
        ("02_source_download_and_cleaning", ch02),
        ("03_reference_extraction", ch03),
        ("04_schema_and_data_quality", ch04),
        ("05_performance_benchmark", ch05),
        ("00_m2_overview", m2_overview),
        ("06_parsing_and_hierarchy", ch06),
        ("07_standardization_and_deduplication", ch07),
        ("08_parser_benchmark", ch08),
        ("12_discussion_and_conclusion", discussion),
        ("09_reproducibility", app_repro),
        ("10_requirements_and_limitations", app_limits),
    ]


# ==================== GIAO DIỆN HỌC THUẬT TỐI GIẢN (_static/custom.css) ====================

CUSTOM_CSS = """
/* Giao diện báo cáo học thuật tối giản (hỗ trợ đầy đủ Light / Dark / Auto Color Mode) */
:root,
html:not([data-theme]),
html[data-theme="light"] {
  --ah-navy: #1b365d;
  --ah-navy-hover: #2c5282;
  --ah-text-main: #1a202c;
  --ah-text-body: #2d3748;
  --ah-text-muted: #64748b;
  --ah-bg-page: #ffffff;
  --ah-bg-head: #f8fafc;
  --ah-bg-code: #f1f5f9;
  --ah-rule-strong: #334155;
  --ah-rule-mid: #94a3b8;
  --ah-rule-light: #e2e8f0;
  --ah-row-hover: rgba(27, 54, 93, 0.04);
  --ah-fig-bg: #ffffff;

  --pst-color-primary: #1b365d;
  --pst-color-primary-highlight: #2c5282;
  --pst-color-secondary: #3b6e8c;
  --pst-color-link: #1b365d;
  --pst-color-link-hover: #2c5282;
  --pst-color-inline-code: #1e293b;
  --pst-color-table-row-hover-bg: rgba(27, 54, 93, 0.04);
}

html[data-theme="dark"] {
  --ah-navy: #93c5fd;
  --ah-navy-hover: #bfdbfe;
  --ah-text-main: #f1f5f9;
  --ah-text-body: #e2e8f0;
  --ah-text-muted: #94a3b8;
  --ah-bg-page: #14181e;
  --ah-bg-head: #1e2633;
  --ah-bg-code: #1e2633;
  --ah-rule-strong: #94a3b8;
  --ah-rule-mid: #64748b;
  --ah-rule-light: rgba(148, 163, 184, 0.24);
  --ah-row-hover: rgba(147, 197, 253, 0.08);
  --ah-fig-bg: #f8fafc;

  --pst-color-primary: #93c5fd;
  --pst-color-primary-highlight: #bfdbfe;
  --pst-color-secondary: #7dd3fc;
  --pst-color-link: #93c5fd;
  --pst-color-link-hover: #bfdbfe;
  --pst-color-inline-code: #e2e8f0;
  --pst-color-table-row-hover-bg: rgba(147, 197, 253, 0.08);
}

.bd-article-container { max-width: 66rem; }

.bd-article {
  color: var(--ah-text-body);
  font-size: 0.98rem;
  line-height: 1.72;
}

.bd-article h1, .bd-article h2, .bd-article h3, .bd-article h4 {
  color: var(--ah-text-main);
  letter-spacing: -0.01em;
}

.bd-article h1 {
  font-size: 1.82rem;
  font-weight: 700;
  line-height: 1.3;
  margin-bottom: 1.05rem;
  padding-bottom: 0.5rem;
  border-bottom: 1px solid var(--ah-rule-light);
}

.bd-article h2 {
  font-size: 1.32rem;
  font-weight: 650;
  margin-top: 2.0rem;
  margin-bottom: 0.75rem;
}

.bd-article h3 {
  font-size: 1.1rem;
  font-weight: 600;
  margin-top: 1.4rem;
  margin-bottom: 0.5rem;
}

.bd-article code.docutils.literal {
  background-color: var(--ah-bg-code);
  border: 1px solid var(--ah-rule-light);
  border-radius: 3px;
  padding: 0.08rem 0.32rem;
  font-size: 0.86em;
  color: var(--pst-color-inline-code);
}

.bd-sidebar-primary .bd-links p.caption {
  margin-top: 1.15rem;
  margin-bottom: 0.35rem;
  font-size: 0.74rem;
  font-weight: 700;
  letter-spacing: 0.04em;
  text-transform: uppercase;
  color: var(--ah-navy);
}

/* Căn thẳng hàng đầu ra Jupyter và gỡ bỏ hộp nền xám sáng mặc định của PyData ở chế độ Tối */
.bd-article div.cell_output {
  padding-left: 0 !important;
  padding-right: 0 !important;
}

html[data-theme="dark"] .bd-content div.cell_output .text_html,
html[data-theme="dark"] .bd-content div.cell_output .text_html:not(:has(table.dataframe)),
html[data-theme="dark"] .bd-content .nboutput .output_area.rendered_html,
html[data-theme="dark"] .bd-content .nboutput .output_area.rendered_html:not(:has(table.dataframe)) {
  background-color: transparent !important;
  color: var(--ah-text-body) !important;
  padding: 0 !important;
  border-radius: 0 !important;
}

/* Bảng học thuật kiểu booktabs đồng nhất ở cả Light Mode và Dark Mode */
.bd-article .ah-table-scroll,
.bd-article .pst-scrollable-table-container {
  margin: 0.9rem 0 1.45rem 0;
  overflow-x: auto;
  border: none !important;
  box-shadow: none !important;
  background: transparent !important;
}

.bd-content .bd-article table.ah-clean-table,
.bd-content div.cell_output table.dataframe.ah-clean-table,
.bd-content .bd-article table.table {
  width: 100%;
  margin-bottom: 0 !important;
  border-collapse: collapse;
  border-top: 1.5px solid var(--ah-rule-strong) !important;
  border-bottom: 1.5px solid var(--ah-rule-strong) !important;
  border-left: none !important;
  border-right: none !important;
  font-size: 0.835rem;
  font-variant-numeric: tabular-nums lining-nums;
  color: var(--ah-text-body) !important;
  background-color: transparent !important;
  --bs-table-striped-bg: transparent !important;
  --bs-table-bg: transparent !important;
  --bs-table-color: var(--ah-text-body) !important;
}

.bd-content div.cell_output table.dataframe td ~ td,
.bd-content div.cell_output table.dataframe td ~ th,
.bd-content div.cell_output table.dataframe th ~ td,
.bd-content div.cell_output table.dataframe th ~ th {
  border-left: none !important;
}

.bd-article table.ah-clean-table caption,
.bd-article table.table caption {
  caption-side: top;
  padding: 0 0 0.45rem 0;
  font-weight: 600;
  font-size: 0.865rem;
  color: var(--ah-text-main) !important;
  background-color: transparent !important;
  text-align: left;
}

.bd-content .bd-article table.ah-clean-table thead tr,
.bd-content div.cell_output table.dataframe thead tr,
.bd-content .bd-article table.table thead tr {
  background-color: var(--ah-bg-head) !important;
  border-bottom: 1px solid var(--ah-rule-mid) !important;
}

.bd-content .bd-article table.ah-clean-table thead th,
.bd-content div.cell_output table.dataframe thead th,
.bd-content .bd-article table.table thead th {
  background-color: var(--ah-bg-head) !important;
  color: var(--ah-text-main) !important;
  font-weight: 650;
  font-size: 0.805rem;
  line-height: 1.32;
  padding: 0.46rem 0.48rem !important;
  border: none !important;
  border-bottom: 1px solid var(--ah-rule-mid) !important;
  vertical-align: bottom;
  text-align: left;
  white-space: normal;
}

.bd-content .bd-article table.ah-clean-table tbody tr,
.bd-content div.cell_output table.dataframe tbody tr,
.bd-content .bd-article table.table tbody tr {
  background-color: transparent !important;
}

.bd-content .bd-article table.ah-clean-table tbody td,
.bd-content div.cell_output table.dataframe tbody td,
.bd-content .bd-article table.table tbody td {
  padding: 0.42rem 0.48rem !important;
  border: none !important;
  border-bottom: 1px solid var(--ah-rule-light) !important;
  vertical-align: top;
  line-height: 1.46;
  overflow-wrap: break-word;
  background-color: transparent !important;
  color: var(--ah-text-body) !important;
}

.bd-content .bd-article table.ah-clean-table tbody tr:last-child td,
.bd-content div.cell_output table.dataframe tbody tr:last-child td,
.bd-content .bd-article table.table tbody tr:last-child td {
  border-bottom: none !important;
}

.bd-content .bd-article table.ah-clean-table tbody tr:hover td,
.bd-content div.cell_output table.dataframe tbody tr:hover td,
.bd-content .bd-article table.table tbody tr:hover td {
  background-color: var(--ah-row-hover) !important;
}

.bd-content .bd-article table.ah-clean-table th.num-col,
.bd-content .bd-article table.table th.text-right {
  text-align: right !important;
}

.bd-content .bd-article table.ah-clean-table td.num-col,
.bd-content .bd-article table.table td.text-right {
  text-align: right !important;
  white-space: nowrap;
}

.bd-content .bd-article table.table td:first-child,
.bd-content .bd-article table.table th:first-child {
  min-width: 7.2rem;
}

.bd-content .bd-article table.table td:last-child,
.bd-content .bd-article table.table th:last-child {
  min-width: 6.4rem;
}

.ah-breakable {
  word-break: break-all;
}

/* Khung ghi chú tối giản, không để icon tròn đè lên chữ tiêu đề */
.bd-article div.admonition:not(.hide) {
  border-radius: 4px;
  border: 1px solid var(--ah-rule-light);
  border-left: 3px solid var(--ah-navy);
  background-color: var(--ah-bg-head);
  box-shadow: none;
  margin: 1.15rem 0;
  padding: 0.8rem 1.05rem;
}

.bd-article div.admonition:not(.hide) > p.admonition-title {
  background-color: transparent !important;
  color: var(--ah-text-main) !important;
  text-shadow: none !important;
  font-weight: 650;
  font-size: 0.92rem;
  padding: 0 0 0.25rem 0 !important;
  margin-bottom: 0.2rem;
}

.bd-article div.admonition:not(.hide) > p.admonition-title::before,
.bd-article div.admonition:not(.hide) > p.admonition-title::after {
  content: none !important;
  display: none !important;
}

/* Nút mở mã nguồn và khối mã Python tương thích cả Sáng & Tối */
.bd-article details.admonition.hide.above-input {
  border: none !important;
  background: transparent !important;
  padding: 0 !important;
  margin: 0.35rem 0 0.55rem 0 !important;
}

.bd-article details.admonition.hide.above-input > summary {
  display: inline-flex !important;
  align-items: center;
  padding: 0.22rem 0.65rem !important;
  border-radius: 4px;
  border: 1px solid var(--ah-rule-light) !important;
  background-color: var(--ah-bg-head) !important;
  font-size: 0.79rem;
  color: var(--ah-text-muted) !important;
  cursor: pointer;
}

.bd-article details.admonition.hide > summary span,
html[data-theme="dark"] .bd-article details.hide summary span {
  color: inherit !important;
}

.bd-article div.cell > div.cell_input,
.bd-article details.admonition.hide[open] div.cell_input {
  background-color: var(--ah-bg-head) !important;
  border: 1px solid var(--ah-rule-light) !important;
  border-left: 3px solid var(--ah-navy) !important;
  border-radius: 4px !important;
  margin-top: 0.4rem !important;
}

.bd-article div.cell_input div.highlight {
  background-color: transparent !important;
}

/* Biểu đồ matplotlib giữ nền sáng dịu mắt, không bị bộ lọc brightness(.8) làm xỉn màu ở chế độ Tối */
.bd-content .bd-article .cell_output img,
html[data-theme="dark"] .bd-content .bd-article .cell_output img {
  display: block;
  max-width: 100%;
  height: auto;
  margin: 0.85rem auto;
  padding: 0.45rem !important;
  background-color: var(--ah-fig-bg) !important;
  border: 1px solid var(--ah-rule-light) !important;
  border-radius: 4px !important;
  box-shadow: none !important;
  filter: none !important;
}

html[data-theme="dark"] .bd-content .bd-article .cell_output img {
  filter: brightness(0.95) !important;
}

.ah-footer-note {
  font-size: 0.81rem;
  color: var(--ah-text-muted);
  margin-top: 0.3rem;
}
""".strip()


# ==================== GHI TOÀN BỘ JUPYTER BOOK & KIỂM ĐỊNH ====================

def write_book(workspace: Path, output: Path, do_build: bool = False) -> Path:
    if output.exists():
        shutil.rmtree(output)
    (output / "chapters").mkdir(parents=True)
    (output / "_static").mkdir(parents=True)
    (output / ".github/workflows").mkdir(parents=True)

    summary = build_report_summary(workspace)
    summary_json_str = json.dumps(summary, ensure_ascii=False, indent=2) + "\n"
    for forbidden in ("/home/", "/content/", "drive.google", "Robertson20192", "hcbc.tex"):
        assert forbidden not in summary_json_str, f"Leak check failed on {forbidden!r}"
    (output / "report_summary.json").write_text(summary_json_str, encoding="utf-8")

    for name, builder in chapter_builders(summary):
        nbformat.write(_make_nb(builder()), output / "chapters" / f"{name}.ipynb")

    # Chương 11: Tài liệu tham khảo chuẩn APA 7th Edition
    (output / "chapters/11_references.md").write_text(dedent(f"""
    # Tài liệu tham khảo

    Danh mục tài liệu tham khảo dưới đây được trình bày theo chuẩn trích dẫn APA (Ấn bản lần thứ 7), bao gồm các văn bản đặc tả của học phần, tài liệu kỹ thuật từ nhà cung cấp dữ liệu, các công trình khoa học nền tảng và các kho lưu trữ công khai của nhóm.

    ## 1. Đặc tả học phần và hướng dẫn chính thức

    - Bộ môn Khoa học Máy tính, Khoa Công nghệ Thông tin, Trường Đại học Khoa học Tự nhiên, ĐHQG-HCM. (2026a). *arXiv Project - Problem Statements (Introduction to Data Science Lab Book)*. {ROOT_STMT}
    - Bộ môn Khoa học Máy tính, Khoa Công nghệ Thông tin, Trường Đại học Khoa học Tự nhiên, ĐHQG-HCM. (2026b). *Project Milestone 1 - Data Crawling*. {M1_STMT}
    - Bộ môn Khoa học Máy tính, Khoa Công nghệ Thông tin, Trường Đại học Khoa học Tự nhiên, ĐHQG-HCM. (2026c). *Project Milestone 2 - Hierarchical Parsing and Standardization*. {M2_STMT}
    - Bộ môn Khoa học Máy tính, Khoa Công nghệ Thông tin, Trường Đại học Khoa học Tự nhiên, ĐHQG-HCM. (2026d). *Project Milestone 3 - Reference Matching Pipeline*. {M3_STMT}
    - Giảng viên phụ trách thực hành môn Nhập môn Khoa học dữ liệu. (2026). *Bảng giải đáp thắc mắc đồ án (QA Replies 2627-1 - Milestones 1, 2 & 3)* [Bảng tính trực tuyến]. Google Sheets. {QA_URL}

    ## 2. Giao thức thu thập, công trình nền tảng và công cụ kỹ thuật

    - Allen Institute for AI. (2026). *Semantic Scholar Academic Graph API documentation*. https://api.semanticscholar.org/api-docs/graph
    - Ammar, W., Groeneveld, D., Bhagavatula, C., Beltagy, I., Crawford, M., Downey, D., Dunkelberger, J., Elgohary, A., Feldman, S., Ha, V., Kinney, R., Kohlmeier, S., Lo, K., Murray, T., Ooi, H.-H., Peters, M., Power, J., Skjonsberg, S., Wang, L., ... Etzioni, O. (2018). Construction of the literature graph in Semantic Scholar. *Proceedings of the 2018 Conference of the North American Chapter of the Association for Computational Linguistics: Human Language Technologies (NAACL-HLT)*, 3, 84-91. https://arxiv.org/abs/1805.02234
    - Apache Arrow Developers. (2026). *PyArrow: Python library for Apache Arrow and Parquet columnar storage*. https://arrow.apache.org/docs/python/
    - arXiv API Discussion. (2025). *OAI-PMH endpoint cutover (`oaipmh.arxiv.org`)*. Google Groups. https://groups.google.com/a/arxiv.org/g/api/c/4Cm8bc7A6JM
    - arXiv.org. (1999). *Open Archives Initiative (OAI-PMH) & Terms of Use for arXiv APIs*. Cornell University. https://info.arxiv.org/help/api/tou.html
    - arXiv.org. (2007). *arXiv API User's Manual*. Cornell University. https://info.arxiv.org/help/api/user-manual.html
    - arXiv.org. (2009). *arXiv Bulk Data Access and Full-text Harvesting*. Cornell University. https://info.arxiv.org/help/bulk_data.html
    - Executable Books Community. (2025). *Jupyter Book: Open source project for building publication-quality books and documents from computational material* (Version 1.0) [Phần mềm máy tính]. https://jupyterbook.org/
    - Ginev, D., Stamerjohanns, H., Miller, B. R., & arXiv Team. (2024). *HTML papers on arXiv - why it is important, and how we made it happen* (arXiv Preprint arXiv:2402.08954). https://arxiv.org/abs/2402.08954
    - Hugging Face. (2026). *Datasets & Hub Parquet format specification*. https://huggingface.co/docs/datasets/
    - Ke, G., Meng, Q., Finley, T., Wang, T., Chen, W., Ma, W., Ye, Q., & Liu, T.-Y. (2017). LightGBM: A highly efficient gradient boosting decision tree. *Advances in Neural Information Processing Systems (NeurIPS)*, 30, 3146-3154.
    - Kinney, R., Anastasiades, C., Authur, R., Beltagy, I., Bragg, J., Buraczynski, A., Cachola, I., Candra, S., Chandrasekhar, Y., Cohan, A., Crawford, M., Downey, D., Dunkelberger, J., Etzioni, O., Evans, R., Feldman, S., Gorney, J., Graham, D., Hu, F., ... Weld, D. S. (2023). *The Semantic Scholar Open Data Platform* (arXiv Preprint arXiv:2301.10140). https://arxiv.org/abs/2301.10140
    - Pedregosa, F., Varoquaux, G., Gramfort, A., Michel, V., Thirion, B., Grisel, O., Blondel, M., Prettenhofer, P., Weiss, R., Dubourg, V., Vanderplas, J., Passos, A., Cournapeau, D., Brucher, M., Perrot, M., & Duchesnay, E. (2011). Scikit-learn: Machine learning in Python. *Journal of Machine Learning Research*, 12, 2825-2830.
    - Schwab, L. (2015-2026). *arxiv.py: Python wrapper for the arXiv API* [Phần mềm máy tính]. GitHub. https://github.com/lukasschwab/arxiv.py

    ## 3. Các kho lưu trữ công khai của nhóm thực hiện

    - Nhóm arXiv Harvester. (2026a). *arXiv Harvester: Mã nguồn thu thập đa phiên bản, phân tích cấu trúc LaTeX và khớp trích dẫn BibTeX trên 25.000 bài báo* [Kho mã nguồn]. GitHub. {SOURCE_REPO}/tree/main
    - Nhóm arXiv Harvester. (2026b). *Bảng phân công nhiệm vụ và đóng góp của 5 thành viên*. GitHub. {SOURCE_REPO}/blob/main/README.md#team--contributors
    - Nhóm arXiv Harvester. (2026c). *Báo cáo kỹ thuật Milestone 1 và Milestone 2 trên 25.000 bài báo* [Jupyter Book]. GitHub Pages. {BOOK_URL}
    - Nhóm arXiv Harvester. (2026d). *arXiv Harvester Data: Bộ dữ liệu 6 bảng Parquet trên 25.000 bài báo (M1 đến M3)* [Bộ dữ liệu công khai]. Hugging Face. {HF_REPO}
    """).strip() + "\n", encoding="utf-8")

    # Chương 13: Phụ lục C - Giải trình giải đáp thắc mắc của giảng viên (2 tab gid=0 và gid=1696475180)
    (output / "chapters/13_teacher_qa.md").write_text(dedent(f"""
    # Phụ lục C: Giải trình giải đáp thắc mắc của giảng viên

    Nguồn đối chiếu: [Bảng giải đáp thắc mắc của giảng viên (học kỳ 2627-1)]({QA_URL}). Trong bảng tính gốc, dòng 1 là tiêu đề cột (`STT | Câu hỏi và thắc mắc | Phản hồi`), do đó câu hỏi có thứ tự `STT = k` nằm ở dòng `k + 1` và các liên kết dưới đây trỏ trực tiếp tới vùng ô `A...:C...` tương ứng.

    ## C.1. Các hướng dẫn thuộc Milestone 1 (`gid=0`)

    | Câu hỏi đối chiếu | Nội dung hướng dẫn của giảng viên | Giải pháp thực hiện và số liệu của nhóm | Chương trình bày |
    |---|---|---|---|
    | [M1 - STT 1 & 5]({QA_URL}#gid=0&range=A2:C6) | Thu thập đúng dải mã arXiv được cấp cho từng thành viên (không lọc theo chuyên ngành); khuyến khích dùng chung mã nguồn cho cả nhóm để tiết kiệm tài nguyên. | Thu thập đủ 25.000 mã arXiv của 5 thành viên (0 trùng chéo), vận hành chung một bộ mã nguồn (`src/crawler/`) và hợp nhất qua `merge_shards.py`. | Tổng quan M1, 1.1 |
    | [M1 - STT 6 & 16]({QA_URL}#gid=0&range=A7:D7) ([dòng 17]({QA_URL}#gid=0&range=A17:C17)) | Giữ nguyên một địa chỉ URL Jupyter Book cố định cho cả M1 và M2 (bố cục gồm 2 phần chính tương ứng M1 và M2); được tiếp tục cập nhật hoàn thiện đến hạn nộp Poster. | Duy trì cố định địa chỉ `{BOOK_URL}` xuyên suốt từ bản tiến độ ban đầu lên đủ 25.000 bài báo, giữ nguyên cấu trúc các chương M1 và M2. | Trang chủ, Toàn sách |
    | [M1 - STT 9, 12, 13 & 15]({QA_URL}#gid=0&range=A10:C16) | Thông số thời gian chạy, RAM và đĩa phải đo trên Google Colab chỉ dùng CPU trên trọn bộ dữ liệu nhóm; thời gian chờ/thử lại tính vào tổng thời gian chạy; được chia nhiều phiên kèm nhật ký đối chiếu. | Cả M1 và M2 đều đo trên Google Colab chỉ dùng CPU; M2 chạy 5 phiên độc lập không gối giờ, chạy mới hoàn toàn (`reused = 0`), tổng hợp qua `benchmark_sessions.py` (18.692,09 giây, RAM đỉnh 845,34 MiB). | Chương 1.5, 2.3 |
    | [M1 - STT 11 & dòng 27]({QA_URL}#gid=0&range=A12:C12) ([dòng 27]({QA_URL}#gid=0&range=A27:C27)) | Cho phép chạy bù nhiều lượt để nâng độ phủ; khuyến nghị tính thời gian nghỉ tối thiểu 3 giây sau khi tải xong yêu cầu trước để tránh bị chặn IP. | Tách khóa nhịp arXiv (nghỉ tối thiểu 3,0 giây sau mỗi lượt tải) khỏi lô Semantic Scholar, hỗ trợ nối tiếp HTTP `Range` và chạy bù `--resume` cho phân vùng TRI đủ 5.000/5.000 bài. | Chương 1.2, 1.5 |
    | [M1 - STT 14 & 21]({QA_URL}#gid=0&range=A15:C15) ([dòng 22]({QA_URL}#gid=0&range=A22:C22)) | Chương trình Chuẩn trình bày Jupyter Book bằng Tiếng Việt, bố cục rõ ràng trên GitHub Pages và ghi đầy đủ họ tên các thành viên. | Toàn bộ nội dung, bảng số liệu, biểu đồ và phụ lục được biên soạn bằng Tiếng Việt, kèm bảng phân công chi tiết của 5 thành viên tại trang chủ. | Trang chủ, Toàn sách |
    | [M1 - STT 18]({QA_URL}#gid=0&range=A19:C19) | Với bài thiếu `.bib` và `\\bibitem` trong `.tex` nhưng có tệp `.bbl`, nhóm giữ lại `.bbl` và chuyển đổi sang định dạng BibTeX để bảo toàn nguồn tham khảo. | Danh sách lọc của trình tải nguồn giữ `.tex`, `.bib` và `.bbl`; ở M2, `bibliography.py` phân tích trực tiếp các mục `\\bibitem` trong tệp `.bbl` để hợp nhất xuyên phiên bản. | Chương 1.2, 2.2 |
    | [M1 - STT 19 & 20]({QA_URL}#gid=0&range=A20:C21) | Trường `ref_submission_date` có thể lấy từ `publicationDate` của Semantic Scholar hoặc đối chiếu qua mã arXiv. | Sử dụng `publicationDate` chuẩn ISO từ Semantic Scholar kết hợp đối soát lịch sử phiên bản qua `oaipmh.arxiv.org`, lưu rõ nguồn gốc trường, không tự suy diễn ngày từ năm. | Chương 1.1, 1.3 |
    | [M1 - STT 23]({QA_URL}#gid=0&range=A24:C24) | Bài mới Semantic Scholar trả 404 thì ghi nhận lỗi và giải thích; phiên bản `/src/<id>vN` trả 404 giữ bản ghi rỗng và đánh dấu 404; ghi rõ ngày thu thập; được lưu `references` theo từng bài. | Thống kê tách biệt `not_indexed` (4 bài), `api_error` (167 bài), `not_found_verified` (169 phiên bản HTTP 404) và `empty_verified` (2.764 phiên bản chỉ có PDF hoặc thiếu `.tex`). | Chương 1.2, 1.3, Thảo luận |

    ## C.2. Các hướng dẫn thuộc Milestone 2 (`gid=1696475180`)

    | Câu hỏi đối chiếu | Nội dung hướng dẫn của giảng viên | Giải pháp thực hiện và số liệu của nhóm | Chương trình bày |
    |---|---|---|---|
    | [M2 - STT 1]({QA_URL}#gid=1696475180&range=A2:C2) | Tiêu chí tính tương tác của Jupyter Book đánh giá khả năng trực quan hóa rõ ràng và hỗ trợ tra cứu thông tin hợp lý tùy theo loại dữ liệu thống kê. | Toàn bộ bảng biểu và đồ thị được thực thi động khi biên dịch (`execute_notebooks: force` dưới cờ `-W`), kết hợp các đoạn mã minh họa chạy trực tiếp trên thư viện `parser` có thể mở xem chi tiết, tra cứu toàn văn tiếng Việt trên trình duyệt và liên kết trực tiếp với trình xem dữ liệu trên Hugging Face. | Chương 2.1, 2.2, Phụ lục A |
    | [M2 - STT 2]({QA_URL}#gid=1696475180&range=A3:C3) | Cho phép trình phân tích đọc tệp `.bbl` của phiên bản, chuẩn hóa thành các mục BibTeX và ghi trực tiếp vào bảng `bibtex` Parquet của M2; các tệp `.bbl` rỗng hoặc lỗi cần ghi chú rõ trong báo cáo. | `src/parser/bibliography.py` trích xuất trực tiếp các trường (`author`, `title`, `year`, `doi`, `url`, `eprint`, `journal`) từ `.bbl` vào bảng `bibtex` (1.177.293 dòng sau khử trùng); đồng thời ghi nhận rõ 621 phiên bản có tệp `.bbl` rỗng hoặc định dạng riêng trong bảng chẩn đoán. | Chương 2.2, Thảo luận |

    ## C.3. Các hướng dẫn thuộc Milestone 3 (`gid=1061532440`)

    | Câu hỏi đối chiếu | Nội dung hướng dẫn của giảng viên | Giải pháp thực hiện và số liệu của nhóm | Tài liệu / Sản phẩm |
    |---|---|---|---|
    | [M3 - STT 1 & 2]({QA_URL}#gid=1061532440&range=A2:C3) | Mỗi thành viên thực hiện đánh giá trên phần dữ liệu 5.000 bài thuộc dải mã đã bốc ở M1; gộp mã nguồn chung và tách gói dữ liệu riêng theo thành viên nếu nộp trên Hugging Face cá nhân. | Nhóm huấn luyện trên dải hợp nhất 25.000 bài (5 thành viên x 5.000 bài), phát hành trọn bộ 6 bảng tại Hugging Face chung và tách 5 gói cá nhân độc lập (`build/hf_member_datasets/2412*`) bảo toàn đủ 6 bảng. | `tools/split_hf_by_member.py`, Poster Mục 4 |
    | [M3 - STT 4]({QA_URL}#gid=1061532440&range=A5:C5) | Tập gán nhãn thủ công cần đủ ít nhất 20 cặp khớp hợp lệ mỗi bài báo; không đưa các mục `null` ngoài arXiv vào mẫu số $\\lvert Q \\rvert$ khi tính MRR@5; có thể đọc trực tiếp dữ liệu M1 và M2 cục bộ không cần tải lại từ Hugging Face. | Rà soát `labels/manual_labels_reviewed.jsonl` trên 25 bài chọn ngẫu nhiên chia đều (5 bài/người, mọi bài đều đạt từ 21 đến 96 cặp dương có đích arXiv, thay bài `2407.15449` chỉ có 13 cặp dương bằng `2407.16726` có 37 cặp dương) và tính MRR@5 chính theo $\\lvert Q \\rvert$ kèm số liệu quy đổi toàn bảng. | `labels/`, README, Poster Mục 5 và 6 |
    | [M3 - STT 7, 8 & 9]({QA_URL}#gid=1061532440&range=A8:C10) | Được giữ các mục `groundtruth_arxiv_id = null` trong bảng `predictions` để bảo toàn cấu trúc bảng phẳng trên trình xem dữ liệu Hugging Face; nghiêm cấm dùng LLM hay mô hình tiền huấn luyện; đảm bảo đồng bộ số liệu giữa Hugging Face, Jupyter Book và Poster. | Bảng `predictions` giữ nguyên tất cả mục BibTeX của 3.022 bài, sử dụng 100% học máy cổ điển (LightGBM xếp hạng kết hợp TF-IDF trên tập huấn luyện và 25 đặc trưng gồm ngữ cảnh M2) và đồng bộ tự động từ tệp JSON thực nghiệm sang Jupyter Book, thẻ mô tả bộ dữ liệu Hugging Face và Poster A2. | `src/matching/`, `docs/09`, Poster |
    | [M3 - STT 10]({QA_URL}#gid=1061532440&range=A11:C11) | Cần kiểm chứng tính ổn định khi tập kiểm thử nhỏ và khi siêu dữ liệu `.bbl` bị nhiễu hoặc rút gọn. | Bổ sung khoảng tin cậy 95% (Bootstrap) theo cụm bài báo (`n_boot = 2.000`), kiểm định chéo 5 phần trên cả 25 bài gán nhãn thủ công và kiểm thử suy giảm siêu dữ liệu qua 4 kịch bản từ S0 đến S3 (từ dữ liệu gốc S0 đến ẩn tiêu đề S3) kèm phân tích loại bỏ đặc trưng từ A1 đến A3 (từ siêu dữ liệu cơ bản A1, thêm đặc trưng tương đối A2 đến đủ ngữ cảnh M2 ở A3). | `src/matching/analysis.py`, `docs/09`, Poster Mục 6 |
    """).strip() + "\n", encoding="utf-8")

    # Trang chủ index.md học thuật tối giản, đi thẳng vào nội dung và số liệu
    (output / "index.md").write_text(dedent(f"""
    # Báo cáo kỹ thuật: Thu thập và phân tích cấu trúc 25.000 bài báo arXiv

    **Học phần:** Nhập môn Khoa học Dữ liệu (Chương trình Chuẩn), Khoa Công nghệ Thông tin, Trường Đại học Khoa học Tự nhiên, ĐHQG-HCM

    **Quy mô thực nghiệm:** 25.000 bài báo (41.498 phiên bản, chia đều cho 5 thành viên) | **Môi trường đo kiểm:** Google Colab tiêu chuẩn chỉ dùng CPU | **Cập nhật:** {summary['report_date']}

    Báo cáo này trình bày thiết kế hệ thống, kết quả kiểm toán dữ liệu và thông số hiệu năng của nhóm qua hai giai đoạn **Milestone 1 (M1: Thu thập dữ liệu đa phiên bản và mạng trích dẫn)** và **Milestone 2 (M2: Phân tích cấu trúc phân cấp LaTeX, chuẩn hóa và khử trùng xuyên phiên bản)**. Toàn bộ bảng số liệu và biểu đồ trong các chương được tính toán trực tiếp khi biên dịch Jupyter Book.

    - **Kho mã nguồn hệ thống (M1 đến M3):** [{SOURCE_REPO}]({SOURCE_REPO}/tree/main)
    - **Bộ dữ liệu công khai 6 bảng Parquet trên Hugging Face (3,92 GiB):** [{HF_REPO}]({HF_REPO})
    - **Sổ tay thực nghiệm Milestone 3 (M3: Khớp trích dẫn):** [`docs/09_m3_feature_eda_and_matching.ipynb`]({SOURCE_REPO}/blob/main/docs/09_m3_feature_eda_and_matching.ipynb)
    - **Văn bản đặc tả học phần:** [Milestone 1: Thu thập dữ liệu]({M1_STMT}) | [Milestone 2: Phân tích cấu trúc]({M2_STMT}) | [Milestone 3: Khớp trích dẫn]({M3_STMT})

    ## 1. Bảng tổng hợp kết quả thực nghiệm toàn nhóm

    | Hạng mục kiểm định | Kết quả xác minh | Chi tiết kỹ thuật |
    |:---|---:|:---|
    | Tổng số bài báo hợp nhất (5 thành viên) | 25.000 / 25.000 | Không trùng lặp chéo; đã hoàn tất chạy bù `--resume` trên Google Colab chỉ dùng CPU cho phân vùng 24120470 |
    | Tổng số phiên bản và nguồn đã kiểm toán (M1) | 41.487 / 41.498 | 38.554 bản có TeX (92,91%); 2.764 bản chỉ có PDF hoặc thiếu `.tex`; 169 bản HTTP 404 |
    | Giảm dung lượng nhờ lọc tệp nhị phân khi giải nén | -89,30% | Trung bình từ 9.944.811,28 byte xuống 1.064.255,92 byte/bài; kho nguồn sạch 22,72 GiB |
    | Mạng lưới trích dẫn M1 (tầng trung gian `working` / bảng `references`) | 976.351 / 456.149 | 0 trích dẫn mồ côi; trung bình 38,92 trích dẫn/bài trên 24.277 bài xác minh từ Semantic Scholar |
    | Hiệu năng trình thu thập M1 trên Google Colab chỉ dùng CPU | 8,06 đến 8,35 giây/bài | RAM đỉnh 1.227,73 MiB (RAM trung bình gia quyền 686,54 MiB); khám phá danh mục từ 2.094,9 đến 2.141,0 giây |
    | Kết quả phân tích cây cấu trúc M2 trên nguồn TeX | 37.528 / 38.554 | 33.025 bản `success` (85,66%) và 4.503 bản `partial` (11,68%), tổng cộng 97,34% dựng được cây |
    | Quy mô 3 bảng M2 sau khử trùng xuyên phiên bản | 38.715.592 dòng | `elements`: 15.006.000 (-35,04%); `hierarchy`: 22.532.299; `bibtex`: 1.177.293 (-35,83%) |
    | Kiểm chuẩn cấu trúc 5 bảng (`validate_project`) | `True` (0 lỗi) | Đối soát toàn vẹn khóa chính, khóa ngoại xuyên bảng và tính phi chu trình DAG bằng SQLite |
    | Hiệu năng trình phân tích M2 trên Google Colab chỉ dùng CPU | 18.692,09 giây | 5 giờ 11 phút 32 giây (0,7477 giây/bài, 5 phiên độc lập); RAM đỉnh 845,34 MiB (trung bình 240,00 MiB) |
    | Dung lượng lưu trữ đầu ra (`parsed/` M2 / Hugging Face 6 bảng) | 3,93 GiB / 3,92 GiB | Đối chiếu chi tiết giữa các bậc đóng gói ngay bên dưới |

    ```{'{'}note{'}'}
    **Đối chiếu dung lượng lưu trữ và liên kết sang Milestone 3:**
    - **3,89 GiB** (4.179.768.447 byte): Tổng dung lượng 75.000 tệp Parquet thuần của M2 (`elements`, `hierarchy`, `bibtex`) cộng gộp từ 5 phiên thành viên.
    - **3,93 GiB** (4.215.352.479 byte): Dung lượng thư mục `parsed/` hợp nhất toàn nhóm ở M2 (cộng thêm 35.584.032 byte của ba tệp JSON quản trị `manifest.json`, `stats.json`, `project_validation.json`).
    - **3,92 GiB** (4.209.114.060 byte, 38 phân mảnh, 39.361.068 dòng): Dung lượng trọn bộ 6 bảng Parquet xuất bản trên Hugging Face (`papers`, `references`, `elements`, `hierarchy`, `bibtex` và bảng `predictions` gồm 164.327 dòng / 5,56 MiB của Milestone 3 với kết quả LightGBM xếp hạng đạt MRR@5 = 0,9974 trên `|Q| = 194` cặp khớp của tập kiểm thử, khoảng tin cậy 95% `[0,9953; 1,0000]`, quy đổi toàn bảng `0,3354`) sau khi gộp thành các phân mảnh nén Snappy.
    ```

    ## 2. Nhóm thực hiện và phân công phụ trách

    | Thành viên | MSSV | GitHub | Dải mã arXiv (5.000 bài/người) | Nội dung phụ trách chính |
    |:---|:---:|:---|:---:|:---|
    | **Nguyễn Quốc Đạt** | 24120282 | [@NguyenQuocDat06-AI](https://github.com/NguyenQuocDat06-AI) | 2412.18848 - 2501.02641 | Khám phá danh mục, lịch sử phiên bản, chính sách truy vấn, CI và tài liệu |
    | **Nguyễn Đình Tuấn** | 24120237 | [@tuan0306](https://github.com/tuan0306) | 2502.03235 - 2502.08234 | Tải nguồn đa phiên bản, nối tiếp HTTP Range, kiểm toán nguồn, sao lưu và mô hình M3 |
    | **Trần Nguyên Tân** | 24120438 | [@nguyentan10052006-cmyk](https://github.com/nguyentan10052006-cmyk) | 2407.12839 - 2407.17838 | Truy vấn lô Semantic Scholar, tải bù trích dẫn, tiền xử lý và gán nhãn M3 |
    | **Dương Phan Minh Trí** | 24120470 | [@takryudor](https://github.com/takryudor) | 2406.17938 - 2407.02838 | Thiết kế cấu trúc bảng Parquet, hợp nhất phân vùng, trình phân tích LaTeX/BibTeX và đặc trưng M3 |
    | **Trịnh Vỹ Triết** | 24120474 | [@AIVIETNAM-AIO-Triet-Descartes](https://github.com/AIVIETNAM-AIO-Triet-Descartes) | 2406.12938 - 2406.17937 | Giao diện dòng lệnh, điều phối chạy Colab/Kaggle, đo tài nguyên, Jupyter Book và đóng gói Hugging Face |

    ## 3. Cấu trúc nội dung báo cáo

    1. **Phần 1: Milestone 1 (Thu thập dữ liệu)**: [Tổng quan M1](chapters/00_m1_overview.ipynb), [1.1. Khám phá danh mục và lịch sử phiên bản](chapters/01_discovery_and_versions.ipynb), [1.2. Tải nguồn và lọc tệp nhị phân](chapters/02_source_download_and_cleaning.ipynb), [1.3. Thu thập tài liệu tham khảo Semantic Scholar](chapters/03_reference_extraction.ipynb), [1.4. Mô hình 5 bảng và kiểm chuẩn](chapters/04_schema_and_data_quality.ipynb), [1.5. Đánh giá hiệu năng M1 trên Colab chỉ dùng CPU](chapters/05_performance_benchmark.ipynb).
    2. **Phần 2: Milestone 2 (Phân tích và chuẩn hóa)**: [Tổng quan M2](chapters/00_m2_overview.ipynb), [2.1. Gom tệp nguồn và dựng cây phân cấp](chapters/06_parsing_and_hierarchy.ipynb), [2.2. Chuẩn hóa văn bản/toán học và khử trùng](chapters/07_standardization_and_deduplication.ipynb), [2.3. Đánh giá hiệu năng M2 trên Colab chỉ dùng CPU](chapters/08_parser_benchmark.ipynb).
    3. **Phần 3: Tổng hợp và phụ lục**: [Thảo luận, phân tích lỗi và kết luận](chapters/12_discussion_and_conclusion.ipynb), [Phụ lục A: Tái lập thực nghiệm](chapters/09_reproducibility.ipynb), [Phụ lục B: Đối chiếu yêu cầu và giới hạn](chapters/10_requirements_and_limitations.ipynb), [Phụ lục C: Giải trình giải đáp thắc mắc](chapters/13_teacher_qa.md), [Tài liệu tham khảo](chapters/11_references.md).
    """).strip() + "\n", encoding="utf-8")

    # Mục lục rõ ràng, giữ nguyên 100% đường dẫn chapters/*.html
    (output / "_toc.yml").write_text(dedent("""
    format: jb-book
    root: index
    parts:
      - caption: "Phần 1: Milestone 1 (Thu thập dữ liệu)"
        chapters:
          - file: chapters/00_m1_overview
            title: "Tổng quan Milestone 1"
          - file: chapters/01_discovery_and_versions
            title: "1.1. Khám phá danh mục và phiên bản"
          - file: chapters/02_source_download_and_cleaning
            title: "1.2. Tải nguồn, lọc ảnh và kiểm toán"
          - file: chapters/03_reference_extraction
            title: "1.3. Trích dẫn Semantic Scholar"
          - file: chapters/04_schema_and_data_quality
            title: "1.4. Mô hình 5 bảng và kiểm chuẩn"
          - file: chapters/05_performance_benchmark
            title: "1.5. Hiệu năng M1 (Colab chỉ dùng CPU)"

      - caption: "Phần 2: Milestone 2 (Phân tích và chuẩn hóa)"
        chapters:
          - file: chapters/00_m2_overview
            title: "Tổng quan Milestone 2"
          - file: chapters/06_parsing_and_hierarchy
            title: "2.1. Gom tệp và dựng cây phân cấp"
          - file: chapters/07_standardization_and_deduplication
            title: "2.2. Chuẩn hóa LaTeX và khử trùng"
          - file: chapters/08_parser_benchmark
            title: "2.3. Hiệu năng M2 (Colab chỉ dùng CPU)"

      - caption: "Phần 3: Tổng hợp và phụ lục"
        chapters:
          - file: chapters/12_discussion_and_conclusion
            title: "Thảo luận, phân tích lỗi và kết luận"
          - file: chapters/09_reproducibility
            title: "Phụ lục A: Tái lập thực nghiệm"
          - file: chapters/10_requirements_and_limitations
            title: "Phụ lục B: Đối chiếu yêu cầu"
          - file: chapters/13_teacher_qa
            title: "Phụ lục C: Giải trình thắc mắc"
          - file: chapters/11_references
            title: "Tài liệu tham khảo"
    """).strip() + "\n", encoding="utf-8")

    (output / "_config.yml").write_text(dedent(f"""
    title: "arXiv Harvester: Báo cáo kỹ thuật M1 và M2"
    author: "Nhóm arXiv Harvester (ĐHKHTN, ĐHQG-HCM)"
    copyright: "2026 - Nhóm arXiv Harvester, Nhập môn Khoa học Dữ liệu"

    only_build_toc_files: true
    exclude_patterns:
      - _build
      - README.md
      - "**.ipynb_checkpoints"
      - .jupyter_cache

    repository:
      url: {BOOK_REPO}
      branch: main

    html:
      home_page_in_navbar: true
      use_repository_button: true
      use_issues_button: true
      use_edit_page_button: false
      use_multitoc_numbering: false
      baseurl: {BOOK_URL}
      extra_footer: |
        <div class="ah-footer-note">
          Quy mô: 25.000 bài báo (41.498 phiên bản) trên Google Colab chỉ dùng CPU |
          Mã nguồn: <a href="{SOURCE_REPO}" target="_blank" rel="noopener">arxiv-harvester</a> |
          Dữ liệu: <a href="{HF_REPO}" target="_blank" rel="noopener">Hugging Face (3,92 GiB)</a>
        </div>

    parse:
      myst_enable_extensions:
        - colon_fence
        - dollarmath
        - amsmath
        - deflist
        - attrs_inline
        - attrs_block
        - substitution
        - tasklist

    execute:
      execute_notebooks: force
      allow_errors: false
      timeout: 600

    sphinx:
      recursive_update: true
      config:
        language: vi
        nb_execution_raise_on_error: true
        html_theme_options:
          use_source_button: true
          use_download_button: true
          use_fullscreen_button: true
          show_navbar_depth: 2
          collapse_navbar: false
          toc_title: "Mục lục trang"
          search_bar_text: "Tìm kiếm nội dung..."
          icon_links:
            - name: "Mã nguồn hệ thống (GitHub)"
              url: "{SOURCE_REPO}"
              icon: "fa-brands fa-github"
              type: "fontawesome"
            - name: "Bộ dữ liệu Hugging Face"
              url: "{HF_REPO}"
              icon: "fa-solid fa-database"
              type: "fontawesome"
    """).strip() + "\n", encoding="utf-8")

    (output / "_static/custom.css").write_text(CUSTOM_CSS + "\n", encoding="utf-8")

    (output / ".gitignore").write_text("_build/\n.jupyter_cache/\n__pycache__/\n.ipynb_checkpoints/\n", encoding="utf-8")
    (output / ".gitattributes").write_text("* -text\n", encoding="utf-8")
    (output / "requirements.txt").write_text(dedent(f"""
    jupyter-book==1.0.4.post1
    pandas==3.1.1
    pyarrow==26.0.1
    matplotlib==3.11.2
    nbformat==5.11.1
    arxiv-harvester @ git+{SOURCE_REPO}.git@main
    """).strip() + "\n", encoding="utf-8")

    (output / "README.md").write_text(dedent(f"""
    # Báo cáo kỹ thuật Jupyter Book M1 & M2 (25.000 bài báo)

    - **Địa chỉ xuất bản cố định:** {BOOK_URL}
    - **Kho mã nguồn hệ thống (M1 đến M3):** {SOURCE_REPO}
    - **Bộ dữ liệu 6 bảng Parquet trên Hugging Face (3,92 GiB):** {HF_REPO}

    ```bash
    python -m pip install -r requirements.txt
    jupyter-book build . --all -W
    ```

    Mọi bảng thống kê và biểu đồ được sinh trực tiếp từ `report_summary.json` cùng mã nguồn thư viện `parser` tại thời điểm biên dịch Jupyter Book.
    """).strip() + "\n", encoding="utf-8")

    (output / ".github/workflows/pages.yml").write_text(dedent("""
    name: Build and deploy Jupyter Book
    on:
      push:
        branches: [main]
      workflow_dispatch:
    permissions:
      contents: read
      pages: write
      id-token: write
    concurrency:
      group: pages
      cancel-in-progress: false
    jobs:
      pages:
        runs-on: ubuntu-latest
        environment:
          name: github-pages
          url: ${{ steps.deployment.outputs.page_url }}
        steps:
          - uses: actions/checkout@v4
          - uses: actions/setup-python@v5
            with:
              python-version: '3.12'
              cache: pip
          - run: python -m pip install -r requirements.txt
          - run: jupyter-book build . --all -W
            env:
              PYTHONPATH: ${{ github.workspace }}
          - uses: actions/configure-pages@v5
          - uses: actions/upload-pages-artifact@v4
            with:
              name: github-pages-${{ github.run_id }}-${{ github.run_attempt }}
              path: _build/html
          - name: Deploy
            id: deployment
            uses: actions/deploy-pages@v4
            with:
              artifact_name: github-pages-${{ github.run_id }}-${{ github.run_attempt }}
              timeout: 1200000
    """).strip() + "\n", encoding="utf-8")

    if do_build:
        jb_bin = Path(sys.executable).with_name("jupyter-book")
        subprocess.run([str(jb_bin), "build", str(output), "--all", "-W"], check=True)
    return output


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--workspace", type=Path, default=Path("build/m2_workspace"))
    parser.add_argument("--output", type=Path, default=Path("build/m2_book_staging"))
    parser.add_argument("--build", action="store_true")
    args = parser.parse_args()
    out = write_book(args.workspace, args.output, do_build=args.build)
    print("BOOK_READY:", out)


if __name__ == "__main__":
    main()
