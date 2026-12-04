"""Sinh Poster báo cáo hội nghị khoa học 1 trang khổ đứng A2 (420mm x 594mm) với typo, toán học STIX và hình vẽ nâng cao."""
from __future__ import annotations

import argparse
from decimal import Decimal, ROUND_HALF_UP
import json
import math
from pathlib import Path
import re
from typing import Any

import matplotlib
matplotlib.use("Agg")
from matplotlib import font_manager
from matplotlib.lines import Line2D
from matplotlib.patches import FancyArrowPatch, FancyBboxPatch, Patch
import matplotlib.pyplot as plt
from matplotlib.ticker import FuncFormatter
import numpy as np
from PIL import Image, ImageFont
import pyarrow.parquet as pq
from pptx import Presentation
from pptx.dml.color import RGBColor
from pptx.enum.shapes import MSO_SHAPE
from pptx.enum.text import MSO_ANCHOR, MSO_AUTO_SIZE, PP_ALIGN
from pptx.oxml.xmlchemy import OxmlElement
from pptx.util import Inches, Pt

# Kích thước chuẩn khổ đứng A2: 420 mm x 594 mm
A2_WIDTH_IN = 420.0 / 25.4   # 16.5354 in
A2_HEIGHT_IN = 594.0 / 25.4  # 23.3858 in

# Bảng màu chuẩn bộ nhận diện Trường ĐH Khoa học Tự nhiên, ĐHQG-HCM (#003F88) trên nền giấy trắng
HCMUS_BLUE = RGBColor(0x00, 0x3F, 0x88)     # #003F88
TITLE_NAVY = RGBColor(0x00, 0x28, 0x55)     # #002855
STEEL = RGBColor(0x2B, 0x6C, 0xB0)          # #2B6CB0
ACCENT_TEAL_RGB = RGBColor(0x0D, 0x73, 0x77)  # #0D7377
CODE_BLUE = RGBColor(0x0B, 0x3D, 0x6B)      # #0B3D6B
SLATE = RGBColor(0x64, 0x74, 0x8B)          # #64748B
LIGHT_SLATE = RGBColor(0x94, 0xA3, 0xB8)    # #94A3B8
FOOTER_BG = RGBColor(0xF4, 0xF7, 0xFB)      # #F4F7FB
TABLE_HDR = RGBColor(0xEB, 0xF1, 0xF8)      # #EBF1F8
SUBTLE_BG = RGBColor(0xF8, 0xFA, 0xFC)      # #F8FAFC
TOTAL_BG = RGBColor(0xE8, 0xF0, 0xF9)       # #E8F0F9
WHITE = RGBColor(0xFF, 0xFF, 0xFF)
TEXT_MAIN = RGBColor(0x1A, 0x20, 0x2C)      # #1A202C
TEXT_MUTED = RGBColor(0x4A, 0x55, 0x68)     # #4A5568
BORDER = RGBColor(0xCB, 0xD5, 0xE1)         # #CBD5E1
HAIRLINE = RGBColor(0xE2, 0xE8, 0xF0)       # #E2E8F0

ACCENT_TEAL_HEX = "#0D7377"

# Font chính thức theo nhận diện HCMUS (Segoe UI) và monospace (Consolas) cho mã/lệnh LaTeX
FONT_NAME = "Segoe UI"
FONT_MONO = "Consolas"

# Bộ font dự phòng cục bộ trên Linux cho Matplotlib và đo kiểm kích thước văn bản chính xác
LATO_DIR = Path("/usr/share/fonts/truetype/lato")
LATO_REG = str(LATO_DIR / "Lato-Regular.ttf") if (LATO_DIR / "Lato-Regular.ttf").is_file() else "/usr/share/fonts/truetype/liberation/LiberationSans-Regular.ttf"
LATO_BOLD = str(LATO_DIR / "Lato-Bold.ttf") if (LATO_DIR / "Lato-Bold.ttf").is_file() else "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf"
LATO_ITALIC = str(LATO_DIR / "Lato-Italic.ttf") if (LATO_DIR / "Lato-Italic.ttf").is_file() else "/usr/share/fonts/truetype/liberation/LiberationSans-Italic.ttf"
LATO_BOLD_ITALIC = str(LATO_DIR / "Lato-BoldItalic.ttf") if (LATO_DIR / "Lato-BoldItalic.ttf").is_file() else LATO_BOLD
MONO_REG = "/usr/share/fonts/truetype/liberation/LiberationMono-Regular.ttf"
MONO_BOLD = "/usr/share/fonts/truetype/liberation/LiberationMono-Bold.ttf"

REQUIRED_LOGO_FILES = (
    "hcmus_logo.png",
    "fit_hcmus_logo.png",
    "vnu_hcm_logo.png",
    "arxiv_logo.png",
    "github_logo.png",
    "jupyter_logo.png",
    "hf_logo.png",
)

MODEL_LABELS = {
    "heuristic_baseline": "Cơ sở\nquy tắc",
    "logistic_regression": "Logistic\nRegression",
    "random_forest": "Random\nForest",
    "lightgbm_ranker": "LightGBM\n(xếp hạng)",
}

FEATURE_VI_LABELS = {
    "title_token_jaccard": "Độ tương đồng Jaccard tiêu đề",
    "title_tfidf_cosine": "Cosine TF-IDF tiêu đề (1-2 gram)",
    "author_surname_recall": "Độ phủ họ tác giả",
    "title_tfidf_rank_inv": "Hạng nghịch đảo TF-IDF trong bài",
    "cite_key_author_year_hit": "Khớp họ và năm từ khóa trích dẫn",
    "title_tfidf_margin_to_best": "Độ lệch so với TF-IDF cao nhất",
    "year_abs_diff": "Độ lệch tuyệt đối năm xuất bản",
    "author_jaccard_margin_to_best": "Độ lệch Jaccard tác giả tốt nhất",
    "hier_context_author_hit": "Họ tác giả trong câu trích dẫn (M2)",
    "hier_context_title_tfidf_cosine": "Độ tương đồng Cosine câu trích (M2)",
}

FEATURE_GROUP_3 = {
    "title_token_jaccard": "meta",
    "title_tfidf_cosine": "meta",
    "author_surname_recall": "meta",
    "title_tfidf_rank_inv": "pool",
    "cite_key_author_year_hit": "meta",
    "title_tfidf_margin_to_best": "pool",
    "year_abs_diff": "meta",
    "author_jaccard_margin_to_best": "pool",
    "hier_context_author_hit": "hier",
    "hier_context_title_tfidf_cosine": "hier",
}


# ==================== ĐỊNH DẠNG SỐ CHUẨN TIẾNG VIỆT ====================

def fmt_int_vi(n: int | float) -> str:
    val = int(Decimal(str(n)).quantize(Decimal("1"), rounding=ROUND_HALF_UP))
    return f"{val:,}".replace(",", ".")


def fmt_dec_vi(x: float | int, decimals: int = 2) -> str:
    q = Decimal("1") if decimals == 0 else Decimal("1." + "0" * decimals)
    d = Decimal(str(x)).quantize(q, rounding=ROUND_HALF_UP)
    neg = d < 0
    s = f"{abs(d):f}"
    if "." in s:
        int_part, frac_part = s.split(".")
        int_fmt = f"{int(int_part):,}".replace(",", ".")
        out = f"{int_fmt},{frac_part}"
    else:
        out = f"{int(s):,}".replace(",", ".")
    return f"-{out}" if neg else out


# ==================== MÃ QR ISO/IEC 18004 (V4-L) ====================

def _gf_tables() -> tuple[list[int], list[int]]:
    exp = [0] * 512
    log = [0] * 256
    x = 1
    for i in range(255):
        exp[i] = x
        log[x] = i
        x <<= 1
        if x & 0x100:
            x ^= 0x11D
    for i in range(255, 512):
        exp[i] = exp[i - 255]
    return exp, log


_GF_EXP, _GF_LOG = _gf_tables()


def _gf_mul(a: int, b: int) -> int:
    if a == 0 or b == 0:
        return 0
    return _GF_EXP[_GF_LOG[a] + _GF_LOG[b]]


def _rs_encode(data: list[int], nsym: int = 20) -> list[int]:
    g = [1]
    for i in range(nsym):
        nxt = [0] * (len(g) + 1)
        root = _GF_EXP[i]
        for j, coef in enumerate(g):
            nxt[j] ^= coef
            nxt[j + 1] ^= _gf_mul(coef, root)
        g = nxt
    res = list(data) + [0] * nsym
    for i in range(len(data)):
        coef = res[i]
        if coef != 0:
            for j in range(1, len(g)):
                res[i + j] ^= _gf_mul(g[j], coef)
    return res[len(data):]


def _qr_format_bits(ec_bits: int, mask_id: int) -> int:
    data = (ec_bits << 3) | mask_id
    rem = data << 10
    for i in range(4, -1, -1):
        if rem & (1 << (i + 10)):
            rem ^= 0x537 << i
    return ((data << 10) | rem) ^ 0x5412


