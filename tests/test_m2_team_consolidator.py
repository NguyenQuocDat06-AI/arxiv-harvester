"""Tests for 5-member 25,000-paper consolidation and validation orchestrator."""
from __future__ import annotations

from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import sys
import tarfile

import pyarrow as pa
import pyarrow.parquet as pq
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))

import m2_team_consolidator as consolidator  # noqa: E402
from src.crawler.observations import save_observations  # noqa: E402
from src.crawler.storage import save_publications_parquet, save_references_parquet  # noqa: E402
from src.parser.statistics import summarize  # noqa: E402
from src.parser.storage import SCHEMAS, write_parquet  # noqa: E402
from src.parser.validation import validate_project  # noqa: E402


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _element_id(arxiv_id: str, kind: str, content: str) -> str:
    prefix = arxiv_id.replace("/", "_").replace(".", "-")
    digest = hashlib.sha256((kind + "\0" + content).encode("utf-8")).hexdigest()
    return f"{prefix}#{digest}"


def _make_member_fixture(
    base_dir: Path,
    member_id: str,
    short_name: str,
    generation: str,
    papers: list[dict],
    run_id: str,
    started_at: str,
    finished_at: str,
    use_fallback_archive: bool = False,
) -> dict:
    member_drive = base_dir / "m2_drive" / "members" / member_id / generation
    full_dir = member_drive / "full"
    staged_shard = base_dir / "tmp_m1" / member_id
    staged_shard.mkdir(parents=True, exist_ok=True)
    full_dir.mkdir(parents=True, exist_ok=True)

    refs = [
        {
            "arxiv_id": p["id"],
            "ref_arxiv_id": None,
            "ref_title": f"Ref for {p['id']}",
            "ref_authors": ["Author A"],
            "ref_submission_date": "2024-01-01",
            "ref_s2_id": f"s2-{p['id']}",
            "ref_doi": None,
            "ref_year": 2024,
            "ref_venue": "TestConf",
            "raw_citation": "Ref",
            "source": "s2",
        }
        for p in papers
    ]
    obs = [
        {
            "arxiv_id": p["id"],
            "reference_status": "success",
            "reference_source": "s2",
            "expected_count": 1,
            "received_count": 1,
            "requests": 1,
            "retries": 0,
            "backoff_sec": 0.0,
            "rate_limit_wait_sec": 0.0,
            "http_status_counts": json.dumps({"200": 1}),
            "error_message": None,
            "updated_at": finished_at,
            "reference_update": "done",
            "request_group": "single",
            "request_group_size": 1,
            "raw_count": 1,
            "pagination_exhausted": True,
            "lookup_required": True,
            "reference_retry_at": None,
            "last_attempt_status": "ok",
            "last_attempt_error": None,
            "last_attempt_at": finished_at,
            "provider_data_error": False,
            "last_network_attempt_at": finished_at,
        }
        for p in papers
    ]
    save_publications_parquet(papers, str(staged_shard / "publications.parquet"))
    save_references_parquet(refs, str(staged_shard / "references.parquet"))
    save_observations(obs, str(staged_shard / "crawl_status.parquet"))
    m1_stats = {
        "is_mock": False,
        "dry_run": False,
        "id_range": {
            "start_month": "2024-12",
            "start_id": int(papers[0]["id"].split(".")[1]),
            "end_month": "2024-12",
            "end_id": int(papers[-1]["id"].split(".")[1]),
        },
        "results": {"total_ids": len(papers), "processed_this_run": len(papers)},
        "runtime_sec": 2.0,
        "memory": {"peak_rss_mb": 64.0, "avg_rss_mb": 32.0, "os_reported_peak_rss_mb": 64.0, "num_samples": 2},
        "phases": {},
        "environment": {"is_google_colab": True, "cpu_only": True},
    }
    (staged_shard / "stats.json").write_text(json.dumps(m1_stats), encoding="utf-8")

    cfg_entry = {
        "member_id": member_id,
        "short_name": short_name,
        "generation": generation,
        "status": "done",
    }
    if use_fallback_archive:
        backup_dir = base_dir / "backups" / member_id
        backup_dir.mkdir(parents=True, exist_ok=True)
        tar_path = backup_dir / f"{generation}.tar.gz"
        with tarfile.open(tar_path, "w:gz") as tf:
            for fname in ("publications.parquet", "references.parquet", "crawl_status.parquet", "stats.json"):
                tf.add(staged_shard / fname, arcname=f"shard/{fname}", recursive=False)
        receipt = {"format": 1, "generation": generation, "archive_sha256": _sha256(tar_path)}
        rec_path = backup_dir / f"{generation}.json"
        rec_path.write_text(json.dumps(receipt), encoding="utf-8")
        cfg_entry["head_sha256"] = _sha256(rec_path)
        cfg_entry["fallback_head_archive_dir"] = str(backup_dir)
    else:
        m1_dir = member_drive / "m1_tables"
        m1_dir.mkdir(parents=True, exist_ok=True)
        for fname in ("publications.parquet", "references.parquet", "crawl_status.parquet", "stats.json"):
            (m1_dir / fname).write_bytes((staged_shard / fname).read_bytes())

    # Build M2 parquet files per paper & pack into batch_0001.tar.gz
    parsed_tmp = base_dir / "tmp_m2" / member_id
    manifest_rows = []
    batch_files = []
    for p in papers:
        pid = p["id"]
        key = pid.replace("/", "_").replace(".", "-")
        doc_id = _element_id(pid, "document", pid)
        par_id = _element_id(pid, "paragraph", "Hello " + pid)
        elements = [
            {"element_id": doc_id, "arxiv_id": pid, "kind": "document", "content": pid},
            {"element_id": par_id, "arxiv_id": pid, "kind": "paragraph", "content": "Hello " + pid},
        ]
        hierarchy = []
        for v in p["versions"]:
            ver = int(v["version"][1:])
            hierarchy.append({"arxiv_id": pid, "version": ver, "element_id": par_id, "parent_id": doc_id})
            manifest_rows.append({
                "arxiv_id": pid,
                "version": ver,
                "has_tex": True,
                "elements_before": 2,
                "bibtex_before": 1,
                "counts_measured": True,
                "diagnostics": [],
                "unresolved_cites": [],
                "root": "main.tex",
                "root_selection": "unique_candidate",
                "files": ["main.tex"],
                "bibliography_files": ["refs.bib"],
                "status": "success",
                "elapsed_sec": 0.1,
                "elements_store_size": 2 if ver == int(p["versions"][-1]["version"][1:]) else 0,
                "bibtex_store_size": 1 if ver == int(p["versions"][-1]["version"][1:]) else 0,
                "bibliography_conflicts": 0,
            })
        bibtex = [{
            "arxiv_id": pid,
            "citation_key": f"ref_{key}",
            "entry_type": "article",
            "title": "Cited",
            "authors": ["A. Author"],
            "year": 2024,
            "doi": None,
            "journal": "J",
            "url": None,
        }]
        for table_name, rows in (("elements", elements), ("hierarchy", hierarchy), ("bibtex", bibtex)):
            rel = f"{table_name}/{key}.parquet"
            write_parquet(rows, SCHEMAS[table_name], parsed_tmp / rel)
            batch_files.append(rel)

    batch_dir = full_dir / "output_batches"
    batch_dir.mkdir(parents=True, exist_ok=True)
    tar_path = batch_dir / "batch_0001.tar.gz"
    with tarfile.open(tar_path, "w:gz") as tf:
        for rel in batch_files:
            tf.add(parsed_tmp / rel, arcname=rel, recursive=False)
    (batch_dir / "batches_manifest.json").write_text(
        json.dumps({"batch_num": 1, "batches": [{"batch_file": "batch_0001.tar.gz", "sha256": _sha256(tar_path), "paper_count": len(papers), "file_count": len(batch_files)}]}),
        encoding="utf-8",
    )

    m2_summary = summarize(manifest_rows, papers)
    stats_payload = {
        "run_id": run_id,
        "pipeline_version": "0.2.0",
        "code_hash": "abc123",
        "started_at_utc": started_at,
        "finished_at_utc": finished_at,
        "runtime_sec": 5.0,
        "processed_this_run": len(papers),
        "reused": 0,
        "resumed": False,
        "status": "completed",
        "final_output_bytes": sum((parsed_tmp / rel).stat().st_size for rel in batch_files),
        "environment": {
            "platform": "Linux-x86_64",
            "python_version": "3.13.18",
            "is_google_colab": True,
            "cpu_only": True,
            "cpu_count_logical": 2,
            "total_memory_mb": 12975.0,
        },
        "memory": {"peak_rss_mb": 120.0, "avg_rss_mb": 80.0, "bytes_per_mb": 1024**2},
        "disk": {"peak_bytes": 2048, "final_bytes": 1024},
        **m2_summary,
    }
    (full_dir / "manifest.json").write_text(json.dumps(manifest_rows), encoding="utf-8")
    (full_dir / "stats.json").write_text(json.dumps(stats_payload), encoding="utf-8")
    run_dir = full_dir / "runs" / run_id
    run_dir.mkdir(parents=True, exist_ok=True)
    (run_dir / "stats.json").write_text(json.dumps(stats_payload), encoding="utf-8")

    # Export course locally to compute per-member validation fixture
    from src.crawler.storage import export_to_course_spec
    course_tmp = base_dir / "tmp_course" / member_id
    export_to_course_spec(str(staged_shard), str(course_tmp))
    (parsed_tmp / "manifest.json").write_text(json.dumps(manifest_rows), encoding="utf-8")
    (parsed_tmp / "stats.json").write_text(json.dumps(stats_payload), encoding="utf-8")
    val = validate_project(str(course_tmp), str(parsed_tmp), str(staged_shard / "publications.parquet"))
    assert val["structural_valid"] is True
    (full_dir / "project_validation.json").write_text(json.dumps(val), encoding="utf-8")

    # Source audit table
    audit_dir = member_drive / "audit"
    audit_dir.mkdir(parents=True, exist_ok=True)
    audit_rows = [
        {
            "arxiv_id": p["id"],
            "version": v["version"],
            "verified": True,
            "reason": "tex_verified",
            "tex_files": 1,
            "bbl_files": 0,
            "actual_size_bytes": 100,
            "source_status": "success",
        }
        for p in papers
        for v in p["versions"]
    ]
    pq.write_table(pa.Table.from_pylist(audit_rows), audit_dir / "source_audit.parquet")
    return cfg_entry


