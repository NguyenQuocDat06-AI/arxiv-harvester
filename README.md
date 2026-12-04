# arXiv Harvester

Đây là kho mã nguồn đồ án môn Nhập môn Khoa học Dữ liệu của nhóm tại Khoa Công nghệ Thông tin, Trường Đại học Khoa học Tự nhiên, ĐHQG-HCM. Dự án thực hiện thu thập bài báo khoa học trên arXiv, phân tích cấu trúc mã nguồn LaTeX/BibTeX và xây dựng mô hình khớp tài liệu tham khảo trên quy mô 25.000 bài báo của 5 thành viên.

Các sản phẩm đi kèm của nhóm:
- Báo cáo phân tích Milestone 1 và Milestone 2 (Jupyter Book): https://nguyenquocdat06-ai.github.io/arxiv-harvester-book/
- Bộ dữ liệu 6 bảng Parquet trên Hugging Face: https://huggingface.co/datasets/nquocdat06/arxiv-harvester-data

## Tổng quan quy trình và kết quả

Đồ án gồm 3 giai đoạn nối tiếp nhau trên cùng một kho mã nguồn:

1. **Milestone 1 (M1): Thu thập dữ liệu (`src/crawler/`)**: Quét dải mã arXiv được phân công cho 5 thành viên (mỗi người 5.000 bài từ tháng 06/2024 đến tháng 02/2025), lấy đầy đủ lịch sử phiên bản từ v1 đến vN, tải gói nguồn về và lọc bỏ tệp hình ảnh ngay khi giải nén (chỉ giữ `.tex`, `.bib`, `.bbl`), đồng thời thu thập danh sách trích dẫn từ Semantic Scholar API.
2. **Milestone 2 (M2): Phân tích cấu trúc và khử trùng (`src/parser/`)**: Tìm tệp gốc biên dịch LaTeX, mở rộng các lệnh `\input` và `\include`, dựng cây cấu trúc bài báo (mục, đoạn, danh sách, câu, công thức toán, hình/bảng), chuẩn hóa ký hiệu toán học, gộp thông tin tài liệu tham khảo từ `.bib`, `\bibitem`, `.bbl`, đổi lại khóa `\cite{}` thống nhất giữa các phiên bản và kiểm tra tính toàn vẹn 5 bảng bằng SQLite.
3. **Milestone 3 (M3): Khớp tài liệu tham khảo (`src/matching/`)**: Tạo tập dữ liệu gán nhãn thủ công và tự động, trích xuất 25 đặc trưng (kết hợp thông tin tiêu đề, tác giả, năm và ngữ cảnh câu trích dẫn lấy từ cây cấu trúc ở Milestone 2, không dùng LLM hay mô hình ngôn ngữ tiền huấn luyện), huấn luyện 4 mô hình học máy cổ điển để xếp hạng ứng viên theo độ đo MRR@5 và đóng gói thành 6 bảng Parquet xuất bản lên Hugging Face.

### Bảng tóm tắt số liệu trên 25.000 bài báo

Toàn bộ thời gian chạy và mức dùng bộ nhớ của Milestone 1 và Milestone 2 đều được đo trên máy ảo Google Colab chỉ dùng CPU.

| Giai đoạn | Hạng mục | Kết quả | Ghi chú |
|---|---|---:|---|
| M1 | Số bài báo và phiên bản | 25.000 bài / 41.498 bản | 38.554 bản có TeX, 2.764 bản chỉ có PDF hoặc thiếu TeX, 169 bản lỗi 404 |
| M1 | Giảm dung lượng nguồn sau lọc ảnh | -89,30% | Trung bình từ 9,48 MiB xuống 1,02 MiB mỗi bài; tổng kho nguồn sạch là 22,72 GiB |
| M1 | Dữ liệu trích dẫn thu thập được | 976.351 / 456.149 dòng | 976.351 dòng tổng cộng (0 mồ côi), trong đó 456.149 dòng có mã đích trên arXiv |
| M1 | Hiệu năng chạy trên Colab chỉ dùng CPU | 208.753,13 giây (8,35 s/bài) | 6 phiên (5 thành viên và phiên chạy nối tiếp phần của 24120470), Python 3.13.18, RAM đỉnh 1.227,73 MiB (trung bình 686,54 MiB) |
| M2 | Tỷ lệ dựng được cây cấu trúc | 97,34% trên nguồn TeX | 33.025 bản thành công hoàn toàn (85,66%) và 4.503 bản bán phần (11,68%) trên 13 loại nút cấu trúc |
| M2 | Tỷ lệ khử trùng xuyên phiên bản | -35,04% và -35,83% | Bảng `elements` còn 15.006.000 dòng; bảng `bibtex` còn 1.177.293 dòng; `hierarchy` có 22.532.299 cạnh |
| M2 | Hiệu năng chạy trên Colab chỉ dùng CPU | 18.692,09 giây | 5 giờ 11 phút 32 giây cho 5 phiên chạy mới (0,7477 giây/bài), RAM đỉnh 845,34 MiB (trung bình 240,00 MiB) |
| M3 | Quy mô tập gán nhãn | 3.022 bài / 164.327 mục | 25 bài gán nhãn thủ công chọn ngẫu nhiên đồng đều (`Q >= 20`, 1.903 mục) và 2.997 bài gán nhãn tự động (12,0%, 162.424 mục) |
| M3 | Điểm MRR@5 trên tập kiểm thử | 0,9974 (LightGBM) so với 0,9356 (Quy tắc cơ sở) | Tính trên 194 cặp có đích arXiv (khoảng tin cậy 95% `[0,9953; 1,0000]`; quy đổi toàn bảng 577 dòng = 0,3354) |
| Hugging Face | Bộ dữ liệu 6 bảng Parquet | 38 phân mảnh / 39.361.068 dòng / 3,92 GiB | Đóng gói nén Snappy phẳng, xem trực tiếp được trên trình xem dữ liệu của Hugging Face |