def _qr_mask_fn(mask_id: int, r: int, c: int) -> bool:
    if mask_id == 0:
        return (r + c) % 2 == 0
    if mask_id == 1:
        return r % 2 == 0
    if mask_id == 2:
        return c % 3 == 0
    if mask_id == 3:
        return (r + c) % 3 == 0
    if mask_id == 4:
        return (r // 2 + c // 3) % 2 == 0
    if mask_id == 5:
        return ((r * c) % 2 + (r * c) % 3) == 0
    if mask_id == 6:
        return (((r * c) % 2 + (r * c) % 3) % 2) == 0
    return (((r + c) % 2 + (r * c) % 3) % 2) == 0


def _qr_penalty(mat: np.ndarray) -> int:
    n = mat.shape[0]
    score = 0
    for seqs in (mat, mat.T):
        for line in seqs:
            rv, rl = int(line[0]), 1
            for v in line[1:]:
                iv = int(v)
                if iv == rv:
                    rl += 1
                else:
                    if rl >= 5:
                        score += 3 + (rl - 5)
                    rv, rl = iv, 1
            if rl >= 5:
                score += 3 + (rl - 5)
    for r in range(n - 1):
        for c in range(n - 1):
            blk = mat[r:r + 2, c:c + 2]
            if np.all(blk == 0) or np.all(blk == 1):
                score += 3
    return score


def render_verified_qr_png(url: str, out_path: Path, scale: int = 10, quiet: int = 3) -> Path:
    raw = url.encode("utf-8")
    assert len(raw) <= 78
    bits = [0, 1, 0, 0] + [(len(raw) >> i) & 1 for i in range(7, -1, -1)]
    for b in raw:
        bits.extend((b >> i) & 1 for i in range(7, -1, -1))
    bits.extend([0] * min(4, 80 * 8 - len(bits)))
    while len(bits) % 8 != 0:
        bits.append(0)
    data_cw = [int("".join(str(b) for b in bits[i:i + 8]), 2) for i in range(0, len(bits), 8)]
    pads = [0xEC, 0x11]
    pi = 0
    while len(data_cw) < 80:
        data_cw.append(pads[pi % 2])
        pi += 1
    full_cw = data_cw + _rs_encode(data_cw, 20)
    bit_stream = [(cw >> i) & 1 for cw in full_cw for i in range(7, -1, -1)] + [0] * 7

    n = 33
    mat = np.zeros((n, n), dtype=np.uint8)
    res = np.zeros((n, n), dtype=bool)
    for r0, c0 in ((0, 0), (0, n - 7), (n - 7, 0)):
        for dr in range(-1, 8):
            for dc in range(-1, 8):
                rr, cc = r0 + dr, c0 + dc
                if 0 <= rr < n and 0 <= cc < n:
                    res[rr, cc] = True
                    if 0 <= dr <= 6 and 0 <= dc <= 6:
                        mat[rr, cc] = 1 if (dr in (0, 6) or dc in (0, 6) or (2 <= dr <= 4 and 2 <= dc <= 4)) else 0
    for dr in range(-2, 3):
        for dc in range(-2, 3):
            res[26 + dr, 26 + dc] = True
            mat[26 + dr, 26 + dc] = 1 if max(abs(dr), abs(dc)) in (0, 2) else 0
    for i in range(8, n - 8):
        if not res[6, i]:
            res[6, i] = True
            mat[6, i] = 1 if i % 2 == 0 else 0
        if not res[i, 6]:
            res[i, 6] = True
            mat[i, 6] = 1 if i % 2 == 0 else 0
    for c in [0, 1, 2, 3, 4, 5, 7, 8]:
        res[8, c] = True
    for r in [0, 1, 2, 3, 4, 5, 7]:
        res[r, 8] = True
    for r in range(n - 8, n):
        res[r, 8] = True
    for c in range(n - 8, n):
        res[8, c] = True
    mat[n - 8, 8] = 1

    coords = []
    up, c = True, n - 1
    while c > 0:
        if c == 6:
            c -= 1
        for r in (range(n - 1, -1, -1) if up else range(n)):
            for dc in (0, -1):
                if not res[r, c + dc]:
                    coords.append((r, c + dc))
        up = not up
        c -= 2

    best_mat, best_pen = None, 10**9
    for mask_id in range(8):
        cand = mat.copy()
        for (r, cc), bit in zip(coords, bit_stream):
            cand[r, cc] = bit ^ (1 if _qr_mask_fn(mask_id, r, cc) else 0)
        fw = _qr_format_bits(0b01, mask_id)
        fb = [(fw >> (14 - i)) & 1 for i in range(15)]
        for idx, cc in enumerate([0, 1, 2, 3, 4, 5, 7, 8]):
            cand[8, cc] = fb[idx]
        for idx, rr in enumerate([7, 5, 4, 3, 2, 1, 0]):
            cand[rr, 8] = fb[8 + idx]
        for idx in range(7):
            cand[n - 1 - idx, 8] = fb[idx]
        cand[n - 8, 8] = 1
        for idx in range(8):
            cand[8, n - 8 + idx] = fb[7 + idx]
        pen = _qr_penalty(cand)
        if pen < best_pen:
            best_pen, best_mat = pen, cand

    padded = np.zeros((33 + 2 * quiet, 33 + 2 * quiet), dtype=np.uint8)
    padded[quiet:quiet + 33, quiet:quiet + 33] = best_mat
    rgb = np.full((padded.shape[0] * scale, padded.shape[1] * scale, 3), 255, dtype=np.uint8)
    rgb[np.repeat(np.repeat(padded == 1, scale, axis=0), scale, axis=1)] = [0x00, 0x3F, 0x88]
    out_path.parent.mkdir(parents=True, exist_ok=True)
    Image.fromarray(rgb, mode="RGB").save(out_path)
    return out_path


# ==================== BIỂU ĐỒ & SƠ ĐỒ HỌC THUẬT (350 DPI, LATO + STIX MATH) ====================

_LATO_LOADED = False


def _setup_plt() -> None:
    global _LATO_LOADED
    if not _LATO_LOADED and LATO_DIR.is_dir():
        for fp in sorted(LATO_DIR.glob("Lato-*.ttf")):
            font_manager.fontManager.addfont(str(fp))
        _LATO_LOADED = True
    plt.rcParams.update({
        "font.family": "sans-serif",
        "font.sans-serif": ["Lato", "Liberation Sans", "DejaVu Sans"],
        "mathtext.fontset": "stix",
        "axes.spines.top": False,
        "axes.spines.right": False,
        "axes.edgecolor": "#94A3B8",
        "axes.linewidth": 0.85,
        "figure.facecolor": "white",
        "axes.facecolor": "white",
        "savefig.dpi": 350,
    })


def render_charts(
    m2_summary: dict[str, Any],
    m3_summary: dict[str, Any],
    charts_dir: Path,
    feature_eda: dict[str, Any],
) -> dict[str, Path]:
    _setup_plt()
    charts_dir.mkdir(parents=True, exist_ok=True)
    paths: dict[str, Path] = {}

    # 0. Hình 1 MỚI: Sơ đồ kiến trúc 4 giai đoạn & minh họa liên kết ngữ cảnh M2 -> M3
    fig = plt.figure(figsize=(7.62, 2.30))
    ax = fig.add_axes([0, 0, 1, 1])
    ax.set_xlim(0, 7.62)
    ax.set_ylim(0, 2.30)
    ax.axis("off")

    lbl = m3_summary["labeling"]
    best_model_name = m3_summary["best_model"]
    best_test = m3_summary["models"][best_model_name]["test"]
    meda = feature_eda["metadata_and_year_lag_eda"]
    yl = meda["year_lag_distribution"]
    pairs_m = m3_summary["candidate_pairs_total"] / 1_000_000.0

    # Tầng trên (y = 1.24 -> 2.24): 4 khối xử lý nối mũi tên vector sắc nét
    stage_cards = [
        (0.04, 1.72, "M1: Thu thập đa bản", "Atom XML, OAI-PMH, Sem. Scholar", "Lọc ảnh tar, giữ .tex/.bib/.bbl", f"{fmt_int_vi(lbl['total_corpus_papers'])} bài, 456k trích dẫn", "#003F88", "#EBF1F8"),
        (1.98, 1.72, "M2: Phân tích LaTeX", "\\documentclass, \\input", "Cây 13 loại nút, khử 2 tầng", "15,01M nút, 1,18M BibTeX", "#003F88", "#EBF1F8"),
        (3.92, 1.72, "M3: Xếp hạng cổ điển", "25 biến (21 + 4 ngữ cảnh M2)", "LightGBM (lambdarank)", f"{fmt_int_vi(lbl['total_labeled_papers'])} bài, {fmt_dec_vi(pairs_m, 2)}M cặp", "#2B6CB0", "#EBF1F8"),
        (5.86, 1.72, "Đóng gói và Xuất bản", "6 bảng Parquet (Snappy)", "Kiểm chứng DAG qua SQLite", "38 phân mảnh, 3,92 GiB", ACCENT_TEAL_HEX, "#E6F4F4"),
    ]
    for idx, (bx, bw, title, l1, l2, metric, hdr_col, bg_col) in enumerate(stage_cards):
        by, bh = 1.24, 1.00
        card = FancyBboxPatch(
            (bx, by), bw, bh,
            boxstyle="round,pad=0.0,rounding_size=0.05",
            facecolor="white", edgecolor="#CBD5E1", linewidth=0.9, zorder=2,
        )
        ax.add_patch(card)
        hdr = FancyBboxPatch(
            (bx, by + bh - 0.27), bw, 0.27,
            boxstyle="round,pad=0.0,rounding_size=0.04",
            facecolor=hdr_col, edgecolor=hdr_col, linewidth=0.6, zorder=3,
        )
        ax.add_patch(hdr)
        # Che bo góc dưới của thanh tiêu đề
        ax.add_patch(FancyBboxPatch(
            (bx, by + bh - 0.27), bw, 0.12,
            boxstyle="square,pad=0.0", facecolor=hdr_col, edgecolor="none", zorder=3,
        ))
        ax.text(bx + bw / 2, by + bh - 0.135, title, ha="center", va="center", fontsize=8.0, fontweight="bold", color="white", zorder=4)
        ax.text(bx + bw / 2, by + 0.56, l1, ha="center", va="center", fontsize=7.0, color="#1A202C", zorder=4)
        ax.text(bx + bw / 2, by + 0.37, l2, ha="center", va="center", fontsize=6.9, color="#4A5568", zorder=4)
        badge = FancyBboxPatch(
            (bx + 0.06, by + 0.06), bw - 0.12, 0.20,
            boxstyle="round,pad=0.0,rounding_size=0.03",
            facecolor=bg_col, edgecolor="none", zorder=3,
        )
        ax.add_patch(badge)
        ax.text(bx + bw / 2, by + 0.16, metric, ha="center", va="center", fontsize=6.7, fontweight="bold", color=hdr_col, zorder=4)

        if idx < 3:
            ax.add_patch(FancyArrowPatch(
                (bx + bw + 0.03, by + 0.50), (bx + bw + 0.19, by + 0.50),
                arrowstyle="-|>,head_length=4.5,head_width=3.2",
                color="#003F88", linewidth=1.35, zorder=5,
            ))

    # Tầng dưới (y = 0.04 -> 1.06): Minh họa cơ chế truy vết ngữ cảnh M2 sang M3
    bot_bg = FancyBboxPatch(
        (0.04, 0.04), 7.54, 1.04,
        boxstyle="round,pad=0.0,rounding_size=0.05",
        facecolor="#F8FAFC", edgecolor="#CBD5E1", linewidth=0.85, zorder=1,
    )
    ax.add_patch(bot_bg)
    ax.text(0.18, 0.92, "Minh họa truy vết ngữ cảnh M2 sang bộ xếp hạng M3 (cứu trường hợp thiếu tiêu đề .bbl):", ha="left", va="center", fontsize=7.6, fontweight="bold", color="#003F88", zorder=3)

    # Khối trái dưới: Cây M2
    b_m2 = FancyBboxPatch((0.18, 0.14), 2.54, 0.64, boxstyle="round,pad=0.0,rounding_size=0.04", facecolor="white", edgecolor="#94A3B8", linewidth=0.8, zorder=2)
    ax.add_patch(b_m2)
    ax.text(0.27, 0.64, "Cây cấu trúc M2 (elements, hierarchy)", ha="left", va="center", fontsize=7.1, fontweight="bold", color="#003F88", zorder=3)
    ax.text(0.27, 0.45, "Tài liệu > Mục: Related Work", ha="left", va="center", fontsize=6.9, color="#4A5568", zorder=3)
    ax.text(0.27, 0.25, "Câu: \"... Vaswani \\cite{vaswani17} ...\"", ha="left", va="center", fontsize=7.0, fontweight="bold", color=ACCENT_TEAL_HEX, zorder=3)

    # Mũi tên ngữ cảnh M2 sang M3
    ax.add_patch(FancyArrowPatch(
        (2.75, 0.46), (3.41, 0.46),
        arrowstyle="-|>,head_length=4.2,head_width=3.0",
        color=ACCENT_TEAL_HEX, linewidth=1.35, linestyle="--", zorder=4,
    ))
    ax.text(3.08, 0.62, "4 biến\nngữ cảnh", ha="center", va="center", fontsize=6.7, fontweight="bold", color=ACCENT_TEAL_HEX, zorder=4)

    # Khối giữa dưới: Mục BibTeX khuyết tiêu đề + 21 biến siêu dữ liệu
    b_bib = FancyBboxPatch((3.44, 0.14), 1.80, 0.64, boxstyle="round,pad=0.0,rounding_size=0.04", facecolor="white", edgecolor="#94A3B8", linewidth=0.8, zorder=2)
    ax.add_patch(b_bib)
    ax.text(4.34, 0.64, "Mục BibTeX (khóa: vaswani17)", ha="center", va="center", fontsize=7.0, fontweight="bold", color="#003F88", zorder=3)
    ax.text(4.34, 0.45, "Tác giả: Vaswani et al. (2017)", ha="center", va="center", fontsize=6.85, color="#1A202C", zorder=3)
    ax.text(4.34, 0.25, "Δy + Họ + 21 biến siêu dữ liệu", ha="center", va="center", fontsize=6.65, color="#4A5568", zorder=3)

    ax.add_patch(FancyArrowPatch(
        (5.27, 0.46), (5.57, 0.46),
        arrowstyle="-|>,head_length=4.2,head_width=3.0",
        color="#003F88", linewidth=1.35, zorder=4,
    ))

    # Khối phải dưới: 5 ứng viên đầu (predictions)
    b_rank = FancyBboxPatch((5.60, 0.14), 1.86, 0.64, boxstyle="round,pad=0.0,rounding_size=0.04", facecolor="white", edgecolor=ACCENT_TEAL_HEX, linewidth=1.1, zorder=2)
    ax.add_patch(b_rank)
    ax.text(6.53, 0.64, "5 hạng đầu LightGBM (predictions)", ha="center", va="center", fontsize=6.85, fontweight="bold", color=ACCENT_TEAL_HEX, zorder=3)
    ax.text(5.70, 0.44, "Hạng 1: 1706.03762 (Khớp đúng)", ha="left", va="center", fontsize=6.85, fontweight="bold", color=ACCENT_TEAL_HEX, zorder=3)
    ax.text(5.70, 0.25, "Hạng 2 đến 5: ứng viên references", ha="left", va="center", fontsize=6.6, color="#4A5568", zorder=3)

    p0 = charts_dir / "chart_architecture.png"
    fig.savefig(p0)
    plt.close(fig)
    paths["architecture"] = p0

    # 1. Hình 2: Kết quả phân tích M2 & Khử trùng xuyên phiên bản (tăng wspace thoáng)
    fig, (ax1, ax2) = plt.subplots(
        1, 2, figsize=(7.62, 2.60), gridspec_kw={"width_ratios": [1.24, 1.0], "wspace": 0.48}
    )
    sc = m2_summary["m2_status_counts"]
    total_ver = sum(sc.values())
    st_labels = [
        "Thành công",
        "Bán phần",
        "Chỉ có PDF (không TeX)",
        "Lỗi cú pháp",
        "Thiếu nguồn\n(169 HTTP 404 + 11 chờ)",
    ]
    st_vals = [
        sc.get("success", 0),
        sc.get("partial", 0),
        sc.get("empty_no_tex", 0),
        sc.get("error", 0),
        sc.get("error_missing_source", 0),
    ]
    st_cols = ["#003F88", "#2B6CB0", "#94A3B8", "#64748B", "#CBD5E1"]
    y_pos = np.arange(len(st_labels))
    bars = ax1.barh(y_pos, st_vals, color=st_cols, height=0.58)
    ax1.set_yticks(y_pos)
    ax1.set_yticklabels(st_labels, fontsize=8.3, color="#1A202C")
    ax1.invert_yaxis()
    ax1.set_xlim(0, 52000)
    ax1.set_xticks([0, 15000, 30000, 45000])
    ax1.xaxis.set_major_formatter(FuncFormatter(lambda v, _: "0" if v == 0 else f"{int(v // 1000)}k"))
    ax1.tick_params(axis="x", labelsize=8.0, colors="#4A5568")
    ax1.set_xlabel("Số phiên bản", fontsize=8.2, color="#4A5568")
    ax1.set_title("(a) Trạng thái phân tích 41.498 phiên bản", fontsize=8.8, fontweight="bold", color="#003F88", pad=9)
    ax1.grid(axis="x", linestyle=":", alpha=0.55, color="#CBD5E1")
    ax1.set_axisbelow(True)
    for b, v in zip(bars, st_vals):
        pct = v * 100.0 / total_ver
        ax1.text(
            v + 750,
            b.get_y() + b.get_height() / 2,
            f"{fmt_int_vi(v)} ({fmt_dec_vi(pct, 1)}%)",
            va="center",
            fontsize=7.8,
            color="#1A202C",
        )

    dd = m2_summary["m2_deduplication"]
    cats = ["elements\n(23,10M còn 15,01M)", "bibtex\n(1,83M còn 1,18M)"]
    kept_pct = [(1.0 - dd["elements"]["reduction_rate"]) * 100.0, (1.0 - dd["bibtex"]["reduction_rate"]) * 100.0]
    rem_pct = [dd["elements"]["reduction_rate"] * 100.0, dd["bibtex"]["reduction_rate"] * 100.0]
    y2 = np.arange(len(cats))
    ax2.barh(y2, kept_pct, height=0.44, color="#003F88", label="Giữ lại")
    ax2.barh(y2, rem_pct, left=kept_pct, height=0.44, color="#CBD5E1", label="Loại bỏ")
    ax2.set_yticks(y2)
    ax2.set_yticklabels(cats, fontsize=8.0, color="#1A202C")
    ax2.invert_yaxis()
    ax2.set_xlim(0, 100)
    ax2.set_xticks([0, 25, 50, 75, 100])
    ax2.xaxis.set_major_formatter(FuncFormatter(lambda v, _: f"{int(v)}%"))
    ax2.tick_params(axis="x", labelsize=8.0, colors="#4A5568")
    ax2.set_xlabel("Tỷ lệ bản ghi (%)", fontsize=8.2, color="#4A5568")
    ax2.set_title("(b) Khử trùng xuyên phiên bản", fontsize=8.8, fontweight="bold", color="#003F88", pad=19)
    ax2.legend(frameon=False, fontsize=7.8, ncol=2, loc="upper center", bbox_to_anchor=(0.48, 1.15))
    for i in range(2):
        ax2.text(kept_pct[i] / 2, y2[i], f"{fmt_dec_vi(kept_pct[i], 2)}%", ha="center", va="center", fontsize=7.8, fontweight="bold", color="white")
        ax2.text(kept_pct[i] + rem_pct[i] / 2, y2[i], f"-{fmt_dec_vi(rem_pct[i], 2)}%", ha="center", va="center", fontsize=7.8, fontweight="bold", color="#1A202C")
    ax2.set_ylim(1.45, -0.55)

    fig.subplots_adjust(left=0.22, right=0.985, top=0.82, bottom=0.18, wspace=0.48)
    p1 = charts_dir / "chart_m1_m2_overview.png"
    fig.savefig(p1)
    plt.close(fig)
    paths["m1_m2"] = p1

    # 2. Hình 3: EDA 2-Panel (a) ROC-AUC 10 đặc trưng + (b) Phân bố độ trễ năm (không lặp suptitle)
    fig, (ax_auc, ax_lag) = plt.subplots(
        1, 2, figsize=(7.62, 3.28), gridspec_kw={"width_ratios": [1.72, 1.0], "wspace": 0.24}
    )
    grp_colors = {"meta": "#003F88", "pool": "#2B6CB0", "hier": ACCENT_TEAL_HEX}
    auc_by_name = {item["feature"]: item for item in feature_eda["feature_separation_auc"]}
    showcase = [
        "title_token_jaccard",
        "title_tfidf_cosine",
        "author_surname_recall",
        "title_tfidf_rank_inv",
        "cite_key_author_year_hit",
        "title_tfidf_margin_to_best",
        "year_abs_diff",
        "author_jaccard_margin_to_best",
        "hier_context_author_hit",
        "hier_context_title_tfidf_cosine",
    ]
    items = sorted(
        [auc_by_name[f] for f in showcase if f in auc_by_name],
        key=lambda it: it["roc_auc"],
        reverse=True,
    )
    f_labels = [FEATURE_VI_LABELS[it["feature"]] for it in items]
    f_vals = [it["roc_auc"] for it in items]
    f_cols = [grp_colors[FEATURE_GROUP_3[it["feature"]]] for it in items]
    y_pos = np.arange(len(f_labels))
    bars = ax_auc.barh(y_pos, f_vals, color=f_cols, height=0.62)
    ax_auc.set_yticks(y_pos)
    ax_auc.set_yticklabels(f_labels, fontsize=7.9, color="#1A202C")
    ax_auc.invert_yaxis()
    ax_auc.set_xlim(0.50, 1.088)
    ax_auc.set_xticks([0.5, 0.6, 0.7, 0.8, 0.9, 1.0])
    ax_auc.xaxis.set_major_formatter(FuncFormatter(lambda v, _: fmt_dec_vi(v, 1)))
    ax_auc.tick_params(axis="x", labelsize=7.8, colors="#4A5568")
    ax_auc.grid(axis="x", linestyle=":", alpha=0.55, color="#CBD5E1")
    ax_auc.set_axisbelow(True)
    n_eda_pairs = feature_eda["n_candidate_pairs_analyzed"]
    ax_auc.set_xlabel(rf"$\mathrm{{ROC\text{{-}}AUC}}$ ($N = {fmt_int_vi(n_eda_pairs)}$ cặp)", fontsize=8.0, color="#4A5568")
    ax_auc.set_title(r"(a) $\mathrm{ROC\text{-}AUC}$ 10 đặc trưng tiêu biểu", fontsize=8.8, fontweight="bold", color="#003F88", pad=22)
    for b, v in zip(bars, f_vals):
        is_hier = b.get_facecolor()[:3] == tuple(int(ACCENT_TEAL_HEX[i:i + 2], 16) / 255.0 for i in (1, 3, 5))
        ax_auc.text(
            v + 0.007, b.get_y() + b.get_height() / 2, fmt_dec_vi(v, 4),
            va="center", fontsize=7.5, fontweight="bold" if is_hier else "normal",
            color=ACCENT_TEAL_HEX if is_hier else "#1A202C",
        )

    legend_handles = [
        Patch(facecolor="#003F88", label="Siêu dữ liệu (M1/M2)"),
        Patch(facecolor="#2B6CB0", label="Tương đối ứng viên"),
        Patch(facecolor=ACCENT_TEAL_HEX, label="Ngữ cảnh cây M2"),
    ]
    ax_auc.legend(handles=legend_handles, frameon=False, fontsize=7.0, ncol=3, loc="upper center", bbox_to_anchor=(0.44, 1.115), columnspacing=0.65, handletextpad=0.35)

    lag_labels = ["-2", "-1", "0", "+1", "+2", "+3..+4"]
    lag_pcts = [
        yl["-2"]["pct"],
        yl["-1"]["pct"],
        yl["0"]["pct"],
        yl["1"]["pct"],
        yl["2"]["pct"],
        yl["3"]["pct"] + yl["4"]["pct"],
    ]
    n_lag_samples = meda["year_lag_samples"]
    lag_ratio = int(round(yl["1"]["count"] / max(1, yl["-1"]["count"])))
    bar_cols = ["#94A3B8", "#94A3B8", "#003F88", "#2B6CB0", "#64748B", "#94A3B8"]
    lx_pos = np.arange(len(lag_labels))
    lbars = ax_lag.bar(lx_pos, lag_pcts, width=0.58, color=bar_cols, zorder=3)
    ax_lag.set_xticks(lx_pos)
    ax_lag.set_xticklabels(lag_labels, fontsize=8.0, color="#1A202C")
    ax_lag.set_ylim(0, max(78, int(max(lag_pcts) + 14)))
    ax_lag.set_yticks([0, 20, 40, 60])
    ax_lag.yaxis.set_major_formatter(FuncFormatter(lambda v, _: f"{int(v)}%"))
    ax_lag.tick_params(axis="y", labelsize=7.8, colors="#4A5568")
    ax_lag.set_xlabel(r"$\Delta y = y_{\mathrm{bib}} - y_{\mathrm{arXiv}}$ (năm)", fontsize=8.0, color="#4A5568")
    ax_lag.set_title(rf"(b) Độ trễ năm ($n = {fmt_int_vi(n_lag_samples)}$)", fontsize=8.8, fontweight="bold", color="#003F88", pad=22)
    ax_lag.grid(axis="y", linestyle=":", alpha=0.55, color="#CBD5E1", zorder=1)
    ax_lag.set_axisbelow(True)
    for b, v in zip(lbars, lag_pcts):
        ax_lag.text(b.get_x() + b.get_width() / 2, v + 1.6, f"{fmt_dec_vi(v, 1)}%", ha="center", va="bottom", fontsize=7.3, color="#1A202C")
    ax_lag.annotate(
        rf"${lag_ratio}\times$ so với $-1$",
        xy=(3.05, lag_pcts[3] + 5.0),
        xytext=(3.95, lag_pcts[3] + 19.5),
        ha="center", va="center",
        fontsize=7.3, fontweight="bold", color="#2B6CB0",
        arrowprops=dict(arrowstyle="->", color="#2B6CB0", lw=0.85, connectionstyle="arc3,rad=-0.18"),
        zorder=5,
    )

    fig.subplots_adjust(left=0.315, right=0.99, top=0.84, bottom=0.145, wspace=0.23)
    p3 = charts_dir / "chart_m3_eda_combined.png"
    fig.savefig(p3)
    plt.close(fig)
    paths["features"] = p3

    # 3. Khối công thức toán chuẩn STIX (MRR@5 và Recall@k kèm quy ước Q&A M3 và chú giải viết tắt)
    fig = plt.figure(figsize=(7.62, 0.90))
    axf = fig.add_axes([0, 0, 1, 1])
    axf.set_xlim(0, 7.62)
    axf.set_ylim(0, 0.90)
    axf.axis("off")
    axf.add_patch(FancyBboxPatch((0.0, 0.01), 7.62, 0.88, boxstyle="square,pad=0.0", facecolor="#F8FAFC", edgecolor="none", zorder=1))
    axf.plot([0.0, 7.62], [0.885, 0.885], color="#CBD5E1", lw=0.9, zorder=2)
    axf.plot([0.0, 7.62], [0.015, 0.015], color="#CBD5E1", lw=0.9, zorder=2)
    axf.plot([0.03, 0.03], [0.015, 0.885], color="#003F88", lw=3.8, zorder=3)
    axf.text(
        0.18, 0.65,
        r"$\mathrm{MRR@5} = \frac{1}{|Q|}\sum_{i=1}^{|Q|}\frac{\mathbf{1}(\mathrm{rank}_i \leq 5)}{\mathrm{rank}_i}$"
        + "          "
        + r"$\mathrm{Recall@}k = \frac{1}{|Q|}\sum_{i=1}^{|Q|}\mathbf{1}(\mathrm{rank}_i \leq k)$",
        va="center", ha="left", fontsize=9.6, color="#002855", zorder=4,
    )
    test_pos_q = best_test["n_positive_entries"]
    test_tot_q = best_test["n_entries"]
    test_all_mrr_math = fmt_dec_vi(best_test["mrr_at_5_all_rows"], 4).replace(",", "{,}")
    man_pos_q = fmt_int_vi(lbl["manual_positive_entries"])
    man_tot_q = fmt_int_vi(lbl["manual_entries"])
    axf.text(
        0.18, 0.33,
        rf"Quy ước Q&A M3: $|Q|$ chỉ tính cặp có đích arXiv (kiểm thử 10 bài: ${test_pos_q}/{test_tot_q}$; kiểm định chéo 5 phần: ${man_pos_q}/{man_tot_q}$; chia ${test_tot_q}$ dòng $= {test_all_mrr_math}$).",
        va="center", ha="left", fontsize=7.15, color="#4A5568", zorder=4,
    )
    axf.text(
        0.18, 0.13,
        "Quy ước viết tắt: TC: thủ công; TĐ: tự động; KĐC: kiểm định chéo; KTC: khoảng tin cậy; S0: gốc; S2: rút gọn .bbl; S3: ẩn tiêu đề.",
        va="center", ha="left", fontsize=7.25, fontweight="bold", color="#003F88", zorder=4,
    )
    p_form = charts_dir / "chart_m3_formula_strip.png"
    fig.savefig(p_form)
    plt.close(fig)
    paths["formula"] = p_form

    # 4. Hình 4: Biểu đồ Dot + Khoảng tin cậy (a) Test cố định 10 bài vs (b) 5-Fold Manual CV 25 bài (S0/S2/S3)
    models_order = ["heuristic_baseline", "logistic_regression", "random_forest", "lightgbm_ranker"]
    labels = [MODEL_LABELS[m] for m in models_order]
    fig, (ax1, ax2) = plt.subplots(
        1, 2, figsize=(7.62, 2.72), sharey=True,
        gridspec_kw={"width_ratios": [1.0, 1.48], "wspace": 0.12},
    )
    y = np.arange(len(models_order))

    # Panel (a): Dot + 95% Cluster Bootstrap CI trên Test 10 bài (5M + 5A)
    test_full_vals = [m3_summary["models"][m]["test"]["mrr_at_5"] for m in models_order]
    test_ci_lo = [max(0.0, v - m3_summary["models"][m]["test"]["mrr_at_5_ci95"]["ci95_low"]) for m, v in zip(models_order, test_full_vals)]
    test_ci_hi = [max(0.0, m3_summary["models"][m]["test"]["mrr_at_5_ci95"]["ci95_high"] - v) for m, v in zip(models_order, test_full_vals)]
    p1_cols = ["#64748B", "#2B6CB0", "#475569", ACCENT_TEAL_HEX]
    for yi, (m_name, v, lo_e, hi_e, col) in enumerate(zip(models_order, test_full_vals, test_ci_lo, test_ci_hi, p1_cols)):
        ax1.plot([0.85, 1.015], [yi, yi], color="#E2E8F0", lw=1.0, zorder=1)
        ax1.errorbar(
            v, yi, xerr=[[lo_e], [hi_e]],
            fmt="o", markersize=6.4 if m_name == best_model_name else 5.5,
            color=col, ecolor=col, elinewidth=1.45, capsize=3.0, capthick=1.1, zorder=4,
        )
        is_lgb = m_name == best_model_name
        # Nhãn giá trị đặt ngay dưới/trên điểm để không đè vạch sai số [ci95_low, ci95_high]
        ax1.text(
            v, yi - 0.24 if m_name != "logistic_regression" else yi + 0.27,
            fmt_dec_vi(v, 4),
            va="center", ha="center", fontsize=7.25,
            fontweight="bold" if is_lgb else "normal",
            color=ACCENT_TEAL_HEX if is_lgb else "#1A202C",
            zorder=5,
        )
    ax1.set_yticks(y)
    ax1.set_yticklabels(labels, fontsize=7.9, color="#1A202C")
    ax1.invert_yaxis()
    ax1.set_ylim(len(models_order) - 0.35, -0.58)
    ax1.set_xlim(0.86, 1.022)
    ax1.set_xticks([0.88, 0.92, 0.96, 1.00])
    ax1.xaxis.set_major_formatter(FuncFormatter(lambda v, _: fmt_dec_vi(v, 2)))
    ax1.tick_params(axis="x", labelsize=7.5, colors="#4A5568")
    ax1.set_xlabel(rf"$\mathrm{{MRR@5}}$ và KTC 95% ($|Q| = {test_pos_q}$)", fontsize=7.6, color="#4A5568")
    ax1.set_title(
        rf"(a) Kiểm thử 10 bài (5TC+5TĐ, $|Q| = {test_pos_q}$)",
        fontsize=8.0, fontweight="bold", color="#003F88", pad=16,
    )
    ax1.grid(axis="x", linestyle=":", alpha=0.55, color="#CBD5E1", zorder=0)
    ax1.set_axisbelow(True)
    ax1.legend(
        handles=[Line2D([0], [0], color="#2B6CB0", marker="o", markersize=5.2, lw=1.3, label="Điểm và KTC 95% (Bootstrap)")],
        frameon=False, fontsize=6.8, loc="upper center", bbox_to_anchor=(0.48, 1.135), handlelength=1.6,
    )

    # Panel (b): Dot plot nối dải S3 -> S2 -> S0 kèm CI 95% (S3) trên 5-Fold Manual CV
    cv_all = feature_eda["manual_5fold_cv"]
    cv_s0_vals = [cv_all["S0_clean"]["models"][m]["mrr_at_5_mean"] for m in models_order]
    cv_s2_vals = [cv_all["S2_noisy_bbl_title"]["models"][m]["mrr_at_5_mean"] for m in models_order]
    cv_s3_vals = [cv_all["S3_missing_title_rescue"]["models"][m]["mrr_at_5_mean"] for m in models_order]
    cv_s3_ci_lo = [max(0.0, v - cv_all["S3_missing_title_rescue"]["models"][m]["mrr_at_5_ci95"]["ci95_low"]) for m, v in zip(models_order, cv_s3_vals)]
    cv_s3_ci_hi = [max(0.0, cv_all["S3_missing_title_rescue"]["models"][m]["mrr_at_5_ci95"]["ci95_high"] - v) for m, v in zip(models_order, cv_s3_vals)]

    for yi, (m_name, v0, v2, v3, lo3, hi3) in enumerate(zip(models_order, cv_s0_vals, cv_s2_vals, cv_s3_vals, cv_s3_ci_lo, cv_s3_ci_hi)):
        ax2.plot([min(v0, v2, v3), max(v0, v2, v3)], [yi, yi], color="#CBD5E1", lw=1.6, zorder=1)
        ax2.errorbar(
            v3, yi, xerr=[[lo3], [hi3]],
            fmt="D", markersize=5.5,
            color=ACCENT_TEAL_HEX if m_name == best_model_name else "#64748B",
            ecolor=ACCENT_TEAL_HEX if m_name == best_model_name else "#94A3B8",
            elinewidth=1.1, capsize=2.5, capthick=0.95, zorder=3,
        )
        ax2.scatter([v2], [yi], marker="s", s=30, color="#2B6CB0", zorder=4)
        ax2.scatter([v0], [yi], marker="o", s=34, color="#003F88", zorder=5)
        is_lgb = m_name == best_model_name
        ax2.text(
            v3, yi + 0.28, fmt_dec_vi(v3, 4),
            va="center", ha="center", fontsize=6.7,
            fontweight="bold" if is_lgb else "normal",
            color=ACCENT_TEAL_HEX if is_lgb else "#475569",
        )
        ax2.text(
            v0, yi - 0.25, fmt_dec_vi(v0, 4),
            va="center", ha="center", fontsize=6.7,
            color="#003F88",
        )

    ax2.tick_params(axis="y", left=False)
    ax2.set_xlim(0.845, 1.022)
    ax2.set_xticks([0.86, 0.90, 0.94, 0.98, 1.00])
    ax2.xaxis.set_major_formatter(FuncFormatter(lambda v, _: fmt_dec_vi(v, 2)))
    ax2.tick_params(axis="x", labelsize=7.5, colors="#4A5568")
    ax2.set_xlabel(rf"$\mathrm{{MRR@5}}$ ($|Q| = {man_pos_q}$, kèm KTC 95% cho S3)", fontsize=7.6, color="#4A5568")
    ax2.set_title(
        rf"(b) Kiểm định chéo 5 phần trên {lbl['manual_papers']} bài ($|Q| = {man_pos_q}$)",
        fontsize=8.0, fontweight="bold", color="#003F88", pad=16,
    )
    ax2.grid(axis="x", linestyle=":", alpha=0.55, color="#CBD5E1", zorder=0)
    ax2.set_axisbelow(True)

    cv_leg = [
        Line2D([0], [0], marker="o", linestyle="none", markersize=5.2, color="#003F88", label="S0 gốc"),
        Line2D([0], [0], marker="s", linestyle="none", markersize=5.0, color="#2B6CB0", label="S2 rút gọn .bbl"),
        Line2D([0], [0], marker="D", markersize=4.8, color="#64748B", lw=1.0, label="S3 khác (KTC)"),
        Line2D([0], [0], marker="D", markersize=5.0, color=ACCENT_TEAL_HEX, lw=1.1, label="S3 LightGBM"),
    ]
    ax2.legend(
        handles=cv_leg, frameon=False, fontsize=6.5, ncol=4,
        loc="upper center", bbox_to_anchor=(0.48, 1.135),
        columnspacing=0.75, handletextpad=0.28,
    )
    fig.subplots_adjust(left=0.135, right=0.985, top=0.79, bottom=0.165, wspace=0.12)
    p2 = charts_dir / "chart_m3_models.png"
    fig.savefig(p2)
    plt.close(fig)
    paths["models"] = p2

    # 5. Hình 5: Ablation 5-Fold Manual CV (Dot + Bootstrap CI 95%, không bóp trục cột)
    fig, ax = plt.subplots(figsize=(7.62, 2.26))
    cv_s3 = feature_eda["manual_5fold_cv"]["S3_missing_title_rescue"]
    cats_abl = [
        "Cơ sở\nquy tắc",
        "A1: Siêu dữ liệu\n(17 biến)",
        "A2: + Tương đối\n(21 biến)",
        "A3: + Ngữ cảnh M2\n(25 biến)",
    ]
    abl_nodes = [
        cv_s3["models"]["heuristic_baseline"],
        cv_s3["ablation"]["A1_base_metadata"],
        cv_s3["ablation"]["A2_plus_pool_relative"],
        cv_s3["ablation"]["A3_full_with_m2_hierarchy"],
    ]
    mrr_vals = [n["mrr_at_5_mean"] for n in abl_nodes]
    mrr_ci_lo = [max(0.0, n["mrr_at_5_mean"] - n["mrr_at_5_ci95"]["ci95_low"]) for n in abl_nodes]
    mrr_ci_hi = [max(0.0, n["mrr_at_5_ci95"]["ci95_high"] - n["mrr_at_5_mean"]) for n in abl_nodes]
    r1_vals = [n["recall_at_1_mean"] for n in abl_nodes]

    x_abl = np.arange(len(cats_abl))
    dx = 0.13
    ax.plot(x_abl - dx, mrr_vals, color="#003F88", lw=1.25, linestyle="-", alpha=0.55, zorder=2)
    ax.plot(x_abl + dx, r1_vals, color="#64748B", lw=1.15, linestyle="--", alpha=0.55, zorder=2)
    for xi, (mv, mlo, mhi, r1v) in enumerate(zip(mrr_vals, mrr_ci_lo, mrr_ci_hi, r1_vals)):
        is_best = xi == len(cats_abl) - 1
        col_m = ACCENT_TEAL_HEX if is_best else "#003F88"
        ax.errorbar(
            xi - dx, mv, yerr=[[mlo], [mhi]],
            fmt="o", markersize=6.4 if is_best else 5.6,
            color=col_m, ecolor=col_m, elinewidth=1.45, capsize=3.2, capthick=1.05, zorder=4,
        )
        ax.scatter([xi + dx], [r1v], marker="s", s=34, color="#64748B", zorder=4)
        ax.text(
            xi - dx, mv + max(0.007, mhi + 0.005), fmt_dec_vi(mv, 4),
            ha="center", va="bottom", fontsize=7.25,
            fontweight="bold" if is_best else "normal",
            color=col_m,
            bbox=dict(facecolor="white", edgecolor="none", pad=0.5, alpha=0.85),
            zorder=5,
        )
        ax.text(
            xi + dx, r1v - 0.008, fmt_dec_vi(r1v, 4),
            ha="center", va="top", fontsize=7.15, color="#475569",
            bbox=dict(facecolor="white", edgecolor="none", pad=0.5, alpha=0.88),
            zorder=5,
        )

    ax.set_xticks(x_abl)
    ax.set_xticklabels(cats_abl, fontsize=8.2, color="#1A202C")
    min_cv = min([n["mrr_at_5_ci95"]["ci95_low"] for n in abl_nodes] + r1_vals)
    y_lo5 = max(0.0, math.floor((min_cv - 0.045) * 20.0) / 20.0)
    y_lo5 = min(y_lo5, 0.80)
    ax.set_xlim(-0.48, len(cats_abl) - 0.52)
    ax.set_ylim(y_lo5, 1.032)
    ticks5 = [round(y_lo5 + 0.05 * k, 2) for k in range(int(round((1.00 - y_lo5) / 0.05)) + 1)]
    ax.set_yticks(ticks5)
    ax.yaxis.set_major_formatter(FuncFormatter(lambda v, _: fmt_dec_vi(v, 2)))
    ax.tick_params(axis="y", labelsize=7.9, colors="#4A5568")
    ax.set_ylabel("Điểm KĐC 5 phần (trục phóng đại điểm)", fontsize=7.6, color="#4A5568")
    ax.grid(axis="y", linestyle=":", alpha=0.55, color="#CBD5E1", zorder=1)
    ax.set_axisbelow(True)

    abl_leg = [
        Line2D([0], [0], marker="o", markersize=5.2, color="#003F88", lw=1.2, label=rf"$\mathrm{{MRR@5}}$ và KTC 95% ($|Q| = {man_pos_q}$)"),
        Line2D([0], [0], marker="o", markersize=5.6, color=ACCENT_TEAL_HEX, lw=1.2, label="A3 (+4 ngữ cảnh M2)"),
        Line2D([0], [0], marker="s", markersize=5.0, color="#64748B", lw=1.1, linestyle="--", label=rf"$\mathrm{{Recall@1}}$ (${man_pos_q}$ cặp khớp)"),
    ]
    fig.legend(handles=abl_leg, frameon=False, fontsize=7.4, ncol=3, loc="upper center", bbox_to_anchor=(0.53, 0.98), columnspacing=0.95, handletextpad=0.35)
    fig.subplots_adjust(left=0.11, right=0.985, top=0.84, bottom=0.195)
    p4 = charts_dir / "chart_m3_ablation.png"
    fig.savefig(p4)
    plt.close(fig)
    paths["ablation"] = p4

    return paths


# ==================== HELPER BỐ CỤC, CHỮ ĐẸP & MONOSPACE NỘI TUYẾN ====================

def _lock_tf(tf, left: float = 0.04, right: float = 0.04, top: float = 0.02, bottom: float = 0.02, anchor=MSO_ANCHOR.TOP):
    tf.word_wrap = True
    tf.auto_size = MSO_AUTO_SIZE.NONE
    tf.margin_left = Inches(left)
    tf.margin_right = Inches(right)
    tf.margin_top = Inches(top)
    tf.margin_bottom = Inches(bottom)
    tf.vertical_anchor = anchor
    return tf


def _set_booktabs_cell_borders(cell, top_hex: str | None = None, bottom_hex: str | None = None, top_pt: float = 0.75, bottom_pt: float = 0.6) -> None:
    """Thiết lập đường kẻ ngang kiểu booktabs học thuật trên ô bảng PowerPoint."""
    tcPr = cell._tc.get_or_add_tcPr()
    for tag in ("a:lnL", "a:lnR", "a:lnT", "a:lnB", "a:lnTlToBr", "a:lnBlToTr"):
        existing = tcPr.find(f"{{{tcPr.nsmap['a']}}}{tag.split(':')[1]}")
        if existing is not None:
            tcPr.remove(existing)

    def _make_ln(tag: str, color_hex: str | None, width_pt: float):
        ln = OxmlElement(tag)
        ln.set("w", str(int(round(width_pt * 12700))))
        if color_hex is None:
            ln.append(OxmlElement("a:noFill"))
        else:
            sf = OxmlElement("a:solidFill")
            clr = OxmlElement("a:srgbClr")
            clr.set("val", color_hex)
            sf.append(clr)
            ln.append(sf)
        tcPr.append(ln)

    _make_ln("a:lnL", None, 0.5)
    _make_ln("a:lnR", None, 0.5)
    _make_ln("a:lnT", top_hex, top_pt)
    _make_ln("a:lnB", bottom_hex, bottom_pt)


def _add_rect(slide, x: float, y: float, w: float, h: float, fill: RGBColor | None, line: RGBColor | None = None, line_pt: float = 0.85):
    shp = slide.shapes.add_shape(MSO_SHAPE.RECTANGLE, Inches(x), Inches(y), Inches(w), Inches(h))
    if fill is not None:
        shp.fill.solid()
        shp.fill.fore_color.rgb = fill
    else:
        shp.fill.background()
    if line is not None:
        shp.line.color.rgb = line
        shp.line.width = Pt(line_pt)
    else:
        shp.line.fill.background()
    return shp


def _add_academic_section(slide, x: float, y: float, w: float, title: str):
    """Thanh tiêu đề mục chuẩn hội nghị Việt Nam: thanh #003F88 cao 0.40 in, chữ Segoe UI Bold 12.0 pt."""
    hdr = _add_rect(slide, x, y, w, 0.40, HCMUS_BLUE, line=None)
    tf = _lock_tf(hdr.text_frame, left=0.14, right=0.10, top=0.02, bottom=0.02, anchor=MSO_ANCHOR.MIDDLE)
    p = tf.paragraphs[0]
    p.text = title
    p.font.name = FONT_NAME
    p.font.size = Pt(12.0)
    p.font.bold = True
    p.font.color.rgb = WHITE
    return hdr


def _add_caption(slide, x: float, y: float, w: float, h: float, label: str, desc: str, align=PP_ALIGN.CENTER):
    """Chú thích Hình/Bảng chuẩn học thuật: nhãn 'Hình X:' / 'Bảng X:' in đậm #003F88, mô tả in nghiêng #4A5568."""
    tb = slide.shapes.add_textbox(Inches(x), Inches(y), Inches(w), Inches(h))
    tf = _lock_tf(tb.text_frame, left=0.02, right=0.02, top=0.00, bottom=0.00, anchor=MSO_ANCHOR.MIDDLE)
    p = tf.paragraphs[0]
    p.alignment = align
    r1 = p.add_run()
    r1.text = f"{label} "
    r1.font.name = FONT_NAME
    r1.font.size = Pt(9.0)
    r1.font.bold = True
    r1.font.italic = False
    r1.font.color.rgb = HCMUS_BLUE

    r2 = p.add_run()
    r2.text = desc
    r2.font.name = FONT_NAME
    r2.font.size = Pt(9.0)
    r2.font.bold = False
    r2.font.italic = True
    r2.font.color.rgb = TEXT_MUTED
    return tb


def _add_rich_list(
    slide,
    x: float,
    y: float,
    w: float,
    h: float,
    items: list[tuple[str, str]],
    font_size: float = 10.0,
    space_after: float = 4.0,
    line_spacing: float = 1.17,
):
    """Danh sách gạch đầu dòng học thuật, tự động định dạng các đoạn nằm trong `backtick` bằng Consolas monospace."""
    tb = slide.shapes.add_textbox(Inches(x), Inches(y), Inches(w), Inches(h))
    tf = _lock_tf(tb.text_frame, left=0.03, right=0.03, top=0.01, bottom=0.01, anchor=MSO_ANCHOR.TOP)
    for idx, (lead, body) in enumerate(items):
        p = tf.paragraphs[0] if idx == 0 else tf.add_paragraph()
        p.alignment = PP_ALIGN.LEFT
        p.space_after = Pt(space_after if idx < len(items) - 1 else 0.0)
        p.line_spacing = line_spacing

        r_lead = p.add_run()
        r_lead.text = f"- {lead}: " if lead else "- "
        r_lead.font.name = FONT_NAME
        r_lead.font.size = Pt(font_size)
        r_lead.font.bold = True
        r_lead.font.color.rgb = TEXT_MAIN

        for seg in re.split(r"(`[^`]+`)", body):
            if not seg:
                continue
            r = p.add_run()
            if seg.startswith("`") and seg.endswith("`") and len(seg) >= 2:
                r.text = seg[1:-1]
                r.font.name = FONT_MONO
                r.font.size = Pt(max(8.0, font_size - 0.55))
                r.font.bold = False
                r.font.color.rgb = CODE_BLUE
            else:
                r.text = seg
                r.font.name = FONT_NAME
                r.font.size = Pt(font_size)
                r.font.bold = False
                r.font.color.rgb = TEXT_MAIN
    return tb


def _add_logo_fit(slide, img_path: Path, x_center: float, y_center: float, max_w: float, max_h: float) -> None:
    """Chèn logo giữ đúng tỷ lệ gốc theo hộp giới hạn (tuyệt đối không làm méo ảnh)."""
    with Image.open(img_path) as im:
        iw, ih = im.size
    ratio = min(max_w / iw, max_h / ih)
    w_in = iw * ratio
    h_in = ih * ratio
    left_in = x_center - w_in / 2.0
    top_in = y_center - h_in / 2.0
    slide.shapes.add_picture(str(img_path), Inches(left_in), Inches(top_in), width=Inches(w_in), height=Inches(h_in))


# ==================== KIỂM ĐỊNH HÌNH HỌC & TRÀN CHỮ (LATO + MONO CHÍNH XÁC) ====================

def _pil_font_for(fname: str, pt: float, bold: bool, italic: bool, dpi: int) -> ImageFont.FreeTypeFont:
    px = max(8, int(round(pt * dpi / 72.0)))
    if any(k in fname.lower() for k in ("consolas", "mono", "courier")):
        return ImageFont.truetype(MONO_BOLD if bold else MONO_REG, px)
    if bold and italic:
        return ImageFont.truetype(LATO_BOLD_ITALIC, px)
    if bold:
        return ImageFont.truetype(LATO_BOLD, px)
    if italic:
        return ImageFont.truetype(LATO_ITALIC, px)
    return ImageFont.truetype(LATO_REG, px)


def _measure_paragraph_lines(p, max_w_px: float, dpi: int) -> tuple[int, float]:
    p_pt = p.font.size.pt if p.font.size else 10.0
    p_bold = bool(p.font.bold)
    p_italic = bool(p.font.italic)
    p_fname = p.font.name or FONT_NAME
    runs = p.runs if p.runs else [p]

    lines, cur_w, max_pt = 1, 0.0, p_pt
    for r in runs:
        txt = r.text or ""
        if not txt:
            continue
        r_pt = r.font.size.pt if (r.font and r.font.size) else p_pt
        max_pt = max(max_pt, r_pt)
        r_bold = bool(r.font.bold) if (r.font and r.font.bold is not None) else p_bold
        r_italic = bool(r.font.italic) if (r.font and r.font.italic is not None) else p_italic
        r_fname = (r.font.name if (r.font and r.font.name) else p_fname) or FONT_NAME
        fnt = _pil_font_for(r_fname, r_pt, r_bold, r_italic, dpi)

        for seg_idx, sub in enumerate(txt.split("\n")):
            if seg_idx > 0:
                lines += 1
                cur_w = 0.0
            tokens = re.findall(r"\S+| +", sub)
            for tok in tokens:
                tw = fnt.getlength(tok)
                if cur_w > 0.0 and not tok.isspace() and (cur_w + tw > max_w_px):
                    lines += 1
                    cur_w = tw
                elif cur_w == 0.0 and tok.isspace():
                    continue
                else:
                    cur_w += tw
    return lines, max_pt


def _verify_geometry(
    prs: Presentation,
    section_bounds: list[tuple[str, float, float, float, float]],
    headers: list[Any],
    logo_paths: dict[str, Path],
) -> dict[str, Any]:
    for fname, lp in logo_paths.items():
        assert lp.is_file(), f"Missing logo file: {fname} -> {lp}"

    assert len(prs.slides) == 1
    w_mm = (prs.slide_width / 914400.0) * 25.4
    h_mm = (prs.slide_height / 914400.0) * 25.4
    assert abs(w_mm - 420.0) < 0.5 and abs(h_mm - 594.0) < 0.5

    for i in range(len(section_bounds)):
        n1, x1a, y1a, x1b, y1b = section_bounds[i]
        assert x1a >= 0.40 and y1a >= 2.55 and x1b <= A2_WIDTH_IN - 0.40 and y1b <= 21.25, f"Out of body bounds: {n1}"
        for j in range(i + 1, len(section_bounds)):
            n2, x2a, y2a, x2b, y2b = section_bounds[j]
            assert not (x1a < x2b and x2a < x1b and y1a < y2b and y2a < y1b), f"Overlap {n1} vs {n2}"

    dpi = 720
    for hdr in headers:
        tf = hdr.text_frame
        aw = ((hdr.width - tf.margin_left - tf.margin_right) / 914400.0) * dpi
        n_lines, _ = _measure_paragraph_lines(tf.paragraphs[0], aw, dpi)
        assert n_lines == 1, f"Header wrapped: {tf.paragraphs[0].text}"

    worst = 0.0
    for shp in prs.slides[0].shapes:
        if getattr(shp, "has_text_frame", False) and shp.text_frame.text.strip():
            tf = shp.text_frame
            aw_px = ((shp.width - tf.margin_left - tf.margin_right) / 914400.0) * dpi
            ah_in = (shp.height - tf.margin_top - tf.margin_bottom) / 914400.0
            th = 0.0
            for p in tf.paragraphs:
                ft = "".join(r.text for r in p.runs) if p.runs else p.text
                if not ft:
                    continue
                n_lines, max_pt = _measure_paragraph_lines(p, aw_px, dpi)
                ls = float(p.line_spacing) if isinstance(p.line_spacing, (int, float)) else 1.18
                sa = (p.space_after.pt / 72.0) if p.space_after else 0.0
                sb = (p.space_before.pt / 72.0) if p.space_before else 0.0
                th += n_lines * (max_pt / 72.0) * ls * 1.04 + sa + sb
            ratio = th / max(ah_in, 0.01)
            worst = max(worst, ratio)
            assert ratio <= 0.94, f"Textbox overflow ({ratio:.2%}): {tf.text[:60]!r}"
    return {
        "width_mm": round(w_mm, 2),
        "height_mm": round(h_mm, 2),
        "max_text_ratio": round(worst, 4),
        "logos_embedded": len(logo_paths),
    }


# ==================== DỰNG POSTER HỘI NGHỊ KHOA HỌC A2 ====================

def _assert_poster_data_consistency(
    m3_workspace: Path,
    m3_summary: dict[str, Any],
    hf_manifest: dict[str, Any],
) -> None:
    """Xác minh tự động tính nhất quán số dòng giữa Parquet predictions, summary M3 và HF manifest."""
    pred_parquet = m3_workspace / "predictions" / "predictions-00000.parquet"
    if not pred_parquet.is_file():
        raise FileNotFoundError(f"Thiếu tệp predictions Parquet: {pred_parquet}")
    parquet_rows = pq.ParquetFile(pred_parquet).metadata.num_rows
    summary_rows = int(m3_summary.get("predictions_rows", m3_summary["labeling"]["total_labeled_entries"]))
    lbl_rows = int(m3_summary["labeling"]["total_labeled_entries"])
    manifest_rows = int(hf_manifest["tables"]["predictions"]["rows"])
    if len({parquet_rows, summary_rows, lbl_rows, manifest_rows}) != 1:
        raise ValueError(
            "Không đồng nhất số dòng bảng predictions giữa Parquet "
            f"({parquet_rows}), m3_results_summary ({summary_rows}/{lbl_rows}) và hf_staging_manifest ({manifest_rows})."
        )
    member_manifest = Path("build/hf_member_datasets/member_split_manifest.json")
    if member_manifest.is_file():
        mm = json.loads(member_manifest.read_text(encoding="utf-8"))
        mem_pred_rows = sum(int(v["tables"]["predictions"]["rows"]) for v in mm.get("members", {}).values())
        if mem_pred_rows and mem_pred_rows != parquet_rows:
            raise ValueError(
                f"Tổng dòng predictions 5 gói thành viên ({mem_pred_rows}) khác bảng chính ({parquet_rows})."
            )


def build_poster(
    *,
    m2_summary_path: Path,
    m3_workspace: Path,
    output_pptx: Path,
    logos_dir: Path = Path("assets/logos"),
    book_summary_path: Path = Path("build/m2_book_staging/report_summary.json"),
) -> dict[str, Any]:
    logo_paths = {fname: logos_dir / fname for fname in REQUIRED_LOGO_FILES}
    for fname, lp in logo_paths.items():
        if not lp.is_file():
            raise FileNotFoundError(f"Thiếu tệp logo bắt buộc: {lp}")

    m2_summary = json.loads(m2_summary_path.read_text(encoding="utf-8"))
    m3_summary = json.loads((m3_workspace / "m3_results_summary.json").read_text(encoding="utf-8"))
    hf_manifest = json.loads((m3_workspace / "hf_staging_manifest.json").read_text(encoding="utf-8"))
    _assert_poster_data_consistency(m3_workspace, m3_summary, hf_manifest)
    feature_eda = json.loads((m3_workspace / "m3_feature_eda.json").read_text(encoding="utf-8"))
    err_path = m3_workspace / "m3_error_analysis.json"
    err_analysis = json.loads(err_path.read_text(encoding="utf-8")) if err_path.is_file() else {"test_positive_not_rank1": 0}
    book_summary = json.loads(book_summary_path.read_text(encoding="utf-8")) if book_summary_path.is_file() else {}

    charts_dir = output_pptx.parent / "charts"
    charts = render_charts(m2_summary, m3_summary, charts_dir, feature_eda=feature_eda)

    qr_specs = [
        ("Mã nguồn", ["github.com/", "NguyenQuocDat06-AI/", "arxiv-harvester"], "https://github.com/NguyenQuocDat06-AI/arxiv-harvester", charts_dir / "qr_github.png", "github_logo.png"),
        ("Jupyter Book", ["nguyenquocdat06-ai.", "github.io/", "arxiv-harvester-book"], "https://nguyenquocdat06-ai.github.io/arxiv-harvester-book/", charts_dir / "qr_book.png", "jupyter_logo.png"),
        ("Hugging Face", ["huggingface.co/datasets/", "nquocdat06/", "arxiv-harvester-data"], "https://huggingface.co/datasets/nquocdat06/arxiv-harvester-data", charts_dir / "qr_hf.png", "hf_logo.png"),
    ]
    for _, _, q_url, q_path, _ in qr_specs:
        render_verified_qr_png(q_url, q_path)

    prs = Presentation()
    prs.slide_width = Inches(A2_WIDTH_IN)
    prs.slide_height = Inches(A2_HEIGHT_IN)
    slide = prs.slides.add_slide(prs.slide_layouts[6])

    # Nền giấy trắng chuẩn hội nghị khoa học
    _add_rect(slide, 0.0, 0.0, A2_WIDTH_IN, A2_HEIGHT_IN, WHITE)

    # ===== HEADER HỘI NGHỊ KHOA HỌC VIỆT NAM (y = 0.00 -> 2.48 in) =====
    _add_rect(slide, 0.0, 0.0, A2_WIDTH_IN, 0.10, HCMUS_BLUE)

    # Logo Trường ĐH KHTN bên trái và Logo Khoa CNTT (FIT@HCMUS) bên phải (khoảng trắng >= 20%)
    _add_logo_fit(slide, logo_paths["hcmus_logo.png"], x_center=1.42, y_center=1.24, max_w=1.84, max_h=1.54)
    _add_logo_fit(slide, logo_paths["fit_hcmus_logo.png"], x_center=14.88, y_center=1.24, max_w=2.36, max_h=1.10)

    cx, cw_hdr = 2.50, 11.06
    tb_u1 = slide.shapes.add_textbox(Inches(cx), Inches(0.18), Inches(cw_hdr), Inches(0.23))
    _lock_tf(tb_u1.text_frame, left=0.02, right=0.02, top=0.0, bottom=0.0, anchor=MSO_ANCHOR.MIDDLE)
    p = tb_u1.text_frame.paragraphs[0]
    p.alignment = PP_ALIGN.CENTER
    p.text = "ĐẠI HỌC QUỐC GIA THÀNH PHỐ HỒ CHÍ MINH  |  TRƯỜNG ĐẠI HỌC KHOA HỌC TỰ NHIÊN"
    p.font.name = FONT_NAME
    p.font.size = Pt(10.3)
    p.font.bold = True
    p.font.color.rgb = HCMUS_BLUE

    tb_u2 = slide.shapes.add_textbox(Inches(cx), Inches(0.42), Inches(cw_hdr), Inches(0.22))
    _lock_tf(tb_u2.text_frame, left=0.02, right=0.02, top=0.0, bottom=0.0, anchor=MSO_ANCHOR.MIDDLE)
    p = tb_u2.text_frame.paragraphs[0]
    p.alignment = PP_ALIGN.CENTER
    p.text = "KHOA CÔNG NGHỆ THÔNG TIN  |  ĐỒ ÁN MÔN HỌC NHẬP MÔN KHOA HỌC DỮ LIỆU"
    p.font.name = FONT_NAME
    p.font.size = Pt(9.6)
    p.font.bold = True
    p.font.color.rgb = STEEL

    tb_title = slide.shapes.add_textbox(Inches(cx), Inches(0.67), Inches(cw_hdr), Inches(0.92))
    _lock_tf(tb_title.text_frame, left=0.04, right=0.04, top=0.01, bottom=0.01, anchor=MSO_ANCHOR.MIDDLE)
    p = tb_title.text_frame.paragraphs[0]
    p.alignment = PP_ALIGN.CENTER
    p.line_spacing = 1.13
    p.text = "Thu thập dữ liệu đa phiên bản, phân tích cấu trúc LaTeX và khớp trích dẫn BibTeX trên 25.000 bài báo arXiv"
    p.font.name = FONT_NAME
    p.font.size = Pt(22.4)
    p.font.bold = True
    p.font.color.rgb = TITLE_NAVY

    tb_auth = slide.shapes.add_textbox(Inches(cx), Inches(1.62), Inches(cw_hdr), Inches(0.46))
    _lock_tf(tb_auth.text_frame, left=0.02, right=0.02, top=0.0, bottom=0.0, anchor=MSO_ANCHOR.MIDDLE)
    for a_idx, auth_line in enumerate([
        "Nguyễn Quốc Đạt (24120282), Nguyễn Đình Tuấn (24120237), Trần Nguyên Tân (24120438),",
        "Dương Phan Minh Trí (24120470), Trịnh Vỹ Triết (24120474)",
    ]):
        pa = tb_auth.text_frame.paragraphs[0] if a_idx == 0 else tb_auth.text_frame.add_paragraph()
        pa.alignment = PP_ALIGN.CENTER
        pa.line_spacing = 1.14
        pa.text = auth_line
        pa.font.name = FONT_NAME
        pa.font.size = Pt(10.0)
        pa.font.bold = True
        pa.font.color.rgb = TEXT_MAIN

    tb_aff = slide.shapes.add_textbox(Inches(cx), Inches(2.10), Inches(cw_hdr), Inches(0.22))
    _lock_tf(tb_aff.text_frame, left=0.02, right=0.02, top=0.0, bottom=0.0, anchor=MSO_ANCHOR.MIDDLE)
    p2 = tb_aff.text_frame.paragraphs[0]
    p2.alignment = PP_ALIGN.CENTER
    p2.text = "Khoa Công nghệ Thông tin, Trường Đại học Khoa học Tự nhiên, ĐHQG-HCM (Chương trình Chuẩn)"
    p2.font.name = FONT_NAME
    p2.font.size = Pt(9.2)
    p2.font.italic = True
    p2.font.color.rgb = TEXT_MUTED

    _add_rect(slide, 0.45, 2.40, 15.635, 0.045, HCMUS_BLUE)
    _add_rect(slide, 0.45, 2.46, 15.635, 0.015, STEEL)

    # ===== THÂN BỐ CỤC 2 CỘT HỌC THUẬT (y = 2.64 -> 21.14 in) =====
    lx, rx, cw = 0.45, 8.465, 7.62
    section_bounds: list[tuple[str, float, float, float, float]] = []
    headers: list[Any] = []

    _add_rect(slide, 8.267, 2.64, 0.012, 18.50, BORDER)

    best_model = m3_summary["best_model"]
    best_test = m3_summary["models"][best_model]["test"]
    best_tm = m3_summary["models"][best_model]["test_manual"]
    best_ta = m3_summary["models"][best_model]["test_auto"]
    heur_test = m3_summary["models"]["heuristic_baseline"]["test"]
    lr_test = m3_summary["models"]["logistic_regression"]["test"]
    rf_test = m3_summary["models"]["random_forest"]["test"]
    s1_best = feature_eda["stress_test"]["S1_no_explicit_id"]["models"][best_model]["test"]
    s2_best = feature_eda["stress_test"]["S2_noisy_bbl_title"]["models"][best_model]["test"]
    s3_best = feature_eda["stress_test"]["S3_missing_title_rescue"]["models"][best_model]["test"]
    s3_heur = feature_eda["stress_test"]["S3_missing_title_rescue"]["models"]["heuristic_baseline"]["test"]
    s3_best_pos = s3_best["mrr_at_5"]
    s3_delta_pos = s3_best_pos - s3_heur["mrr_at_5"]
    cv_all_main = feature_eda["manual_5fold_cv"]
    cv_s0_lr = cv_all_main["S0_clean"]["models"]["logistic_regression"]["mrr_at_5_mean"]
    cv_s2_lr = cv_all_main["S2_noisy_bbl_title"]["models"]["logistic_regression"]["mrr_at_5_mean"]
    cv_s3_lr = cv_all_main["S3_missing_title_rescue"]["models"]["logistic_regression"]["mrr_at_5_mean"]
    cv_s0_lgb = cv_all_main["S0_clean"]["models"][best_model]["mrr_at_5_mean"]
    cv_s2_lgb = cv_all_main["S2_noisy_bbl_title"]["models"][best_model]["mrr_at_5_mean"]
    cv_s3_a3 = cv_all_main["S3_missing_title_rescue"]["ablation"]["A3_full_with_m2_hierarchy"]
    bm = m2_summary["benchmark_summary"]
    m1_ps = book_summary.get("m1", {}).get("performance_summary", {})
    sc = m2_summary["m2_status_counts"]
    dd = m2_summary["m2_deduplication"]
    lbl = m3_summary["labeling"]
    meda = feature_eda["metadata_and_year_lag_eda"]
    auc_by_name_main = {item["feature"]: item for item in feature_eda["feature_separation_auc"]}
    hier_auth_stat = auc_by_name_main["hier_context_author_hit"]
    hf_gb = hf_manifest["total_bytes"] / (1024 ** 3)
    total_hf_rows = sum(t["rows"] for t in hf_manifest["tables"].values())
    tex_verified = m2_summary["source_audit_summary"]["reasons"]["tex_verified"]
    parsed_pct = (sc["success"] + sc["partial"]) / tex_verified * 100.0
    elem_red = dd["elements"]["reduction_rate"] * 100.0
    bib_red = dd["bibtex"]["reduction_rate"] * 100.0

    # ==================== CỘT TRÁI ====================

    # --- Mục 1: Giới thiệu và đặt vấn đề (2.64 -> 4.48) ---
    headers.append(_add_academic_section(slide, lx, 2.64, cw, "1. GIỚI THIỆU VÀ ĐẶT VẤN ĐỀ"))
    section_bounds.append(("S1", lx, 2.64, lx + cw, 4.48))
    _add_rich_list(
        slide, lx, 3.09, cw, 1.38,
        [
            ("Bối cảnh bài toán", "Kho bài báo arXiv tăng trưởng nhanh kèm mã nguồn LaTeX đa phiên bản, nhưng cấu trúc tài liệu và liên kết trích dẫn BibTeX chưa được chuẩn hóa đồng nhất ở quy mô lớn."),
            ("Thách thức thực tế", f"Trên {fmt_int_vi(meda['n_entries_analyzed'])} mục BibTeX của {fmt_int_vi(feature_eda['n_papers_analyzed'])} bài khảo sát dữ liệu: {fmt_dec_vi(meda['missing_doi_pct'], 1)}% thiếu DOI, {fmt_dec_vi(meda['missing_url_pct'], 1)}% thiếu URL, {fmt_dec_vi(meda['missing_title_pct'], 1)}% khuyết tiêu đề; quy trình chạy trên Google Colab chỉ dùng CPU, không dùng LLM."),
            ("Mục tiêu nghiên cứu", "Xây dựng quy trình 3 mốc (M1 thu thập, M2 phân tích LaTeX, M3 khớp trích dẫn) trên 25.000 bài (từ 06/2024 đến 02/2025), xuất bản 6 bảng Parquet trên Hugging Face và đạt MRR@5 ≥ 0,99 trên tập truy vấn |Q|."),
        ],
        font_size=10.0,
        space_after=3.6,
        line_spacing=1.15,
    )

    # --- Mục 2: Phương pháp và kiến trúc hệ thống (4.58 -> 9.26) ---
    headers.append(_add_academic_section(slide, lx, 4.58, cw, "2. PHƯƠNG PHÁP VÀ KIẾN TRÚC HỆ THỐNG"))
    section_bounds.append(("S2", lx, 4.58, lx + cw, 9.26))
    slide.shapes.add_picture(str(charts["architecture"]), Inches(lx), Inches(5.03), width=Inches(cw), height=Inches(2.30))
    _add_caption(slide, lx, 7.35, cw, 0.22, "Hình 1:", "Kiến trúc 4 giai đoạn từ M1 đến M3 và cơ chế truy vết ngữ cảnh \\cite{} từ cây M2.")

    _add_rich_list(
        slide, lx, 7.62, cw, 1.62,
        [
            ("Thu thập đa nguồn (M1)", "Truy vấn lô `id_list` Atom XML (50 đến 100 mã) kết hợp OAI-PMH (`oaipmh.arxiv.org`), tách khóa nhịp ≥ 3s cho arXiv và Semantic Scholar; lọc ảnh trong tệp nén tar, chỉ giữ `.tex`, `.bib`, `.bbl`."),
            ("Phân tích cấu trúc (M2)", "Tìm tệp gốc `\\documentclass`, mở rộng `\\input`/`\\include`, dựng cây 13 loại nút cấu trúc `(document, section, sentence, block_formula, figure...)`, chuẩn hóa công thức toán và đổi khóa `\\cite{}`."),
            ("Kiểm chuẩn ngoài bộ nhớ", "Đối soát khóa chính, khóa ngoại và tính phi chu trình (DAG) cho từng phiên bản bằng chỉ mục SQLite trên đĩa, giữ mức RAM trung bình 240,00 MiB (Python 3.13.18)."),
        ],
        font_size=9.85,
        space_after=3.4,
        line_spacing=1.14,
    )

    # --- Mục 3: Kết quả thu thập M1 và phân tích cấu trúc M2 (9.38 -> 15.02) ---
    headers.append(_add_academic_section(slide, lx, 9.38, cw, "3. KẾT QUẢ THU THẬP (M1) VÀ PHÂN TÍCH CẤU TRÚC (M2)"))
    section_bounds.append(("S3", lx, 9.38, lx + cw, 15.02))

    _add_caption(
        slide, lx, 9.81, cw, 0.22,
        "Bảng 1:",
        "Tổng hợp chỉ số thu thập, chất lượng cây cấu trúc và hiệu năng M1/M2 trên Google Colab chỉ dùng CPU.",
        align=PP_ALIGN.LEFT,
    )

    t1_shape = slide.shapes.add_table(6, 4, Inches(lx), Inches(10.05), Inches(cw), Inches(2.02))
    t1 = t1_shape.table
    for ci, cw_i in enumerate([0.66, 1.48, 1.62, 3.86]):
        t1.columns[ci].width = Inches(cw_i)
    for ri, rh_i in enumerate([0.30, 0.34, 0.35, 0.34, 0.34, 0.35]):
        t1.rows[ri].height = Inches(rh_i)

    m1_wall = float(m1_ps.get("all_5members_wall_sec", 208753.133))
    m1_avg_p = float(m1_ps.get("all_5members_avg_sec_per_paper", 8.3501))
    m1_avg_v = float(m1_ps.get("all_5members_avg_sec_per_version", 5.0304))
    m1_peak = float(m1_ps.get("peak_rss_mib", 1227.73))
    m1_mean_ram = float(m1_ps.get("weighted_avg_rss_mib", 686.54))
    m1_disk_gib = float(m1_ps.get("max_member_end_disk_bytes", 8113340534)) / (1024 ** 3)

    t1_headers = ["Mốc", "Hạng mục đo", "Kết quả", "Chi tiết kiểm toán dữ liệu và tài nguyên Colab CPU"]
    t1_rows = [
        ("M1", "Quy mô và lọc ảnh", "25.000 bài / -89,30%", f"41.498 bản (38.554 TeX, 2.764 PDF); {fmt_int_vi(m2_summary['course_references'])} cạnh arXiv (0 mồ côi)"),
        ("M1", "Hiệu năng Colab CPU", f"{fmt_int_vi(round(m1_wall))} s ({fmt_dec_vi(m1_avg_p, 2)} s/bài)", f"6 phiên ({fmt_dec_vi(m1_avg_v, 2)} s/bản); RAM đỉnh {fmt_dec_vi(m1_peak, 2)} MiB, trung bình {fmt_dec_vi(m1_mean_ram, 2)} MiB; Đĩa {fmt_dec_vi(m1_disk_gib, 2)} GiB"),
        ("M2", "Dựng cây cấu trúc", f"{fmt_dec_vi(parsed_pct, 2)}% nguồn TeX", f"{fmt_int_vi(sc['success'])} bản thành công (85,66%) và {fmt_int_vi(sc['partial'])} bản bán phần (13 loại nút)"),
        ("M2", "Khử trùng 2 tầng", f"-{fmt_dec_vi(elem_red, 2)}% / -{fmt_dec_vi(bib_red, 2)}%", "elements: 23,10M còn 15,01M dòng; bibtex: 1,83M còn 1,18M dòng"),
        ("M2", "Hiệu năng Colab CPU", f"{fmt_dec_vi(bm['total_profiler_sec'], 2)} s (0,75 s/bài)", f"5 phiên (chạy mới); RAM trung bình 240,00 MiB, đỉnh {fmt_dec_vi(bm['max_session_peak_rss_mib'], 2)} MiB"),
    ]
    for c_idx, h_txt in enumerate(t1_headers):
        cell = t1.cell(0, c_idx)
        cell.margin_left, cell.margin_right = Inches(0.05), Inches(0.05)
        cell.margin_top, cell.margin_bottom = Inches(0.02), Inches(0.02)
        cell.fill.solid()
        cell.fill.fore_color.rgb = TABLE_HDR
        cell.vertical_anchor = MSO_ANCHOR.MIDDLE
        _set_booktabs_cell_borders(cell, top_hex="003F88", bottom_hex="2B6CB0", top_pt=1.2, bottom_pt=0.85)
        p = cell.text_frame.paragraphs[0]
        p.alignment = PP_ALIGN.CENTER if c_idx == 0 else (PP_ALIGN.RIGHT if c_idx == 2 else PP_ALIGN.LEFT)
        p.text = h_txt
        p.font.name = FONT_NAME
        p.font.size = Pt(8.9)
        p.font.bold = True
        p.font.color.rgb = HCMUS_BLUE

    for r_idx, row_data in enumerate(t1_rows, start=1):
        bg = WHITE if r_idx % 2 == 1 else SUBTLE_BG
        is_last = r_idx == len(t1_rows)
        for c_idx, val in enumerate(row_data):
            cell = t1.cell(r_idx, c_idx)
            cell.margin_left, cell.margin_right = Inches(0.05), Inches(0.05)
            cell.margin_top, cell.margin_bottom = Inches(0.02), Inches(0.02)
            cell.fill.solid()
            cell.fill.fore_color.rgb = bg
            cell.vertical_anchor = MSO_ANCHOR.MIDDLE
            _set_booktabs_cell_borders(
                cell, top_hex=None, bottom_hex="003F88" if is_last else "E2E8F0",
                bottom_pt=1.2 if is_last else 0.55,
            )
            p = cell.text_frame.paragraphs[0]
            p.alignment = PP_ALIGN.CENTER if c_idx == 0 else (PP_ALIGN.RIGHT if c_idx == 2 else PP_ALIGN.LEFT)
            p.text = val
            p.font.name = FONT_NAME
            p.font.size = Pt(8.15 if c_idx == 3 else 8.35)
            p.font.bold = c_idx in (0, 2)
            p.font.color.rgb = HCMUS_BLUE if c_idx in (0, 2) else TEXT_MAIN

    slide.shapes.add_picture(str(charts["m1_m2"]), Inches(lx), Inches(12.14), width=Inches(cw), height=Inches(2.60))
    _add_caption(slide, lx, 14.78, cw, 0.22, "Hình 2:", "Phân bố trạng thái phân tích 41.498 phiên bản (a) và tỷ lệ khử trùng xuyên phiên bản (b).")

    # --- Mục 4: Bộ dữ liệu 6 bảng Parquet trên Hugging Face (15.14 -> 21.14) ---
    headers.append(_add_academic_section(slide, lx, 15.14, cw, "4. BỘ DỮ LIỆU 6 BẢNG PARQUET (HUGGING FACE)"))
    section_bounds.append(("S4", lx, 15.14, lx + cw, 21.14))

    _add_caption(
        slide, lx, 15.59, cw, 0.23,
        "Bảng 2:",
        f"Cấu trúc, quy mô ({fmt_int_vi(total_hf_rows)} dòng, {fmt_dec_vi(hf_gb, 2)} GiB) và khóa chính của 6 bảng Parquet.",
        align=PP_ALIGN.LEFT,
    )

    tbl_shape = slide.shapes.add_table(8, 5, Inches(lx), Inches(15.85), Inches(cw), Inches(3.72))
    tbl = tbl_shape.table
    for ci, cw_i in enumerate([1.00, 0.96, 0.92, 0.98, 3.76]):
        tbl.columns[ci].width = Inches(cw_i)
    for ri, rh_i in enumerate([0.38, 0.47, 0.47, 0.47, 0.47, 0.47, 0.47, 0.52]):
        tbl.rows[ri].height = Inches(rh_i)

    tbl_headers = ["Tên bảng", "Số dòng", "Phân mảnh", "Dung lượng", "Khóa chính và nội dung lưu trữ chính"]
    tbl_meta = [
        ("papers", "Khóa (arxiv_id); tiêu đề, tác giả, ngày nộp phiên bản, nơi công bố"),
        ("references", "Khóa (arxiv_id, ref_arxiv_id); siêu dữ liệu và mã Semantic Scholar"),
        ("elements", "Khóa (element_id); loại nút cấu trúc và nội dung câu, công thức, bảng"),
        ("hierarchy", "Khóa (arxiv_id, version, element_id, parent_id); cây theo phiên bản"),
        ("bibtex", "Khóa (arxiv_id, citation_key); mục trích dẫn hợp nhất .bib và .bbl"),
        ("predictions", "Khóa (arxiv_id, citation_key); phân vùng, nhãn thực, 5 ứng viên đầu"),
    ]
    for c_idx, h_txt in enumerate(tbl_headers):
        cell = tbl.cell(0, c_idx)
        cell.margin_left, cell.margin_right = Inches(0.05), Inches(0.05)
        cell.margin_top, cell.margin_bottom = Inches(0.02), Inches(0.02)
        cell.fill.solid()
        cell.fill.fore_color.rgb = TABLE_HDR
        cell.vertical_anchor = MSO_ANCHOR.MIDDLE
        _set_booktabs_cell_borders(cell, top_hex="003F88", bottom_hex="2B6CB0", top_pt=1.3, bottom_pt=0.9)
        p = cell.text_frame.paragraphs[0]
        p.alignment = PP_ALIGN.RIGHT if c_idx in (1, 3) else (PP_ALIGN.CENTER if c_idx == 2 else PP_ALIGN.LEFT)
        p.text = h_txt
        p.font.name = FONT_NAME
        p.font.size = Pt(9.0)
        p.font.bold = True
        p.font.color.rgb = HCMUS_BLUE

    for r_idx, (tname, desc) in enumerate(tbl_meta, start=1):
        tinfo = hf_manifest["tables"][tname]
        mib = tinfo["bytes"] / (1024 ** 2)
        row_vals = [tname, fmt_int_vi(tinfo["rows"]), str(tinfo["shards"]), f"{fmt_dec_vi(mib, 2)} MiB", desc]
        bg = WHITE if r_idx % 2 == 1 else SUBTLE_BG
        for c_idx, val in enumerate(row_vals):
            cell = tbl.cell(r_idx, c_idx)
            cell.margin_left, cell.margin_right = Inches(0.05), Inches(0.05)
            cell.margin_top, cell.margin_bottom = Inches(0.02), Inches(0.02)
            cell.fill.solid()
            cell.fill.fore_color.rgb = bg
            cell.vertical_anchor = MSO_ANCHOR.MIDDLE
            _set_booktabs_cell_borders(cell, top_hex=None, bottom_hex="E2E8F0", bottom_pt=0.55)
            p = cell.text_frame.paragraphs[0]
            p.alignment = PP_ALIGN.RIGHT if c_idx in (1, 3) else (PP_ALIGN.CENTER if c_idx == 2 else PP_ALIGN.LEFT)
            p.text = val
            p.font.name = FONT_MONO if c_idx == 0 else FONT_NAME
            p.font.size = Pt(8.5 if c_idx == 4 else (8.7 if c_idx == 0 else 8.9))
            p.font.bold = c_idx == 0
            p.font.color.rgb = HCMUS_BLUE if c_idx == 0 else TEXT_MAIN

    total_shards = sum(t["shards"] for t in hf_manifest["tables"].values())
    tot_vals = [
        "Tổng cộng",
        fmt_int_vi(total_hf_rows),
        str(total_shards),
        f"{fmt_dec_vi(hf_gb, 2)} GiB",
        "Parquet nén Snappy, cấu trúc phẳng (trình xem Hugging Face)",
    ]
    for c_idx, val in enumerate(tot_vals):
        cell = tbl.cell(7, c_idx)
        cell.margin_left, cell.margin_right = Inches(0.05), Inches(0.05)
        cell.margin_top, cell.margin_bottom = Inches(0.02), Inches(0.02)
        cell.fill.solid()
        cell.fill.fore_color.rgb = TOTAL_BG
        cell.vertical_anchor = MSO_ANCHOR.MIDDLE
        _set_booktabs_cell_borders(cell, top_hex="2B6CB0", bottom_hex="003F88", top_pt=0.9, bottom_pt=1.3)
        p = cell.text_frame.paragraphs[0]
        p.alignment = PP_ALIGN.RIGHT if c_idx in (1, 3) else (PP_ALIGN.CENTER if c_idx == 2 else PP_ALIGN.LEFT)
        p.text = val
        p.font.name = FONT_NAME
        p.font.size = Pt(8.5 if c_idx == 4 else 8.9)
        p.font.bold = True
        p.font.color.rgb = HCMUS_BLUE

    _add_rich_list(
        slide, lx, 19.67, cw, 1.44,
        [
            ("Đóng gói và kiểm chuẩn", "Hợp nhất 75.000 tệp M2 (3,89 GiB) thành 35 phân mảnh (3,84 GiB), ghép thêm 3 phân mảnh M1/M3 thành 38 phân mảnh Parquet nén Snappy (3,92 GiB); kiểm định khóa ngoại và đồ thị DAG đạt 0 lỗi `(structural_valid = True)`."),
            ("Phân tách theo thành viên", "Tách 5 gói dữ liệu cá nhân độc lập (5.000 bài/thành viên) giữ nguyên đầy đủ 6 bảng và phần tập nhãn phục vụ nộp bài riêng trên Hugging Face theo Q&A M3."),
        ],
        font_size=9.95,
        space_after=4.4,
        line_spacing=1.18,
    )

    # ==================== CỘT PHẢI ====================

    # --- Mục 5: Khớp trích dẫn BibTeX và thiết kế đặc trưng (2.64 -> 8.20) ---
    headers.append(_add_academic_section(slide, rx, 2.64, cw, "5. KHỚP TRÍCH DẪN BIBTEX VÀ THIẾT KẾ ĐẶC TRƯNG (M3)"))
    section_bounds.append(("S5", rx, 2.64, rx + cw, 8.20))
    auto_pct = lbl["auto_fraction_of_remaining"] * 100.0
    cand_m = m3_summary["candidate_pairs_total"] / 1_000_000.0
    sp_cnt = lbl["split_entries"]
    lag0_pct = meda["year_lag_distribution"]["0"]["pct"]
    lag1_pct = meda["year_lag_distribution"]["1"]["pct"]
    eda_pairs_m = feature_eda["n_candidate_pairs_analyzed"] / 1_000_000.0
    eda_papers = int(feature_eda["n_papers_analyzed"])
    _add_rich_list(
        slide, rx, 3.09, cw, 1.55,
        [
            ("Gán nhãn và chia tách", f"{lbl['manual_papers']} bài thủ công (TC; `Q ≥ 20`/bài; `labels/manual_labels_reviewed.jsonl`: {fmt_int_vi(lbl['manual_entries'])} mục, {fmt_int_vi(lbl['manual_positive_entries'])} khớp, gồm 85 ca khó) và {fmt_int_vi(lbl['auto_papers'])} bài tự động (TĐ; {fmt_dec_vi(auto_pct, 1)}%; {fmt_dec_vi(cand_m, 2)}M cặp). Dòng JSONL: `{{\"arxiv_id\", \"citation_key\", \"groundtruth_arxiv_id\"}}`; chia theo bài báo (Huấn luyện {fmt_int_vi(sp_cnt['train'])}, Kiểm định {fmt_int_vi(sp_cnt['valid'])}, Kiểm thử {fmt_int_vi(sp_cnt['test'])})."),
            ("Siêu dữ liệu và vị trí (21 biến)", f"Chuẩn hóa lệnh LaTeX và dấu tiếng châu Âu; 7 độ đo tiêu đề, 5 họ tác giả (bền với `et al.`), 5 biến thời gian/khóa phản ánh Δy (0 năm: {fmt_dec_vi(lag0_pct, 2)}%; +1 năm: {fmt_dec_vi(lag1_pct, 2)}%) và 4 biến vị trí tương đối trong tập ứng viên."),
            ("Ngữ cảnh cây M2 (4 biến)", f"Truy vết câu `\\cite{{}}` từ `elements`/`hierarchy` (đạt {fmt_dec_vi(meda['has_m2_hierarchy_ctx_pct'], 2)}%): khi thiếu tiêu đề `.bbl`, họ tác giả trong câu tách rõ cặp đúng so với sai ({fmt_dec_vi(hier_auth_stat['pos_mean']*100, 2)}% so với {fmt_dec_vi(hier_auth_stat['neg_mean']*100, 2)}%; ROC-AUC = {fmt_dec_vi(hier_auth_stat['roc_auc'], 4)})."),
        ],
        font_size=9.50,
        space_after=3.0,
        line_spacing=1.13,
    )
    slide.shapes.add_picture(str(charts["features"]), Inches(rx), Inches(4.67), width=Inches(cw), height=Inches(3.27))
    _add_caption(slide, rx, 7.96, cw, 0.22, "Hình 3:", f"ROC-AUC trên mẫu khảo sát {fmt_int_vi(eda_papers)} bài ({fmt_dec_vi(eda_pairs_m, 2)}M cặp ứng viên) (a) và phân bố độ trễ năm Δy (b).")

    # --- Mục 6: Kết quả xếp hạng và kiểm định độ bền mô hình (8.34 -> 16.72) ---
    headers.append(_add_academic_section(slide, rx, 8.34, cw, "6. KẾT QUẢ XẾP HẠNG VÀ KIỂM ĐỊNH ĐỘ BỀN MÔ HÌNH (M3)"))
    section_bounds.append(("S6", rx, 8.34, rx + cw, 16.72))

    slide.shapes.add_picture(str(charts["formula"]), Inches(rx), Inches(8.78), width=Inches(cw), height=Inches(0.90))
    slide.shapes.add_picture(str(charts["models"]), Inches(rx), Inches(9.72), width=Inches(cw), height=Inches(2.70))
    _add_caption(
        slide, rx, 12.44, cw, 0.22,
        "Hình 4:",
        f"MRR@5 (|Q|) và khoảng tin cậy 95%: kiểm thử 10 bài 5TC+5TĐ (a) và kiểm định chéo 5 phần {lbl['manual_papers']} bài trên S0, S2, S3 (b).",
    )
    slide.shapes.add_picture(str(charts["ablation"]), Inches(rx), Inches(12.70), width=Inches(cw), height=Inches(2.24))
    _add_caption(slide, rx, 14.96, cw, 0.22, "Hình 5:", f"Phân tích loại bỏ đặc trưng trên kiểm định chéo 5 phần (|Q| = {fmt_int_vi(lbl['manual_positive_entries'])}, kịch bản ẩn tiêu đề S3).")

    _add_rect(slide, rx, 15.22, cw, 0.012, BORDER)
    delta_full = best_test["mrr_at_5"] - heur_test["mrr_at_5"]
    best_ci = best_test["mrr_at_5_ci95"]
    cv_s3_a2 = cv_all_main["S3_missing_title_rescue"]["ablation"]["A2_plus_pool_relative"]
    cv_s0_rf = cv_all_main["S0_clean"]["models"]["random_forest"]["mrr_at_5_mean"]
    cv_s3_rf = cv_all_main["S3_missing_title_rescue"]["models"]["random_forest"]["mrr_at_5_mean"]
    _add_rich_list(
        slide, rx, 15.27, cw, 1.41,
        [
            (
                f"Tập kiểm thử 10 bài (5TC+5TĐ, |Q| = {fmt_int_vi(best_test['n_positive_entries'])})",
                f"LightGBM và Logistic Regression cùng dẫn đầu MRR@5 = {fmt_dec_vi(best_test['mrr_at_5'], 4)} (KTC 95% [{fmt_dec_vi(best_ci['ci95_low'], 4)}; {fmt_dec_vi(best_ci['ci95_high'], 4)}], Recall@1 = {fmt_dec_vi(best_test['recall_at_1']*100, 2)}%, Recall@5 = {fmt_dec_vi(best_test['recall_at_5']*100, 0)}%; vượt cơ sở quy tắc {fmt_dec_vi(heur_test['mrr_at_5'], 4)} +{fmt_dec_vi(delta_full, 4)} và Random Forest {fmt_dec_vi(rf_test['mrr_at_5'], 4)}; chia {fmt_int_vi(best_test['n_entries'])} dòng = {fmt_dec_vi(best_test['mrr_at_5_all_rows'], 4)}).",
            ),
            (
                f"Kiểm định chéo 5 phần (|Q| = {fmt_int_vi(lbl['manual_positive_entries'])}) và Kiểm thử suy giảm",
                f"Khi suy giảm `.bbl` trên tập kiểm thử (`S2`, `S3`), LightGBM (A3) dẫn đầu (`S2: {fmt_dec_vi(s2_best['mrr_at_5'], 4)}`, `S3: {fmt_dec_vi(s3_best_pos, 4)}`, tăng từ A1 đến A3). Trên KĐC 5 phần, LightGBM dẫn đầu `S2` ({fmt_dec_vi(cv_s2_lgb, 4)}), còn tại `S3` ẩn tiêu đề, các KTC 95% giao nhau ({fmt_dec_vi(cv_s3_a3['mrr_at_5_ci95']['ci95_low'], 3)} đến {fmt_dec_vi(cv_s3_a3['mrr_at_5_ci95']['ci95_high'], 3)}), A3 và Random Forest đồng dẫn đầu `Recall@5` ({fmt_dec_vi(cv_s3_a3['recall_at_5_mean']*100, 2)}%); Random Forest/A2 nhỉnh nhẹ MRR@5 {fmt_dec_vi(cv_s3_rf, 4)}/{fmt_dec_vi(cv_s3_a2['mrr_at_5_mean'], 4)}.",
            ),
        ],
        font_size=8.95,
        space_after=2.8,
        line_spacing=1.12,
    )

    # --- Mục 7: Phân tích lỗi, kết luận và tài liệu tham khảo (16.82 -> 21.14) ---
    headers.append(_add_academic_section(slide, rx, 16.82, cw, "7. PHÂN TÍCH LỖI, KẾT LUẬN VÀ TÀI LIỆU THAM KHẢO"))
    section_bounds.append(("S7", rx, 16.82, rx + cw, 21.14))

    n_test_null = best_test["n_entries"] - best_test["n_positive_entries"]
    null_pct = n_test_null / max(1, best_test["n_entries"]) * 100.0
    n_test_miss = int(err_analysis.get("test_positive_not_rank1", 0))
    miss_pct = n_test_miss / max(1, best_test["n_positive_entries"]) * 100.0
    misses = err_analysis.get("sample_misses", [])
    miss_desc = ", ".join(f"`{m['citation_key']}` (đích `{m['groundtruth_arxiv_id']}`)" for m in misses[:2]) or "`sun2024zkllm`"
    miss_paper = misses[0]["arxiv_id"] if misses else "2406.17548"
    _add_rich_list(
        slide, rx, 17.28, cw, 2.30,
        [
            ("Phạm vi phủ arXiv và quy ước |Q|", f"Trong {fmt_int_vi(best_test['n_entries'])} mục kiểm thử có {fmt_int_vi(n_test_null)} mục ({fmt_dec_vi(null_pct, 2)}%) ngoài arXiv mang nhãn `null`, được giữ trong `predictions` (Q&A STT 8) nhưng loại khỏi |Q| (STT 4); 25 bài `Q ≥ 20` duyệt thủ công giữ nguyên nhiễu `.bbl`."),
            ("Phân tích lỗi còn lại", f"LightGBM chỉ xếp hạng 2 ở {n_test_miss}/{fmt_int_vi(best_test['n_positive_entries'])} ca ({fmt_dec_vi(miss_pct, 2)}%): {miss_desc} trong `{miss_paper}` `(Recall@5 = 100%)` do đối thủ cùng nhóm tác giả (2023) có ngữ cảnh cây tương đồng; xét cả tập kiểm thử lẫn `S2`, `S3`, nhóm chọn LightGBM để xuất bảng."),
            ("Giới hạn và tính tái lập", "Ghi nhận 11 bản chờ ở M1 (99,97% xác minh) và quy ước M2 (`kind='paragraph'` dùng chung, khử trùng theo `(kind, content)`). Quy trình dùng 100% học máy cổ điển, kiểm thử tự động bằng `pytest` và `compileall`, dựng Jupyter Book (0 cảnh báo) cùng bộ dữ liệu trên Hugging Face."),
        ],
        font_size=9.45,
        space_after=4.2,
        line_spacing=1.15,
    )

    _add_rect(slide, rx, 19.62, cw, 0.012, BORDER)
    tb_ref_hdr = slide.shapes.add_textbox(Inches(rx), Inches(19.68), Inches(cw), Inches(0.22))
    _lock_tf(tb_ref_hdr.text_frame, left=0.03, right=0.03, top=0.0, bottom=0.0, anchor=MSO_ANCHOR.MIDDLE)
    prh = tb_ref_hdr.text_frame.paragraphs[0]
    prh.text = "Tài liệu tham khảo chính"
    prh.font.name = FONT_NAME
    prh.font.size = Pt(9.4)
    prh.font.bold = True
    prh.font.color.rgb = HCMUS_BLUE

    tb_refs = slide.shapes.add_textbox(Inches(rx), Inches(19.92), Inches(cw), Inches(1.20))
    _lock_tf(tb_refs.text_frame, left=0.03, right=0.03, top=0.01, bottom=0.01, anchor=MSO_ANCHOR.TOP)
    ref_items = [
        ("[1] arXiv.org (2025). ", "arXiv API User's Manual & OAI-PMH Access.", " Cornell University. https://info.arxiv.org/help/api/"),
        ("[2] Kinney, R., Anastasiades, C., Authur, R., et al. (2023). ", "The Semantic Scholar Open Data Platform.", " arXiv:2301.10140."),
        ("[3] Ke, G., Meng, Q., Finley, T., et al. (2017). ", "LightGBM: A Highly Efficient Gradient Boosting Decision Tree.", " NeurIPS."),
        ("[4] Executable Books Community (2020). ", "Jupyter Book (v1.0): Reproducible Publishing with MyST Markdown.", " Zenodo."),
    ]
    for r_i, (r_auth, r_title, r_venue) in enumerate(ref_items):
        pr = tb_refs.text_frame.paragraphs[0] if r_i == 0 else tb_refs.text_frame.add_paragraph()
        pr.space_after = Pt(2.2 if r_i < len(ref_items) - 1 else 0.0)
        pr.line_spacing = 1.15
        for part_txt, is_b, is_it in ((r_auth, True, False), (r_title, False, True), (r_venue, False, False)):
            run = pr.add_run()
            run.text = part_txt
            run.font.name = FONT_NAME
            run.font.size = Pt(8.3)
            run.font.bold = is_b
            run.font.italic = is_it
            run.font.color.rgb = TEXT_MAIN if is_b else TEXT_MUTED

    # ===== CHÂN TRANG ĐƠN VỊ CHỦ QUẢN & TÀI NGUYÊN MỞ (y = 21.26 -> 23.3858 in) =====
    _add_rect(slide, 0.45, 21.26, 15.635, 0.035, HCMUS_BLUE)
    _add_rect(slide, 0.0, 21.295, A2_WIDTH_IN, 1.9908, FOOTER_BG)
    _add_rect(slide, 0.0, 23.2858, A2_WIDTH_IN, 0.10, HCMUS_BLUE)

    # Cụm trái Footer: Logo ĐHQG-HCM | arXiv | Khối thông tin nguồn dữ liệu mở + thông tin học phần
    _add_logo_fit(slide, logo_paths["vnu_hcm_logo.png"], x_center=1.48, y_center=21.84, max_w=2.00, max_h=0.68)
    _add_rect(slide, 2.64, 21.52, 0.014, 0.64, BORDER)
    _add_logo_fit(slide, logo_paths["arxiv_logo.png"], x_center=3.48, y_center=21.84, max_w=1.36, max_h=0.62)
    _add_rect(slide, 4.30, 21.52, 0.014, 0.64, BORDER)

    tb_src = slide.shapes.add_textbox(Inches(4.44), Inches(21.50), Inches(2.36), Inches(0.68))
    _lock_tf(tb_src.text_frame, left=0.02, right=0.02, top=0.02, bottom=0.02, anchor=MSO_ANCHOR.MIDDLE)
    ps0 = tb_src.text_frame.paragraphs[0]
    ps0.text = "Dữ liệu mở và Công cụ"
    ps0.font.name = FONT_NAME
    ps0.font.size = Pt(9.0)
    ps0.font.bold = True
    ps0.font.color.rgb = HCMUS_BLUE
    for s_line in ("25.000 bài báo arXiv (đa phiên bản)", "Đồ thị trích dẫn Semantic Scholar"):
        psl = tb_src.text_frame.add_paragraph()
        psl.space_before = Pt(2.0)
        psl.text = s_line
        psl.font.name = FONT_NAME
        psl.font.size = Pt(8.1)
        psl.font.color.rgb = TEXT_MUTED

    tb_ft = slide.shapes.add_textbox(Inches(0.48), Inches(22.32), Inches(6.28), Inches(0.86))
    _lock_tf(tb_ft.text_frame, left=0.02, right=0.02, top=0.01, bottom=0.01, anchor=MSO_ANCHOR.TOP)
    pf0 = tb_ft.text_frame.paragraphs[0]
    pf0.text = "ĐƠN VỊ THỰC HIỆN VÀ QUY CÁCH POSTER"
    pf0.font.name = FONT_NAME
    pf0.font.size = Pt(9.3)
    pf0.font.bold = True
    pf0.font.color.rgb = HCMUS_BLUE

    for ft_i, ft_line in enumerate([
        "Khoa Công nghệ Thông tin, Trường ĐH Khoa học Tự nhiên, ĐHQG-HCM",
        "Đồ án Nhập môn Khoa học Dữ liệu (Chương trình Chuẩn), 100% học máy cổ điển (không dùng LLM)",
        "Kiểm chứng tự động: pytest (tests/), SQLite DAG (0 lỗi), Jupyter Book (0 cảnh báo), 5 gói Hugging Face",
    ]):
        pfi = tb_ft.text_frame.add_paragraph()
        pfi.space_before = Pt(2.2 if ft_i == 0 else 1.5)
        pfi.line_spacing = 1.15
        pfi.text = ft_line
        pfi.font.name = FONT_NAME
        pfi.font.size = Pt(8.4)
        pfi.font.color.rgb = TEXT_MUTED

    # Cụm phải Footer: 3 thẻ tài nguyên mở kèm QR (#003F88) và logo nền tảng
    card_w, card_h, card_gap = 2.94, 1.66, 0.15
    cx0 = 6.96
    cy0 = 21.46
    for idx, (lbl_txt, url_lines, _, q_img, plat_logo_name) in enumerate(qr_specs):
        cx_i = cx0 + idx * (card_w + card_gap)
        _add_rect(slide, cx_i, cy0, card_w, card_h, WHITE, line=BORDER, line_pt=0.85)
        slide.shapes.add_picture(str(q_img), Inches(cx_i + 0.12), Inches(cy0 + 0.31), width=Inches(1.04), height=Inches(1.04))

        info_x = cx_i + 1.25
        info_w = card_w - 1.35
        _add_logo_fit(slide, logo_paths[plat_logo_name], x_center=info_x + 0.22, y_center=cy0 + 0.44, max_w=0.40, max_h=0.40)

        tb_lbl = slide.shapes.add_textbox(Inches(info_x + 0.46), Inches(cy0 + 0.28), Inches(info_w - 0.46), Inches(0.32))
        _lock_tf(tb_lbl.text_frame, left=0.02, right=0.02, top=0.0, bottom=0.0, anchor=MSO_ANCHOR.MIDDLE)
        pl = tb_lbl.text_frame.paragraphs[0]
        pl.text = lbl_txt
        pl.font.name = FONT_NAME
        pl.font.size = Pt(9.8)
        pl.font.bold = True
        pl.font.color.rgb = HCMUS_BLUE

        tb_url = slide.shapes.add_textbox(Inches(info_x), Inches(cy0 + 0.74), Inches(info_w), Inches(0.76))
        _lock_tf(tb_url.text_frame, left=0.02, right=0.02, top=0.0, bottom=0.0, anchor=MSO_ANCHOR.TOP)
        for u_i, u_line in enumerate(url_lines):
            pu = tb_url.text_frame.paragraphs[0] if u_i == 0 else tb_url.text_frame.add_paragraph()
            pu.line_spacing = 1.15
            pu.text = u_line
            pu.font.name = FONT_MONO
            pu.font.size = Pt(7.5)
            pu.font.color.rgb = TEXT_MUTED

    output_pptx.parent.mkdir(parents=True, exist_ok=True)
    prs.save(str(output_pptx))

    check_prs = Presentation(str(output_pptx))
    geom = _verify_geometry(check_prs, section_bounds, headers, logo_paths)
    return {
        "pptx_path": str(output_pptx),
        "slides": len(check_prs.slides),
        **geom,
        "size_bytes": output_pptx.stat().st_size,
    }


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--m2-summary", type=Path, default=Path("build/m2_workspace/team_25000/consolidation_summary.json"))
    ap.add_argument("--m3-workspace", type=Path, default=Path("build/m3_workspace"))
    ap.add_argument("--book-summary", type=Path, default=Path("build/m2_book_staging/report_summary.json"))
    ap.add_argument("--logos-dir", type=Path, default=Path("assets/logos"))
    ap.add_argument("--output", type=Path, default=Path("build/poster/arXiv_Harvester_Poster_A2.pptx"))
    args = ap.parse_args()
    info = build_poster(
        m2_summary_path=args.m2_summary,
        m3_workspace=args.m3_workspace,
        output_pptx=args.output,
        logos_dir=args.logos_dir,
        book_summary_path=args.book_summary,
    )
    print(json.dumps(info, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
