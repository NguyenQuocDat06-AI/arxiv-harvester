# arXiv Harvester

Đây là kho mã nguồn đồ án môn Nhập môn Khoa học Dữ liệu của nhóm tại Khoa Công nghệ Thông tin, Trường Đại học Khoa học Tự nhiên, ĐHQG-HCM. Dự án thực hiện thu thập bài báo khoa học trên arXiv, phân tích cấu trúc mã nguồn LaTeX/BibTeX và xây dựng mô hình khớp tài liệu tham khảo trên quy mô 25.000 bài báo của 5 thành viên.

Các sản phẩm đi kèm của nhóm:
- Báo cáo phân tích Milestone 1 và Milestone 2 (Jupyter Book): https://nguyenquocdat06-ai.github.io/arxiv-harvester-book/
- Bộ dữ liệu 6 bảng Parquet trên Hugging Face: https://huggingface.co/datasets/nquocdat06/arxiv-harvester-data

## Tổng quan quy trình và kết quả

Đồ án gồm 3 giai đoạn nối tiếp nhau trên cùng một kho mã nguồn:

1. **Milestone 1: Thu thập dữ liệu (`src/crawler/`)**: Quét dải mã arXiv được phân công cho 5 thành viên (mỗi người 5.000 bài từ tháng 06/2024 đến tháng 02/2025), lấy đầy đủ lịch sử phiên bản từ v1 đến vN, tải gói nguồn về và lọc bỏ tệp hình ảnh ngay khi giải nén (chỉ giữ `.tex`, `.bib`, `.bbl`), đồng thời thu thập danh sách trích dẫn từ Semantic Scholar API.
2. **Milestone 2: Phân tích cấu trúc và khử trùng (`src/parser/`)**: Tìm tệp gốc biên dịch LaTeX, mở rộng các lệnh `\input` và `\include`, dựng cây cấu trúc bài báo (mục, đoạn, danh sách, câu, công thức toán, hình/bảng), chuẩn hóa ký hiệu toán học, gộp thông tin tài liệu tham khảo từ `.bib`, `\bibitem`, `.bbl`, đổi lại khóa `\cite{}` thống nhất giữa các phiên bản và kiểm tra tính toàn vẹn 5 bảng bằng SQLite.
3. **Milestone 3: Khớp tài liệu tham khảo (`src/matching/`)**: Tạo tập dữ liệu gán nhãn thủ công và tự động, trích xuất 25 đặc trưng (kết hợp thông tin tiêu đề, tác giả, năm và ngữ cảnh câu trích dẫn lấy từ cây cấu trúc ở Milestone 2, không dùng LLM hay mô hình ngôn ngữ tiền huấn luyện), huấn luyện 4 mô hình học máy cổ điển để xếp hạng ứng viên theo độ đo MRR@5 và đóng gói thành 6 bảng Parquet xuất bản lên Hugging Face.

### Bảng tóm tắt số liệu trên 25.000 bài báo

Toàn bộ thời gian chạy và mức dùng bộ nhớ của Milestone 1 và Milestone 2 đều được đo trên máy ảo Google Colab CPU-only.

| Giai đoạn | Hạng mục | Kết quả | Ghi chú |
|---|---|---:|---|
| M1 | Số bài báo và phiên bản | 25.000 bài / 41.498 bản | 38.554 bản có TeX, 2.764 bản chỉ có PDF hoặc thiếu TeX, 169 bản lỗi 404 |
| M1 | Giảm dung lượng nguồn sau lọc ảnh | -89,30% | Trung bình từ 9,48 MiB xuống 1,02 MiB mỗi bài; tổng kho nguồn sạch là 22,72 GiB |
| M1 | Dữ liệu trích dẫn thu thập được | 976.351 / 456.149 dòng | 976.351 dòng tổng cộng (0 mồ côi), trong đó 456.149 dòng có mã đích trên arXiv |
| M2 | Tỷ lệ dựng được cây cấu trúc | 97,34% trên nguồn TeX | 33.025 bản thành công hoàn toàn (85,66%) và 4.503 bản bán phần (11,68%) |
| M2 | Tỷ lệ khử trùng xuyên phiên bản | -35,04% và -35,83% | Bảng `elements` còn 15.006.000 dòng; bảng `bibtex` còn 1.177.293 dòng; `hierarchy` có 22.532.299 cạnh |
| M2 | Hiệu năng chạy trên Colab CPU | 18.692,09 giây | 5 giờ 11 phút 32 giây cho 5 phiên chạy mới (0,7477 giây/bài), RAM đỉnh 845,34 MiB |
| M3 | Quy mô tập gán nhãn | 3.022 bài / 162.469 mục | 25 bài gán nhãn thủ công (1.150 mục) và 2.997 bài tự động (12,0%, gồm 161.319 mục) |
| M3 | Điểm MRR@5 trên tập Test | 1,0000 (ẩn tiêu đề: 0,9848) | Tính trên 373 cặp có đích arXiv theo quy ước Q&A M3 (nếu chia toàn bảng 540 dòng bằng 0,6907) |
| HF | Bộ dữ liệu 6 bảng Parquet | 38 phân mảnh / 3,92 GiB | Đóng gói nén Snappy phẳng, xem trực tiếp được trên Hugging Face Dataset Viewer |