## Tổ chức thư mục

- `src/crawler/`: Mã nguồn thu thập dữ liệu Milestone 1 (khám phá mã bài báo, tải nguồn, gọi Semantic Scholar theo lô, sao lưu, gộp phân vùng).
- `src/parser/`: Mã nguồn phân tích LaTeX/BibTeX Milestone 2 (gom tệp đa nguồn, dựng cây phân cấp, chuẩn hóa toán, khử trùng và kiểm tra khóa ngoại bằng SQLite).
- `src/matching/`: Mã nguồn khớp trích dẫn Milestone 3 (làm sạch chuỗi, tạo nhãn, trích xuất 25 đặc trưng, huấn luyện mô hình xếp hạng, ước lượng khoảng tin cậy 95% (Bootstrap) và kiểm thử suy giảm siêu dữ liệu).
- `labels/`: Tập nhãn thực đã rà soát của 25 bài báo ngẫu nhiên (`manual_labels_reviewed.jsonl`, đều đạt `Q >= 20` cặp khớp arXiv) và bảng kiểm tra xác nhận của từng thành viên (`manual_review_sheet.csv`).
- `tests/`: Bộ kiểm thử đơn vị và tích hợp chạy tự động trên GitHub Actions (`pytest -q tests`, gồm `compileall` và kiểm tra bộ thu thập, bộ phân tích cú pháp, bộ khớp trích dẫn và công cụ chia gói Hugging Face).
- `configs/parser_roots.json`: Danh sách cấu hình tệp gốc biên dịch cho một số bài báo có nhiều tệp `.tex` đặc biệt.
- `docs/`: Các tệp sổ tay phân tích dữ liệu và kiểm tra từng bước của M1, M2 và M3 (`01` đến `09`).
- `tools/`: Các kịch bản hỗ trợ chạy trên Google Colab, gộp dữ liệu 5 thành viên, sinh báo cáo Jupyter Book, đóng gói dữ liệu Hugging Face và xuất tệp Poster A2.
- `colab_crawler.ipynb`, `colab_parser_full.ipynb`, `kaggle_crawler.ipynb`: Các tệp sổ tay dùng để chạy thu thập và phân tích trên Google Colab và Kaggle.
- `pyproject.toml`, `requirements.txt`, `src/requirements.txt`: Khai báo thư viện phụ thuộc và các lệnh dòng lệnh của dự án.

## Cài đặt

Dự án yêu cầu Python từ 3.10 trở lên (toàn bộ kết quả thực nghiệm M1 và M2 trên Google Colab chỉ dùng CPU được đo với **Python 3.13.18**). Nếu có khóa `S2_API_KEY` của Semantic Scholar, bạn có thể đặt trong biến môi trường hoặc tệp `.env` ở thư mục gốc (không đưa tệp `.env` lên Git).

```bash
git clone https://github.com/NguyenQuocDat06-AI/arxiv-harvester.git
cd arxiv-harvester

python -m venv .venv
source .venv/bin/activate

pip install -r requirements.txt
pip install -e .

# Cài thêm nếu cần biên dịch báo cáo Jupyter Book hoặc xuất tệp Poster .pptx
pip install -e ".[report]"
pip install -e ".[poster]"
```

Trên Windows, kích hoạt môi trường ảo bằng `.venv\Scripts\activate` và nên đặt biến `PYTHONUTF8=1` trước khi chạy để tránh lỗi mã hóa tiếng Việt khi ghi nhật ký.

## Cách chạy chương trình

Sau khi cài đặt gói, hệ thống cung cấp 8 lệnh dòng lệnh tương ứng với từng bước xử lý:

| Tên lệnh | Điểm vào trong mã nguồn | Chức năng |
|---|---|---|
| `arxiv-harvester` | `crawler.main:main` | Thu thập thông tin bài báo, tải nguồn đa phiên bản và lấy trích dẫn (M1) |
| `arxiv-audit-sources` | `crawler.validate_sources:main` | Kiểm tra lại các thư mục nguồn đã tải và tạo danh sách cần tải bù |
| `arxiv-retry-sources` | `crawler.retry_sources:main` | Tải bù các phiên bản bị thiếu, hỗ trợ tải tiếp qua HTTP Range |
| `arxiv-reconcile-dates` | `crawler.version_history:main` | Đối chiếu ngày nộp của từng phiên bản qua giao thức OAI-PMH |
| `arxiv-enrich-references` | `crawler.enrich_references:main` | Bổ sung các trường thông tin trích dẫn còn khuyết |
| `arxiv-parser` | `parser.main:main` | Phân tích cấu trúc LaTeX/BibTeX và khử trùng ra các bảng Parquet (M2) |
| `arxiv-validate-project` | `parser.validation:main` | Kiểm tra khóa chính, khóa ngoại và cấu trúc cây trên cả 5 bảng M1 và M2 |
| `arxiv-matcher` | `matching.pipeline:main` | Chạy quy trình khớp trích dẫn M3 và xuất bảng `predictions` |

### 1. Chạy thu thập dữ liệu (Milestone 1)

```bash
arxiv-harvester \
  --member-id 24120237 \
  --start-month 2025-02 --start-id 3235 \
  --end-month 2025-02 --end-id 8234 \
  --raw-dir data/raw \
  --output-dir data/shards/24120237 \
  --export-course

# Kiểm tra nguồn và tải bù nếu có phiên bản lỗi mạng
arxiv-audit-sources --publications data/shards --raw-dir data/raw --output data/audits/sources.parquet
arxiv-retry-sources --manifest data/audits/sources.retry.jsonl --output-dir data/repaired_sources --limit 10 --execute

# Gộp dữ liệu của 5 thành viên và xuất 2 bảng chuẩn M1 (papers, references)
python -m crawler.merge_shards --shards-dir data/shards --output-dir data/processed
python -c "from crawler.storage import export_to_course_spec; export_to_course_spec('data/processed', 'data/course_export')"
```

### 2. Chạy phân tích cấu trúc LaTeX và kiểm chuẩn (Milestone 2)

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

### 3. Chạy khớp tài liệu tham khảo (Milestone 3)

```bash
arxiv-matcher \
  --papers data/course_export/papers.parquet \
  --references data/course_export/references.parquet \
  --parsed-dir data/parsed \
  --manual-labels labels/manual_labels_reviewed.jsonl \
  --output-dir build/m3_outputs \
  --auto-fraction 0.12 \
  --seed 42
```

### 4. Đóng gói dữ liệu cho Hugging Face và sinh Poster

```bash
python tools/package_hf_dataset.py \
  --course-dir data/course_export \
  --parsed-dir data/parsed \
  --predictions-dir build/m3_outputs/predictions \
  --output-dir build/hf_dataset_staging

python tools/generate_poster.py \
  --m2-summary build/m2_workspace/team_25000/consolidation_summary.json \
  --m3-workspace build/m3_workspace \
  --output build/poster/arXiv_Harvester_Poster_A2.pptx
```

## Chi tiết thực hiện Milestone 3

Phần này trình bày cách gán nhãn, danh sách đặc trưng và kết quả thực nghiệm của giai đoạn khớp tài liệu tham khảo (quá trình phân tích chi tiết được trình bày trong tệp sổ tay `docs/09_m3_feature_eda_and_matching.ipynb`).

### 1. Quy trình gán nhãn và chia tập dữ liệu

Trong phạm vi một bài báo `arxiv_id`, bài toán cần tìm mã `ref_arxiv_id` đúng trong bảng `references` (M1) cho từng mục `citation_key` trong bảng `bibtex` (M2). Nếu tài liệu được trích dẫn là sách, báo cáo kỹ thuật hoặc bài báo không có bản thảo trên arXiv thì nhãn thực `groundtruth_arxiv_id` mang giá trị `null`.

