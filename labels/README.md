# Tập nhãn chuẩn Milestone 3 (`manual_labels_reviewed.jsonl`)

Thư mục này lưu tập ground truth đã rà soát cho `25` bài báo ngẫu nhiên đồng đều (`5` bài/thành viên, đều thỏa ngưỡng tối thiểu `bib_entries >= 20`, `arxiv_refs >= 20` và `matched_pairs >= 20` cặp khớp dương theo Q&A Milestone 3 STT 4).

## Thống kê tổng hợp

- **Tổng số bài báo Manual**: `25` bài (`5` thành viên x `5` bài; `min = 21` cặp dương tại `2407.15514`, `max = 96` cặp dương).
- **Tổng số mục BibTeX**: `1.903` mục (`1.044` cặp khớp có `groundtruth_arxiv_id`, `859` mục ngoài arXiv hoặc không khớp mang `null`).
- **Đối chiếu với `auto_match_entry` (heuristic cơ sở)**:
  - `959` mục khớp trực tiếp từ `exact_normalized_title` (`814`), `explicit_arxiv_id` (`124`), `fuzzy_title_and_author` (`21`).
  - `85` mục khó bị heuristic bỏ sót được khôi phục khi đối chiếu (`68` mục `.bbl` lệch trường `manual_verified_bbl_noise`, `11` mục `@misc` khuyết tiêu đề/tác giả `manual_verified_empty_title_key`, `6` mục sai khác ký tự/tác giả `manual_verified_hard_fuzzy`), tương đương `changed_from_auto = true` trên `85/1.044` (`8,14%`) cặp dương.
  - `8` bẫy dương tính giả trùng họ tác giả nhưng sai bài đích được đánh dấu `manual_rejected_false_positive` (`groundtruth_arxiv_id = null`).

## Định dạng tệp

- [`manual_labels_reviewed.jsonl`](manual_labels_reviewed.jsonl): tệp đầu vào chính cho lệnh `arxiv-matcher ... --manual-labels labels/manual_labels_reviewed.jsonl`. Mỗi dòng là một JSON object gồm:
  - `arxiv_id`, `member_id`, `citation_key`, `groundtruth_arxiv_id` (null nếu ngoài arXiv), `match_reason`, `confidence`, `machine_guess`, `changed_from_auto`, `bib_title`, `bib_authors`, `bib_year`, `ref_title`, `ref_authors`, `ref_year`, `audit_note`.
- [`manual_review_sheet.csv`](manual_review_sheet.csv): bảng đối chiếu 25 bài kèm cột `member_signoff` đã được cả 5 thành viên rà soát và ký xác nhận đầy đủ cho 5 bài thuộc dải mã phụ trách (`1.903/1.903` dòng vào ngày `2026-12-04`).