## Tổ chức thư mục

- `src/crawler/`: Mã nguồn thu thập dữ liệu Milestone 1 (khám phá mã bài báo, tải nguồn, gọi Semantic Scholar theo lô, sao lưu, gộp phân vùng).
- `src/parser/`: Mã nguồn phân tích LaTeX/BibTeX Milestone 2 (gom tệp đa nguồn, dựng cây phân cấp, chuẩn hóa toán, khử trùng và kiểm tra khóa ngoại bằng SQLite).
- `src/matching/`: Mã nguồn khớp trích dẫn Milestone 3 (làm sạch chuỗi, tạo nhãn, trích xuất 25 đặc trưng, huấn luyện mô hình xếp hạng và kiểm tra độ bền).
- `configs/parser_roots.json`: Danh sách cấu hình tệp gốc biên dịch cho một số bài báo có nhiều tệp `.tex` đặc biệt.
- `docs/`: Các notebook phân tích dữ liệu và kiểm tra từng bước của M1, M2 và M3 (`01` đến `09`).
- `tools/`: Các kịch bản hỗ trợ chạy trên Colab, gộp dữ liệu 5 thành viên, sinh báo cáo Jupyter Book, đóng gói dữ liệu Hugging Face và xuất file Poster A2.
- `colab_crawler.ipynb`, `colab_parser_full.ipynb`, `kaggle_crawler.ipynb`: Các notebook dùng để chạy thu thập và phân tích trên Google Colab và Kaggle.
- `pyproject.toml`, `requirements.txt`, `src/requirements.txt`: Khai báo thư viện phụ thuộc và các lệnh dòng lệnh của dự án.

## Cài đặt

Dự án yêu cầu Python từ 3.10 trở lên. Nếu có khóa `S2_API_KEY` của Semantic Scholar, bạn có thể đặt trong biến môi trường hoặc tệp `.env` ở thư mục gốc (không đưa tệp `.env` lên Git).