- **Tập gán nhãn thủ công:** Mỗi thành viên lấy mẫu ngẫu nhiên đồng đều (`seed = 42`, không lọc theo tỷ lệ khớp của quy tắc cơ sở) 5 bài báo thỏa `>= 20` mục BibTeX, `>= 20` tham chiếu arXiv và `>= 20` cặp khớp dương có đích arXiv theo giải đáp thắc mắc Milestone 3 (STT 4), gồm tổng 25 bài (5 bài mỗi thành viên, từ `21` đến `96` cặp dương mỗi bài) với `1.903` mục BibTeX lưu tại [`labels/manual_labels_reviewed.jsonl`](labels/manual_labels_reviewed.jsonl). Trong đó có `959` mục khớp trực tiếp từ quy tắc cơ sở (`exact_normalized_title`, `explicit_arxiv_id`, `fuzzy_title_and_author`), `85` ca khó khôi phục khi đối chiếu (`68` mục `.bbl` nhiễu trường, `11` mục `@misc` khuyết tiêu đề, `6` mục sai khác tiêu đề hoặc tác giả), tổng `1.044` cặp dương có đích arXiv; phần `859` mục mang giá trị `null` gồm `851` mục ngoài arXiv và `8` bẫy dương tính giả đánh dấu `manual_rejected_false_positive`. Cả 5 thành viên đã rà soát và ký xác nhận đầy đủ cho 5 bài được phân công trong cột `member_signoff` của [`labels/manual_review_sheet.csv`](labels/manual_review_sheet.csv) (`1.903/1.903` dòng, cập nhật ngày `04/12/2026`).
- **Tập gán nhãn tự động:** Áp dụng bộ quy tắc so khớp mã arXiv trong đường dẫn hoặc DOI (đã siết chặt biểu thức chính quy để tránh nhận nhầm DOI IEEE/Wiley) kết hợp độ tương đồng tiêu đề, họ tác giả và năm xuất bản trên `2.997` bài báo (chiếm `12,0%` trong số `24.975` bài còn lại, vượt mức tối thiểu `10%`), thu được `162.424` mục BibTeX (`56.910` mục có đích arXiv).
- **Cách chia tập huấn luyện, kiểm định và kiểm thử:** Dữ liệu được chia theo đơn vị bài báo `arxiv_id` kết hợp phân tầng `3:1:1` trên nhánh gán nhãn thủ công thuần theo tỷ lệ nhiễu siêu dữ liệu BibTeX đầu vào (không nhìn nhãn hay bảng `references`) và tách 3 bộ sinh số ngẫu nhiên độc lập:
  - Tập kiểm thử (`test`): `5` bài gán nhãn thủ công và `5` bài gán nhãn tự động (`1` bài thủ công và `1` bài tự động mỗi thành viên), gồm `10` bài với `577` mục (`352` mục thủ công, `225` mục tự động; có `194` mục mang đích arXiv và `383` mục `null`).
  - Tập kiểm định (`valid`): `5` bài gán nhãn thủ công và `5` bài gán nhãn tự động, gồm `10` bài với `696` mục (`266` mục thủ công, `430` mục tự động; có `373` mục mang đích arXiv).
  - Tập huấn luyện (`train`): `15` bài gán nhãn thủ công và `2.987` bài gán nhãn tự động, gồm `3.002` bài với `163.054` mục. Bộ biến đổi TF-IDF chỉ được huấn luyện trên tập huấn luyện, còn các mô hình học máy áp dụng trọng số cân bằng giữa nhãn thủ công (`10,0`) và nhãn tự động (`1,0`).

Mỗi dòng trong tệp nhãn thủ công [`labels/manual_labels_reviewed.jsonl`](labels/manual_labels_reviewed.jsonl) lưu thông tin đối chiếu của một cặp `(arxiv_id, citation_key)` theo cấu trúc sau:

```json
{
  "arxiv_id": "2406.13363",
  "member_id": "24120474",
  "citation_key": "adam-2015-kingma",
  "groundtruth_arxiv_id": "1412.6980",
  "match_reason": "explicit_arxiv_id",
  "confidence": 1.0,
  "machine_guess": "1412.6980",
  "changed_from_auto": false,
  "bib_title": "Adam: A Method for Stochastic Optimization",
  "bib_authors": ["Diederik P. Kingma", "Jimmy Ba"],
  "bib_year": 2015,
  "ref_title": "Adam: A Method for Stochastic Optimization",
  "ref_authors": ["Diederik P. Kingma", "Jimmy Ba"],
  "ref_year": 2014,
  "audit_note": ""
}
```

### 2. Thiết kế 25 đặc trưng

Nhóm sử dụng các đặc trưng văn bản, thống kê và cấu trúc cây cổ điển để huấn luyện trên 6.270.553 cặp ứng viên (`57.954` cặp dương):

| Nhóm đặc trưng | Số biến | Các biến thành phần | Ý nghĩa chính |
|---|---:|---|---|
| 1. Tiêu đề | 7 | `title_exact_norm`, `title_token_jaccard`, `title_token_dice`, `title_containment_bib_in_ref`, `title_rapidfuzz_ratio`, `title_tfidf_cosine`, `title_len_ratio` | Đo mức độ trùng khớp tiêu đề sau khi đã bỏ lệnh LaTeX, kết hợp so khớp từ vựng, khoảng cách ký tự và trọng số TF-IDF (1 đến 2 từ liên tiếp). |
| 2. Tác giả | 5 | `first_author_surname_match`, `author_surname_jaccard`, `author_surname_recall`, `author_initial_surname_match`, `author_count_diff` | Tách họ và chữ cái đầu của tên để xử lý sự khác nhau giữa cách ghi "Họ, Tên" với "Tên Họ" cũng như trường hợp viết tắt "et al." trong tệp `.bbl`. |
| 3. Thời gian và khóa trích dẫn | 5 | `arxiv_id_exact_match`, `year_exact_match`, `year_abs_diff`, `year_diff_signed`, `cite_key_author_year_hit` | Kiểm tra mã arXiv nếu có sẵn trong URL hoặc mã `eprint`, đo chênh lệch năm có xét dấu (bản thảo arXiv thường sớm hơn bản đăng hội nghị 0 hoặc 1 năm) và kiểm tra họ, năm nằm ngay trong tên khóa trích dẫn. |
| 4. Vị trí tương đối trong bài | 4 | `title_tfidf_margin_to_best`, `title_tfidf_rank_inv`, `author_jaccard_margin_to_best`, `pool_size_log` | So sánh điểm của ứng viên hiện tại với ứng viên cao điểm nhất trong cùng danh sách tham khảo của bài báo đó. |
| 5. Ngữ cảnh cây cấu trúc M2 | 4 | `hier_cite_count`, `hier_in_intro_or_related`, `hier_context_title_tfidf_cosine`, `hier_context_author_hit` | Truy ngược câu văn chứa lệnh `\cite{}` và tiêu đề mục cha từ hai bảng `elements` và `hierarchy` của M2 để kiểm tra xem họ tác giả hoặc từ khóa tiêu đề có xuất hiện ngay trong lời văn trích dẫn hay không. |