def _paper(arxiv_id: str, versions: list[str]) -> dict:
    now = datetime(2025, 1, 1, tzinfo=timezone.utc)
    return {
        "id": arxiv_id,
        "title": f"Paper {arxiv_id}",
        "abstract": "Abstract",
        "authors": ["Author One"],
        "primary_category": "cs.CL",
        "categories": ["cs.CL"],
        "published": now,
        "updated": now,
        "doi": None,
        "journal_ref": None,
        "comments": None,
        "venue": None,
        "source_status": "success",
        "size_before_bytes": 100,
        "size_after_bytes": 80,
        "versions": [
            {"version": v, "created": now, "size_before_bytes": 50, "size_after_bytes": 40, "source_status": "success"}
            for v in versions
        ],
    }


def test_consolidate_team_end_to_end(tmp_path: Path):
    m1 = _make_member_fixture(
        tmp_path,
        member_id="24120001",
        short_name="M1",
        generation="aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa",
        papers=[_paper("2412.00001", ["v1", "v2"]), _paper("2412.00002", ["v1"])],
        run_id="run-m1",
        started_at="2026-11-21T10:00:00+00:00",
        finished_at="2026-11-21T10:05:00+00:00",
        use_fallback_archive=True,
    )
    m2 = _make_member_fixture(
        tmp_path,
        member_id="24120002",
        short_name="M2",
        generation="bbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbb",
        papers=[_paper("2412.00003", ["v1"]), _paper("2412.00004", ["v1", "v2"])],
        run_id="run-m2",
        started_at="2026-11-21T10:06:00+00:00",
        finished_at="2026-11-21T10:11:00+00:00",
        use_fallback_archive=False,
    )
    drive_out = tmp_path / "m2_drive" / "team_merged"
    team_cfg = {
        "drive_output_root": str(tmp_path / "m2_drive"),
        "members": [m1, m2],
    }
    summary = consolidator.consolidate_team(team_cfg, work_root=tmp_path / "work", drive_out_dir=drive_out)

    assert summary["members_merged"] == 2
    assert summary["m1_publications"] == 4
    assert summary["course_papers"] == 4
    assert summary["m2_publications"] == 4
    assert summary["m2_versions"] == 6
    assert summary["validation"]["structural_valid"] is True
    assert summary["validation"]["errors"] == []
    assert summary["validation"]["coverage"]["expected_versions"] == 6
    assert summary["validation"]["coverage"]["recorded_versions"] == 6
    assert summary["benchmark_summary"]["all_sessions_colab_cpu"] is True
    assert summary["benchmark_summary"]["processed_attempts"] == 4
    assert summary["benchmark_summary"]["unique_publications"] == 4
    assert summary["source_audit_summary"]["version_count"] == 6
    assert summary["source_audit_summary"]["verified"] == 6
    assert (drive_out / "sync_manifest.json").is_file()
    assert (drive_out / "parsed/project_validation.json").is_file()
    assert (tmp_path / "m2_drive/members/24120001/aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa/m1_tables/publications.parquet").is_file()


