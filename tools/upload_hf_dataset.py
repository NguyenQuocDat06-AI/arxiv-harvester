"""Đẩy thư mục staging 6 bảng Parquet lên Hugging Face Hub bằng 1 lệnh."""
from __future__ import annotations

import argparse
import os
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from tools.package_hf_dataset import validate_hf_staging


def resolve_hf_token(explicit_token: str | None = None) -> str | None:
    """Lấy token theo thứ tự ưu tiên: tham số -> biến môi trường -> Colab Secrets (không ghi log)."""
    if explicit_token:
        return explicit_token.strip()
    for env_key in ("HF_TOKEN", "HF_KEY", "HUGGINGFACE_HUB_TOKEN"):
        val = os.environ.get(env_key)
        if val and val.strip():
            return val.strip()
    try:
        from google.colab import userdata  # type: ignore[import-not-found]
        for secret_key in ("HF_KEY", "HF_TOKEN"):
            val = userdata.get(secret_key)
            if val and val.strip():
                return val.strip()
    except Exception:
        pass
    return None


def upload_staging(
    *,
    staging_dir: str | Path,
    repo_id: str,
    token: str | None = None,
    private: bool = False,
    clean_legacy: bool = False,
    dry_run: bool = False,
) -> dict[str, object]:
    staging = Path(staging_dir).resolve()
    report = validate_hf_staging(staging)
    if not report["valid"]:
        raise RuntimeError(f"Staging directory failed validation before upload: {report['errors']}")

    print(f"[upload_hf_dataset] Verified 6 tables in {staging}:", flush=True)
    for name, info in report["tables"].items():
        print(
            f"  - {name}: {info['shards']} shards, {info['rows']:,} rows, "
            f"{info['bytes'] / (1024 ** 2):.2f} MiB",
            flush=True,
        )

    if dry_run:
        print(f"[upload_hf_dataset] Dry-run OK; target repo={repo_id}", flush=True)
        return {"uploaded": False, "dry_run": True, "repo_id": repo_id}

    resolved_token = resolve_hf_token(token)
    if not resolved_token:
        raise RuntimeError(
            "Thiếu HF_TOKEN/HF_KEY. Hãy đặt biến môi trường HF_TOKEN hoặc HF_KEY, hoặc truyền --token."
        )

    from huggingface_hub import CommitOperationDelete, HfApi

    api = HfApi(token=resolved_token)
    api.create_repo(repo_id=repo_id, repo_type="dataset", private=private, exist_ok=True)
    api.upload_folder(
        repo_id=repo_id,
        repo_type="dataset",
        folder_path=str(staging),
        allow_patterns=["README.md", "data/**/*.parquet"],
        commit_message="Upload validated 6-table Parquet dataset",
    )

    removed_legacy_count = 0
    if clean_legacy:
        existing_files = api.list_repo_files(repo_id=repo_id, repo_type="dataset")
        # Chỉ dọn các file cũ thuộc đợt crawl M1 tháng 10 sau khi data/ mới đã lên thành công
        has_all_six = all(
            any(f.startswith(f"data/{tbl}/") and f.endswith(".parquet") for f in existing_files)
            for tbl in ("papers", "references", "elements", "hierarchy", "bibtex", "predictions")
        )
        if has_all_six:
            legacy_files = [
                f for f in existing_files
                if f.startswith("course_export/") or f.startswith("shards/")
            ]
            if legacy_files:
                # Xóa theo từng lô <= 500 operations để tránh giới hạn commit API
                batch_size = 500
                for start in range(0, len(legacy_files), batch_size):
                    chunk = legacy_files[start : start + batch_size]
                    ops = [CommitOperationDelete(path_in_repo=p) for p in chunk]
                    api.create_commit(
                        repo_id=repo_id,
                        repo_type="dataset",
                        operations=ops,
                        commit_message=f"chore: remove legacy M1 staging files ({start + 1}-{start + len(chunk)}/{len(legacy_files)})",
                    )
                removed_legacy_count = len(legacy_files)
                print(f"[upload_hf_dataset] Cleaned {removed_legacy_count} legacy files from {repo_id}", flush=True)

    print(f"[upload_hf_dataset] DONE -> https://huggingface.co/datasets/{repo_id}", flush=True)
    return {
        "uploaded": True,
        "repo_id": repo_id,
        "removed_legacy_count": removed_legacy_count,
    }


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(
        description="Validate and upload the 6-table Hugging Face dataset staging folder.",
    )
    parser.add_argument("--staging-dir", required=True, help="Path to hf_dataset_staging directory")
    parser.add_argument("--repo-id", default="nquocdat06/arxiv-harvester-data", help="Hugging Face dataset repo ID")
    parser.add_argument("--token", default=None, help="Hugging Face write token (or set HF_TOKEN / HF_KEY)")
    parser.add_argument("--private", action="store_true", help="Create repo as private if creating new")
    parser.add_argument("--clean-legacy", action="store_true", help="Remove obsolete course_export/ and shards/ folders after upload")
    parser.add_argument("--dry-run", action="store_true", help="Validate staging folder only without uploading")
    args = parser.parse_args(argv)

    upload_staging(
        staging_dir=args.staging_dir,
        repo_id=args.repo_id,
        token=args.token,
        private=args.private,
        clean_legacy=args.clean_legacy,
        dry_run=args.dry_run,
    )


if __name__ == "__main__":
    main()