Một số quan sát thực tế từ tập dữ liệu giải thích cho việc chọn các nhóm biến trên (phân tích khám phá dữ liệu trên `30.062` mục BibTeX và `1.414.924` cặp ứng viên của `535` bài phân tầng):
- Có 71,38% mục không có DOI, 85,33% không có URL, 11,36% khuyết tiêu đề do nhiễu tệp `.bbl` và chỉ 10,28% ghi trực tiếp mã arXiv; ngoài ra 24,21% cặp khớp đúng bị lệch số lượng tác giả do viết tắt `et al.`. Vì vậy mô hình cần kết hợp độ tương đồng mờ trên tiêu đề và tỷ lệ phủ họ tác giả (`author_surname_recall`).
- Chênh lệch giữa năm ghi trong BibTeX và năm nộp bản đầu trên arXiv (`11.301` mẫu hợp lệ) tập trung chủ yếu ở mức 0 năm (65,86%) và +1 năm (27,49%), trong khi mức -1 năm chỉ chiếm 0,31% (tỷ lệ `+1 / -1` gấp 89 lần). Biến có dấu `year_diff_signed` giúp phân biệt hai chiều chênh lệch này rõ hơn so với chỉ lấy trị tuyệt đối.
- Có 98,55% mục BibTeX tìm lại được câu trích dẫn trong cây cấu trúc M2. Ở các cặp khớp đúng, tỷ lệ họ tác giả đầu xuất hiện ngay trong câu văn chứa `\cite{}` là 62,69%, trong khi ở các cặp sai chỉ là 6,29% (ROC-AUC đơn biến của `hier_context_author_hit` đạt 0,7820).

### 3. Kết quả đánh giá mô hình

Theo giải đáp thắc mắc Milestone 3 của giảng viên, các mục không có bài đích trên arXiv không phải mẫu khớp hợp lệ nên không đưa vào mẫu số $|Q|$ khi tính MRR@5. Do đó chỉ số chính được tính trực tiếp trên tập các cặp có nhãn thực trên arXiv (373 cặp trên tập kiểm định, 194 cặp trên tập kiểm thử và 1.044 cặp trên kiểm định chéo 5 phần), kèm khoảng tin cậy 95% (Bootstrap) theo cụm bài báo (`n_boot = 2.000`) và tỷ lệ quy đổi nếu chia cho toàn bộ số dòng của bảng `predictions` (bao gồm cả các dòng `groundtruth_arxiv_id = null`):

$$\text{MRR@5} = \frac{1}{|Q|} \sum_{i=1}^{|Q|} \frac{\mathbf{1}(\text{rank}_i \le 5)}{\text{rank}_i}$$

#### Kết quả trên tập kiểm định và tập kiểm thử cố định (toàn bộ quy trình 3.022 bài)

| Mô hình | MRR@5 kiểm định (373 cặp khớp) | MRR@5 kiểm thử (194 cặp khớp) | Khoảng tin cậy 95% (Bootstrap) | Kiểm thử thủ công (179 cặp) | Kiểm thử tự động (15 cặp) | Recall@1 | Recall@5 |
|---|---:|---:|---:|---:|---:|---:|---:|
| Mô hình cơ sở quy tắc | 1,0000 | 0,9356 | [0,8813; 1,0000] | 0,9302 | 1,0000 | 92,78% | 94,33% |
| Random Forest | 1,0000 | 0,9871 | [0,9763; 1,0000] | 0,9860 | 1,0000 | 98,45% | 98,97% |
| Logistic Regression | 1,0000 | 0,9974 | [0,9953; 1,0000] | 0,9972 | 1,0000 | 99,48% | 100,00% |
| LightGBM (mô hình chọn xuất bảng) | 1,0000 | 0,9974 | [0,9953; 1,0000] | 0,9972 | 1,0000 | 99,48% | 100,00% |

Nếu tính trên toàn bộ số dòng trong bảng `predictions` (coi các mục `null` nhận điểm 0), tỷ lệ quy đổi trên tập kiểm thử của mô hình xếp hạng LightGBM là `0,3354` (`577` dòng; nhánh thủ công `0,5071`, nhánh tự động `0,0667`), cao hơn rõ rệt mức `0,3146` của mô hình cơ sở quy tắc (và đạt `0,5359` trên tập kiểm định gồm `696` dòng).