def test_extract_member_m2_batches_rejects_collision(tmp_path: Path):
    m1 = _make_member_fixture(
        tmp_path,
        member_id="24120001",
        short_name="M1",
        generation="aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa",
        papers=[_paper("2412.00001", ["v1"])],
        run_id="run-1",
        started_at="2026-11-21T10:00:00+00:00",
        finished_at="2026-11-21T10:01:00+00:00",
    )
    m2 = _make_member_fixture(
        tmp_path,
        member_id="24120002",
        short_name="M2",
        generation="bbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbb",
        papers=[_paper("2412.00001", ["v1"])],
        run_id="run-2",
        started_at="2026-11-21T10:02:00+00:00",
        finished_at="2026-11-21T10:03:00+00:00",
    )
    out = tmp_path / "merged_parsed"
    consolidator.extract_member_m2_batches(tmp_path / "m2_drive/members" / m1["member_id"] / m1["generation"] / "full", out)
    with pytest.raises(ValueError, match="Colliding M2 parquet file"):
        consolidator.extract_member_m2_batches(tmp_path / "m2_drive/members" / m2["member_id"] / m2["generation"] / "full", out)


def test_colab_cpu_only_guard(monkeypatch):
    monkeypatch.delenv("COLAB_RELEASE_TAG", raising=False)
    with pytest.raises(RuntimeError, match="COLAB_RELEASE_TAG"):
        consolidator.assert_colab_cpu_only()
    monkeypatch.setenv("COLAB_RELEASE_TAG", "release-test")
    monkeypatch.setenv("COLAB_TPU_ADDR", "tpu-0")
    with pytest.raises(RuntimeError, match="CPU-only"):
        consolidator.assert_colab_cpu_only()