```bash
git clone https://github.com/NguyenQuocDat06-AI/arxiv-harvester.git
cd arxiv-harvester

python -m venv .venv
source .venv/bin/activate

pip install -r requirements.txt
pip install -e .

# Cài thêm nếu cần biên dịch báo cáo Jupyter Book hoặc xuất file Poster .pptx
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

Phần này trình bày cách gán nhãn, danh sách đặc trưng và kết quả thực nghiệm của giai đoạn khớp tài liệu tham khảo (quá trình phân tích chi tiết có thể xem thêm trong notebook `docs/09_m3_feature_eda_and_matching.ipynb`).

### 1. Quy trình gán nhãn và chia tập dữ liệu

Trong phạm vi một bài báo `arxiv_id`, bài toán cần tìm mã `ref_arxiv_id` đúng trong bảng `references` (M1) cho từng mục `citation_key` trong bảng `bibtex` (M2). Nếu tài liệu được trích dẫn là sách, báo cáo kỹ thuật hoặc bài báo không có bản thảo trên arXiv thì nhãn thực `groundtruth_arxiv_id` mang giá trị `null`.

- **Tập gán nhãn thủ công (Manual):** Mỗi thành viên chọn 5 bài báo có từ 20 mục BibTeX và 20 tham chiếu arXiv trở lên (tổng cộng 25 bài cho nhóm 5 người), thu được 1.150 mục BibTeX (gồm 1.003 mục có đích trên arXiv và 147 mục không có bản arXiv).
- **Tập gán nhãn tự động (Automatic):** Áp dụng bộ quy tắc so khớp mã arXiv trong đường dẫn/DOI kết hợp độ giống nhau của tiêu đề, họ tác giả và năm xuất bản trên 2.997 bài báo (chiếm 12,0% trong số 24.975 bài còn lại, đáp ứng mức yêu cầu tối thiểu 10%), thu được 161.319 mục BibTeX (58.535 mục có đích arXiv).
- **Cách chia tập Train / Valid / Test:** Dữ liệu được chia theo đơn vị bài báo `arxiv_id` để các mục của cùng một bài không nằm lẫn giữa hai tập:
  - Tập Test: 5 bài Manual và 5 bài Auto (mỗi thành viên đóng góp 1 bài Manual và 1 bài Auto), gồm 10 bài với 540 mục (260 mục Manual, 280 mục Auto; có 373 mục mang đích arXiv và 167 mục `null`).
  - Tập Validation: 5 bài Manual và 5 bài Auto, gồm 10 bài với 414 mục (217 mục Manual, 197 mục Auto; có 277 mục mang đích arXiv).
  - Tập Train: 15 bài Manual và 2.987 bài Auto, gồm 3.002 bài với 161.515 mục. Bộ biến đổi TF-IDF chỉ được huấn luyện trên tập Train.

Mỗi dòng trong tệp nhãn thủ công `manual_labels.jsonl` lưu thông tin đối chiếu của một cặp `(arxiv_id, citation_key)` theo cấu trúc sau:

```json
{
  "arxiv_id": "2406.14092",
  "member_id": "24120474",
  "citation_key": "vaswani2017attention",
  "groundtruth_arxiv_id": "1706.03762",
  "match_reason": "exact_normalized_title",
  "confidence": 0.99,
  "bib_title": "Attention Is All You Need",
  "bib_authors": ["Vaswani, Ashish", "Shazeer, Noam"],
  "bib_year": 2017,
  "ref_title": "Attention is All you Need",
  "ref_authors": ["Ashish Vaswani", "Noam Shazeer"],
  "ref_year": 2017
}
```

### 2. Thiết kế 25 đặc trưng

Nhóm sử dụng các đặc trưng văn bản, thống kê và cấu trúc cây cổ điển để huấn luyện trên 5.802.835 cặp ứng viên:

| Nhóm đặc trưng | Số biến | Các biến thành phần | Ý nghĩa chính |
|---|---:|---|---|
| 1. Tiêu đề | 7 | `title_exact_norm`, `title_token_jaccard`, `title_token_dice`, `title_containment_bib_in_ref`, `title_rapidfuzz_ratio`, `title_tfidf_cosine`, `title_len_ratio` | Đo mức độ trùng khớp tiêu đề sau khi đã bỏ lệnh LaTeX, kết hợp cả so khớp từ vựng, khoảng cách ký tự và trọng số TF-IDF (1-2 gram). |
| 2. Tác giả | 5 | `first_author_surname_match`, `author_surname_jaccard`, `author_surname_recall`, `author_initial_surname_match`, `author_count_diff` | Tách họ và chữ cái đầu của tên để xử lý sự khác nhau giữa cách ghi "Họ, Tên" với "Tên Họ" cũng như trường hợp viết tắt "et al." trong tệp `.bbl`. |
| 3. Thời gian và khóa trích dẫn | 5 | `arxiv_id_exact_match`, `year_exact_match`, `year_abs_diff`, `year_diff_signed`, `cite_key_author_year_hit` | Kiểm tra mã arXiv nếu có sẵn trong URL/eprint, đo chênh lệch năm có xét dấu (bản thảo arXiv thường sớm hơn bản đăng hội nghị 0 hoặc 1 năm) và kiểm tra họ/năm nằm ngay trong tên khóa trích dẫn. |
| 4. Vị trí tương đối trong bài | 4 | `title_tfidf_margin_to_best`, `title_tfidf_rank_inv`, `author_jaccard_margin_to_best`, `pool_size_log` | So sánh điểm của ứng viên hiện tại với ứng viên cao điểm nhất trong cùng danh sách tham khảo của bài báo đó. |
| 5. Ngữ cảnh cây cấu trúc M2 | 4 | `hier_cite_count`, `hier_in_intro_or_related`, `hier_context_title_tfidf_cosine`, `hier_context_author_hit` | Truy ngược câu văn chứa lệnh `\cite{}` và tiêu đề mục cha từ hai bảng `elements` và `hierarchy` của M2 để kiểm tra xem họ tác giả hoặc từ khóa tiêu đề có xuất hiện ngay trong lời văn trích dẫn hay không. |

Một số quan sát thực tế từ tập dữ liệu giải thích cho việc chọn các nhóm biến trên:
- Trong 29.309 mục BibTeX khảo sát, có 70,78% mục không có DOI, 88,99% không có URL và chỉ 10,11% ghi trực tiếp mã arXiv; ngoài ra 23,79% cặp khớp đúng bị lệch số lượng tác giả do viết tắt "et al.". Vì vậy mô hình cần kết hợp độ tương đồng mờ trên tiêu đề và tỷ lệ phủ họ tác giả (`author_surname_recall`).
- Chênh lệch giữa năm ghi trong BibTeX và năm nộp bản đầu trên arXiv tập trung chủ yếu ở mức 0 năm (64,28%) và +1 năm (28,81%), trong khi mức -1 năm chỉ chiếm 0,30%. Biến có dấu `year_diff_signed` giúp phân biệt hai chiều chênh lệch này rõ hơn so với chỉ lấy trị tuyệt đối.
- Có 98,05% mục BibTeX tìm lại được câu trích dẫn trong cây cấu trúc M2. Ở các cặp khớp đúng, tỷ lệ họ tác giả đầu xuất hiện ngay trong câu văn chứa `\cite{}` là 63,88%, trong khi ở các cặp sai chỉ là 7,39% (ROC-AUC đơn biến của `hier_context_author_hit` đạt 0,7825).

### 3. Kết quả đánh giá mô hình

Theo giải đáp Q&A Milestone 3 của giảng viên, các mục không có bài đích trên arXiv không phải mẫu khớp hợp lệ nên không đưa vào mẫu số $|Q|$ khi tính MRR@5. Do đó chỉ số chính được tính trực tiếp trên tập các cặp có groundtruth arXiv (277 cặp trên Validation, 373 cặp trên Test và 1.003 cặp trên 5-Fold Manual CV), kèm theo tỷ lệ quy đổi nếu chia cho toàn bộ số dòng của bảng `predictions` (bao gồm cả các dòng `groundtruth_arxiv_id = null`):

$$\text{MRR@5} = \frac{1}{|Q|} \sum_{i=1}^{|Q|} \frac{1}{\text{rank}_i}$$

#### Kết quả trên tập Validation và tập Test cố định

| Mô hình | Valid MRR@5 (277 cặp khớp) | Test MRR@5 (373 cặp khớp) | Test-Manual (231 cặp) | Test-Auto (142 cặp) | Recall@1 | Recall@5 |
|---|---:|---:|---:|---:|---:|---:|
| Heuristic Baseline | 1,0000 | 1,0000 | 1,0000 | 1,0000 | 100,0% | 100,0% |
| Logistic Regression | 1,0000 | 1,0000 | 1,0000 | 1,0000 | 100,0% | 100,0% |
| Random Forest | 1,0000 | 1,0000 | 1,0000 | 1,0000 | 100,0% | 100,0% |
| LightGBM Ranker (chọn xuất bảng) | 1,0000 | 1,0000 | 1,0000 | 1,0000 | 100,0% | 100,0% |

Nếu tính trên toàn bộ số dòng trong bảng `predictions` (coi các mục `null` nhận điểm 0), tỷ lệ quy đổi tương ứng cho cả 4 phương pháp là `277/414 = 0,6691` trên Validation và `373/540 = 0,6907` trên Test (Test-Manual `231/260 = 0,8885`, Test-Auto `142/280 = 0,5071`).

#### Kết quả thử nghiệm khi ẩn mã arXiv hoặc tiêu đề `.bbl` bị rút gọn, bị khuyết

Do trên tập Test đủ trường (S0) và cả khi ẩn mã arXiv/DOI tường minh (S1), cả 4 phương pháp đều xếp đúng hạng 1 cho toàn bộ 373/373 cặp có đích arXiv (MRR@5 = 1,0000), nhóm kiểm tra thêm hai tình huống suy giảm tiêu đề thường gặp khi đọc tệp `.bbl` ngoài thực tế (chạy qua `python -m matching.analysis`, không làm thay đổi bảng `predictions` nộp chính thức):
- Kịch bản rút gọn tiêu đề (S2): cắt còn 60% tiêu đề, ẩn mã arXiv trực tiếp và chỉ giữ họ tác giả đầu.
- Kịch bản khuyết tiêu đề (S3): ẩn hoàn toàn tiêu đề và mã arXiv, mô hình chỉ còn dựa vào tác giả, năm, khóa trích dẫn, vị trí tương đối và ngữ cảnh câu trích dẫn từ cây M2.

Bảng dưới đây ghi lại điểm MRR@5 trên tập Test (`|Q| = 373` cặp khớp) và kiểm định chéo 5-fold theo bài báo trên 25 bài Manual (`|Q| = 1.003` cặp khớp):

| Mô hình / Cấu hình đặc trưng | Test S2 | Test S3 | 5-Fold CV (đủ trường) | 5-Fold CV (S2) | 5-Fold CV (S3) |
|---|---:|---:|---:|---:|---:|
| Heuristic Baseline | 0,9754 | 0,8811 | 0,9995 | 0,9485 | 0,8868 |
| Logistic Regression | 0,9915 | 0,9826 | 1,0000 | 0,9967 | 0,9704 |
| Random Forest | 0,9987 | 0,9781 | 1,0000 | 0,9967 | 0,9775 |
| LightGBM Ranker (A1: 17 biến cơ bản) | 0,9973 | 0,9830 | 1,0000 | 0,9952 | 0,9730 |
| LightGBM Ranker (A2: thêm 4 biến tương đối) | 0,9960 | 0,9792 | 1,0000 | 0,9964 | 0,9734 |
| LightGBM Ranker (A3: đủ 25 biến có ngữ cảnh M2) | 0,9973 | 0,9848 | 1,0000 | 0,9959 | 0,9781 |

Nhận xét từ kết quả thực nghiệm:
- Trong 540 mục của tập Test cố định có 373 mục mang đích arXiv (231/260 Manual và 142/280 Auto) và 167 mục (30,93%) là sách hoặc bài báo ngoài arXiv được gán `null`. Theo Q&A M3, việc loại 167 mục không có đích arXiv khỏi mẫu số $|Q|$ phản ánh đúng chất lượng xếp hạng thực của mô hình (`1,0000`).
- Khi bị mất thông tin tiêu đề (kịch bản S3), quy tắc Heuristic giảm xuống 0,8811 trên tập Test (Recall@1 đạt 80,97%) và 0,8868 trên 5-Fold CV, trong khi LightGBM Ranker giữ được mức 0,9848 trên tập Test (Recall@1 đạt 97,32%, Recall@5 đạt 99,73%, cao hơn Heuristic +0,1037 MRR@5) và 0,9781 trên 5-Fold CV (Recall@1 đạt 96,05%).
- Việc bổ sung 4 biến ngữ cảnh câu trích dẫn từ cây cấu trúc M2 (từ cấu hình A2 lên A3) giúp cải thiện điểm MRR@5 ở kịch bản khuyết tiêu đề cả trên tập Test (từ 0,9792 lên 0,9848) lẫn trên kiểm định chéo 5-fold (từ 0,9734 lên 0,9781).

## Bộ dữ liệu 6 bảng trên Hugging Face

Dữ liệu đầu ra của cả 3 giai đoạn được đóng gói ở dạng bảng phẳng nén Snappy tại https://huggingface.co/datasets/nquocdat06/arxiv-harvester-data:

| Giai đoạn | Tên bảng | Đường dẫn tệp | Số phân mảnh | Số dòng | Dung lượng | Các cột dữ liệu |
|---|---|---|---:|---:|---:|---|
| M1 | `papers` | `data/papers/*.parquet` | 1 | 25.000 | 3,52 MiB | `arxiv_id`, `title`, `authors`, `submission_date`, `revised_dates`, `venue` |
| M1 | `references` | `data/references/*.parquet` | 1 | 456.149 | 74,23 MiB | `arxiv_id`, `ref_arxiv_id`, `ref_title`, `ref_authors`, `ref_submission_date`, `ref_s2_id` |
| M2 | `elements` | `data/elements/*.parquet` | 16 | 15.006.000 | 2.443,69 MiB | `element_id`, `arxiv_id`, `kind`, `content` |
| M2 | `hierarchy` | `data/hierarchy/*.parquet` | 16 | 22.532.299 | 1.301,81 MiB | `arxiv_id`, `version`, `element_id`, `parent_id` |
| M2 | `bibtex` | `data/bibtex/*.parquet` | 3 | 1.177.293 | 185,30 MiB | `arxiv_id`, `citation_key`, `entry_type`, `title`, `authors`, `year`, `doi`, `journal`, `url` |
| M3 | `predictions` | `data/predictions/*.parquet` | 1 | 162.469 | 4,06 MiB | `arxiv_id`, `partition`, `citation_key`, `groundtruth_arxiv_id`, `cand_1` đến `cand_5` |

Cách tải dữ liệu bằng thư viện `datasets` trong Python:

```python
from datasets import load_dataset

papers = load_dataset("nquocdat06/arxiv-harvester-data", name="papers", split="train")
predictions = load_dataset("nquocdat06/arxiv-harvester-data", name="predictions", split="train")
```

## Nhóm thực hiện

| Họ và tên | MSSV | GitHub | Dải mã arXiv phụ trách | Công việc đảm nhận |
|---|---|---|---|---|
| Nguyễn Quốc Đạt | 24120282 | [@NguyenQuocDat06-AI](https://github.com/NguyenQuocDat06-AI) | 2412.18848 đến 2501.02641 | Khám phá mã bài báo, lịch sử phiên bản, kiểm soát truy vấn mạng, CI và tài liệu |
| Nguyễn Đình Tuấn | 24120237 | [@tuan0306](https://github.com/tuan0306) | 2502.03235 đến 2502.08234 | Tải mã nguồn, nối tiếp HTTP Range, kiểm toán nguồn, sao lưu và huấn luyện mô hình M3 |
| Trần Nguyên Tân | 24120438 | [@nguyentan10052006-cmyk](https://github.com/nguyentan10052006-cmyk) | 2407.12839 đến 2407.17838 | Truy vấn lô Semantic Scholar, tải bù trích dẫn, tiền xử lý văn bản và gán nhãn M3 |
| Dương Phan Minh Trí | 24120470 | [@takryudor](https://github.com/takryudor) | 2406.17938 đến 2407.02838 | Thiết kế bảng Parquet, gộp phân vùng, phân tích LaTeX/BibTeX, kiểm chuẩn và đặc trưng M3 |
| Trịnh Vỹ Triết | 24120474 | [@AIVIETNAM-AIO-Triet-Descartes](https://github.com/AIVIETNAM-AIO-Triet-Descartes) | 2406.12938 đến 2406.17937 | Giao diện dòng lệnh, chạy thực nghiệm Colab/Kaggle, đo tài nguyên, Jupyter Book, đóng gói HF và Poster |

## Tài liệu tham khảo

- Allen Institute for AI. (2026). *Semantic Scholar Academic Graph API*. https://api.semanticscholar.org/api-docs/
- Ammar, W., Groeneveld, D., Bhagavatula, C., Beltagy, I., Crawford, M., Downey, D., Dunkelberger, J., Elgohary, A., Feldman, S., Ha, V., Kinney, R., Kohlmeier, S., Lo, K., Murray, T., Ooi, H.-H., Peters, M., Power, J., Skjonsberg, S., Wang, L., ... Etzioni, O. (2018). Construction of the literature graph in Semantic Scholar. *Proceedings of NAACL-HLT 2018*, 3, 84-91. https://arxiv.org/abs/1805.02234
- arXiv.org. (2025). *arXiv API User's Manual & Open Archives Initiative (OAI-PMH)*. https://info.arxiv.org/help/api/
- Bachmann, M. (2025). *RapidFuzz: Rapid fuzzy string matching in Python and C++*. https://github.com/rapidfuzz/RapidFuzz
- Hugging Face. (2026). *Datasets and Hub Parquet format documentation*. https://huggingface.co/docs/datasets/
- Ke, G., Meng, Q., Finley, T., Wang, T., Chen, W., Ma, W., Ye, Q., & Liu, T.-Y. (2017). LightGBM: A highly efficient gradient boosting decision tree. *Advances in Neural Information Processing Systems (NeurIPS)*, 30, 3146-3154.
- Kinney, R., Anastasiades, C., Authur, R., Beltagy, I., Bragg, J., Buraczynski, A., Cachola, I., Candra, S., Chandrasekhar, Y., Cohan, A., Crawford, M., Downey, D., Dunkelberger, J., Etzioni, O., Evans, R., Feldman, S., Gorney, J., Graham, D., Hu, F., ... Weld, D. S. (2023). *The Semantic Scholar Open Data Platform* (arXiv Preprint arXiv:2301.10140). https://arxiv.org/abs/2301.10140
- Pedregosa, F., Varoquaux, G., Gramfort, A., Michel, V., Thirion, B., Grisel, O., Blondel, M., Prettenhofer, P., Weiss, R., Dubourg, V., Vanderplas, J., Passos, A., Cournapeau, D., Brucher, M., Perrot, M., & Duchesnay, E. (2011). Scikit-learn: Machine learning in Python. *Journal of Machine Learning Research*, 12, 2825-2830.