#### Kết quả kiểm thử suy giảm siêu dữ liệu khi nhiễu hoặc khuyết tiêu đề `.bbl` (mẫu 535 bài và kiểm định chéo 5 phần)

Để đánh giá khả năng phục hồi thông tin khi mất mã arXiv tường minh hoặc tệp `.bbl` bị rút gọn, khuyết hoàn toàn tiêu đề, nhóm chạy `python -m matching.analysis` trên tập mẫu phân tầng 535 bài (`500` bài huấn luyện tự động, đầy đủ `25` bài gán nhãn thủ công và `10` bài kiểm định, kiểm thử tự động, không làm thay đổi bảng `predictions` chính thức):
- Kịch bản dữ liệu gốc (`S0`): giữ nguyên siêu dữ liệu BibTeX thực tế để làm mốc so sánh.
- Kịch bản ẩn mã arXiv tường minh (`S1`): xóa DOI, URL và `explicit_arxiv_id`, buộc mô hình phải khớp qua tiêu đề, tác giả, năm và ngữ cảnh.
- Kịch bản rút gọn tiêu đề (`S2`): cắt còn 40% từ đầu tiêu đề (tối thiểu 2 từ), ẩn mã arXiv trực tiếp và chỉ giữ họ tác giả đầu.
- Kịch bản khuyết tiêu đề (`S3`): ẩn hoàn toàn tiêu đề và mã arXiv, mô hình chỉ còn dựa vào tác giả, năm, khóa trích dẫn, vị trí tương đối và ngữ cảnh câu trích dẫn từ cây M2.

Bảng dưới đây ghi lại điểm MRR@5 trên tập kiểm thử (`|Q| = 194` cặp khớp) và kiểm định chéo 5 phần theo bài báo trên 25 bài gán nhãn thủ công (`|Q| = 1.044` cặp khớp trong `1.903` mục):

| Mô hình / Cấu hình đặc trưng | Kiểm thử S0 (535 bài) | Kiểm thử S1 | Kiểm thử S2 | Kiểm thử S3 | Kiểm định chéo 5 phần (S0 gốc) | Kiểm định chéo 5 phần (S2) | Kiểm định chéo 5 phần (S3) |
|---|---:|---:|---:|---:|---:|---:|---:|
| Mô hình cơ sở quy tắc | 0,9356 | 0,9330 | 0,9055 | 0,8816 | 0,9862 | 0,9659 | 0,9069 |
| Logistic Regression | 1,0000 | 1,0000 | 0,9914 | 0,9837 | 0,9987 | 0,9939 | 0,9776 |
| Random Forest | 1,0000 | 0,9923 | 0,9830 | 0,9948 | 0,9991 | 0,9963 | 0,9812 |
| LightGBM (A1: 17 biến cơ bản) | 1,0000 | 1,0000 | 0,9948 | 0,9837 | 0,9995 | 0,9957 | 0,9745 |
| LightGBM (A2: thêm 4 biến tương đối) | 1,0000 | 1,0000 | 0,9974 | 0,9914 | 0,9983 | 0,9966 | 0,9813 |
| LightGBM (A3: đủ 25 biến có ngữ cảnh M2) | 1,0000 | 0,9948 | 0,9974 | 0,9974 | 0,9987 | 0,9968 | 0,9793 |

Nhận xét từ kết quả thực nghiệm:
- Sau khi chuẩn hóa biểu thức nhận diện mã arXiv (`extract_arxiv_id`) và rà soát 25 bài gán nhãn thủ công chọn ngẫu nhiên thỏa `Q >= 20` trong `labels/manual_labels_reviewed.jsonl`, mô hình cơ sở quy tắc chỉ đạt `0,9356` trên tập kiểm thử của toàn bộ quy trình (`14/194` mục rớt khỏi hạng 1, trong đó `11/194` rớt ngoài 5 ứng viên đầu). Ngược lại, cả mô hình xếp hạng `LightGBM` và `Logistic Regression` cùng dẫn đầu với **`MRR@5 = 0,9974`** (khoảng tin cậy 95% `[0,9953; 1,0000]`, `Recall@1 = 99,48%`, `Recall@5 = 100,00%`), vượt rõ `Random Forest` (`0,9871`) và chỉ còn đúng `1/194` trường hợp xếp hạng 2 là `sun2024zkllm` (bài đích `2404.16109`, xếp sau ứng viên `2307.16273` cùng nhóm tác giả và ngữ cảnh (2023) trong bài `2406.17548`).
- Xét độ bền khi suy giảm siêu dữ liệu `.bbl` (`S2` cắt tiêu đề, `S3` ẩn hoàn toàn tiêu đề): trên tập kiểm thử, cấu hình `LightGBM (A3)` đạt kết quả cao nhất ở cả hai kịch bản (`S2: 0,9974`, `S3: 0,9974`, so với `0,9914` và `0,9837` của `Logistic Regression`, `0,9830` và `0,9948` của `Random Forest`). Trong phân tích loại bỏ đặc trưng trên kịch bản `S3` của tập kiểm thử, điểm số tăng đều qua từng bước bổ sung nhóm biến từ `A1` (`0,9837`) lên `A2` (`0,9914`) và đạt `0,9974` ở `A3`.
- Trên kiểm định chéo 5 phần thực hiện trên 25 bài gán nhãn thủ công (`|Q| = 1.044`), cả ba mô hình học máy đạt độ chính xác rất cao với các khoảng tin cậy 95% (Bootstrap) giao nhau ở kịch bản gốc `S0` (`0,9987` đến `0,9991`). Cấu hình `LightGBM (A3)` dẫn đầu rõ ở kịch bản `S2` rút gọn `.bbl` (`0,9968 ± 0,0024`, khoảng tin cậy 95% `[0,9938; 0,9995]`, vượt `Logistic Regression` ở mức `0,9939`) và đạt **`Recall@5 = 99,84%` đồng hạng nhất cùng `Random Forest` ở kịch bản `S3`** (tăng đều từ `A1` `99,43%` lên `A2` `99,62%` và `A3` `99,84%`). Tại kịch bản `S3` của kiểm định chéo 5 phần, `Random Forest` (`0,9812`) và `A2` (`0,9813`) nhỉnh nhẹ ở điểm trung bình MRR@5 so với `A3` (`0,9793`, nằm gọn trong khoảng tin cậy 95% giao nhau `[0,9645; 0,9888]`), trong đó `Random Forest` ngang bằng `A3` ở `Recall@5 = 99,84%` còn `A2` thấp hơn (`99,62%`). Cân bằng giữa kết quả trên tập kiểm thử đầy đủ, độ bền ở `S2`, `S3` và `Recall@5`, nhóm chọn mô hình xếp hạng `LightGBM` để xuất bảng `predictions`.

## Bộ dữ liệu 6 bảng trên Hugging Face

Dữ liệu đầu ra của cả 3 giai đoạn được đóng gói ở dạng bảng phẳng nén Snappy tại https://huggingface.co/datasets/nquocdat06/arxiv-harvester-data:

| Giai đoạn | Tên bảng | Đường dẫn tệp | Số phân mảnh | Số dòng | Dung lượng | Các cột dữ liệu |
|---|---|---|---:|---:|---:|---|
| M1 | `papers` | `data/papers/*.parquet` | 1 | 25.000 | 3,52 MiB | `arxiv_id`, `title`, `authors`, `submission_date`, `revised_dates`, `venue` |
| M1 | `references` | `data/references/*.parquet` | 1 | 456.149 | 74,23 MiB | `arxiv_id`, `ref_arxiv_id`, `ref_title`, `ref_authors`, `ref_submission_date`, `ref_s2_id` |
| M2 | `elements` | `data/elements/*.parquet` | 16 | 15.006.000 | 2.443,69 MiB | `element_id`, `arxiv_id`, `kind`, `content` |
| M2 | `hierarchy` | `data/hierarchy/*.parquet` | 16 | 22.532.299 | 1.301,81 MiB | `arxiv_id`, `version`, `element_id`, `parent_id` |
| M2 | `bibtex` | `data/bibtex/*.parquet` | 3 | 1.177.293 | 185,30 MiB | `arxiv_id`, `citation_key`, `entry_type`, `title`, `authors`, `year`, `doi`, `journal`, `url` |
| M3 | `predictions` | `data/predictions/*.parquet` | 1 | 164.327 | 5,56 MiB | `arxiv_id`, `partition`, `citation_key`, `groundtruth_arxiv_id`, `cand_1` đến `cand_5` |

Tổng cộng toàn bộ 6 bảng gồm `39.361.068` dòng (`38` phân mảnh Parquet, `3,92 GiB`), gắn nhãn `size_categories: 10M<n<100M` (cùng 5 gói phân tách thành viên gắn `1M<n<10M` tại `build/hf_member_datasets/2412*`).

## Giới hạn kỹ thuật đã ghi nhận và kiểm thử tự động

- **Thu thập dữ liệu (M1):** Ghi nhận `11` phiên bản chờ ở cuối phiên thuộc phân vùng `24120474` (`99,97%` trên `41.498` phiên bản được kiểm toán độc lập; `169` phiên bản HTTP 404). Hệ thống cũng xử lý triệt để `3` ca xung đột định danh trích dẫn (`reference_identity_conflicts_count = 3`) bằng chuẩn hóa khóa `(arxiv_id, ref_arxiv_id)`.
- **Phân tích cấu trúc (M2):** Để bảo toàn tính bất biến của kho 3 bảng M2 `3,84 GiB` (5 bảng M1+M2 là `3,91 GiB`) đã phát hành, hai đặc thù thiết kế của bộ phân tích cú pháp được ghi nhận minh bạch: (1) tiêu đề `\paragraph{}` dùng chung `kind="paragraph"` với đoạn văn bản thông thường; (2) khử trùng theo `(kind, content)` tạo một `element_id` dùng chung cho nội dung trùng y hệt trong cùng phiên bản và bảng `hierarchy` không lưu riêng cột `sibling_order`.
- **Kiểm thử tự động (CI):** Quy trình trên GitHub Actions (`.github/workflows/ci.yml`) biên dịch kiểm tra cú pháp toàn bộ `src`, `tools`, `tests` và chạy `python -m pytest -q tests` cho mọi kiểm thử đơn vị và tích hợp.

Cách tải dữ liệu bằng thư viện `datasets` trong Python:

```python
from datasets import load_dataset

papers = load_dataset("nquocdat06/arxiv-harvester-data", name="papers", split="train")
predictions = load_dataset("nquocdat06/arxiv-harvester-data", name="predictions", split="train")
```

## Nhóm thực hiện

| Họ và tên | MSSV | GitHub | Dải mã arXiv phụ trách | Công việc đảm nhận |
|---|---|---|---|---|
| Nguyễn Quốc Đạt | 24120282 | [@NguyenQuocDat06-AI](https://github.com/NguyenQuocDat06-AI) | 2412.18848 đến 2501.02641 | Khám phá mã bài báo, lịch sử phiên bản, kiểm soát truy vấn mạng, kiểm thử tự động và tài liệu |
| Nguyễn Đình Tuấn | 24120237 | [@tuan0306](https://github.com/tuan0306) | 2502.03235 đến 2502.08234 | Tải mã nguồn, nối tiếp HTTP Range, kiểm toán nguồn, sao lưu và huấn luyện mô hình M3 |
| Trần Nguyên Tân | 24120438 | [@nguyentan10052006-cmyk](https://github.com/nguyentan10052006-cmyk) | 2407.12839 đến 2407.17838 | Truy vấn lô Semantic Scholar, tải bù trích dẫn, tiền xử lý văn bản và gán nhãn M3 |
| Dương Phan Minh Trí | 24120470 | [@takryudor](https://github.com/takryudor) | 2406.17938 đến 2407.02838 | Thiết kế bảng Parquet, gộp phân vùng, phân tích LaTeX/BibTeX, kiểm chuẩn và đặc trưng M3 |
| Trịnh Vỹ Triết | 24120474 | [@AIVIETNAM-AIO-Triet-Descartes](https://github.com/AIVIETNAM-AIO-Triet-Descartes) | 2406.12938 đến 2406.17937 | Giao diện dòng lệnh, chạy thực nghiệm Google Colab và Kaggle, đo tài nguyên, Jupyter Book, đóng gói Hugging Face và Poster |

## Tài liệu tham khảo

- Allen Institute for AI. (2026). *Semantic Scholar Academic Graph API*. https://api.semanticscholar.org/api-docs/
- Ammar, W., Groeneveld, D., Bhagavatula, C., Beltagy, I., Crawford, M., Downey, D., Dunkelberger, J., Elgohary, A., Feldman, S., Ha, V., Kinney, R., Kohlmeier, S., Lo, K., Murray, T., Ooi, H.-H., Peters, M., Power, J., Skjonsberg, S., Wang, L., ... Etzioni, O. (2018). Construction of the literature graph in Semantic Scholar. *Proceedings of NAACL-HLT 2018*, 3, 84-91. https://arxiv.org/abs/1805.02234
- arXiv.org. (2025). *arXiv API User's Manual & Open Archives Initiative (OAI-PMH)*. https://info.arxiv.org/help/api/
- Bachmann, M. (2025). *RapidFuzz: Rapid fuzzy string matching in Python and C++*. https://github.com/rapidfuzz/RapidFuzz
- Hugging Face. (2026). *Datasets and Hub Parquet format documentation*. https://huggingface.co/docs/datasets/
- Ke, G., Meng, Q., Finley, T., Wang, T., Chen, W., Ma, W., Ye, Q., & Liu, T.-Y. (2017). LightGBM: A highly efficient gradient boosting decision tree. *Advances in Neural Information Processing Systems (NeurIPS)*, 30, 3146-3154.
- Kinney, R., Anastasiades, C., Authur, R., Beltagy, I., Bragg, J., Buraczynski, A., Cachola, I., Candra, S., Chandrasekhar, Y., Cohan, A., Crawford, M., Downey, D., Dunkelberger, J., Etzioni, O., Evans, R., Feldman, S., Gorney, J., Graham, D., Hu, F., ... Weld, D. S. (2023). *The Semantic Scholar Open Data Platform* (arXiv Preprint arXiv:2301.10140). https://arxiv.org/abs/2301.10140
- Pedregosa, F., Varoquaux, G., Gramfort, A., Michel, V., Thirion, B., Grisel, O., Blondel, M., Prettenhofer, P., Weiss, R., Dubourg, V., Vanderplas, J., Passos, A., Cournapeau, D., Brucher, M., Perrot, M., & Duchesnay, E. (2011). Scikit-learn: Machine learning in Python. *Journal of Machine Learning Research*, 12, 2825-2830.
