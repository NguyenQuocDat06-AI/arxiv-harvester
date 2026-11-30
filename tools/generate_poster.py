"""Sinh Poster học thuật 1 trang khổ đứng A2 (420mm x 594mm) phong cách tối giản, chuẩn mực khoa học."""
from __future__ import annotations

import argparse
from decimal import Decimal, ROUND_HALF_UP
import json
from pathlib import Path
from typing import Any

import matplotlib
matplotlib.use("Agg")
from matplotlib.lines import Line2D
from matplotlib.patches import Patch
import matplotlib.pyplot as plt
from matplotlib.ticker import FuncFormatter
import numpy as np
from PIL import Image, ImageFont
from pptx import Presentation
from pptx.dml.color import RGBColor
from pptx.enum.shapes import MSO_SHAPE
from pptx.enum.text import MSO_ANCHOR, MSO_AUTO_SIZE, PP_ALIGN
from pptx.oxml.xmlchemy import OxmlElement
from pptx.util import Inches, Pt

# Kích thước chuẩn khổ đứng A2: 420 mm x 594 mm
A2_WIDTH_IN = 420.0 / 25.4   # 16.5354 in
A2_HEIGHT_IN = 594.0 / 25.4  # 23.3858 in

# Bảng màu học thuật tối giản, điềm đạm (1 màu chủ đạo Navy + thang xám trung tính)
NAVY = RGBColor(0x1B, 0x36, 0x5D)          # #1B365D
STEEL = RGBColor(0x3B, 0x6E, 0x8C)         # #3B6E8C
CANVAS_BG = RGBColor(0xF5, 0xF7, 0xFA)     # #F5F7FA
HEADER_BAND = RGBColor(0xED, 0xF2, 0xF7)   # #EDF2F7
SUBTLE_BG = RGBColor(0xF8, 0xFA, 0xFC)     # #F8FAFC
TOTAL_BG = RGBColor(0xEA, 0xEF, 0xF5)      # #EAEFF5
WHITE = RGBColor(0xFF, 0xFF, 0xFF)
TEXT_MAIN = RGBColor(0x1A, 0x20, 0x2C)     # #1A202C
TEXT_MUTED = RGBColor(0x4A, 0x55, 0x68)    # #4A5568
BORDER = RGBColor(0xCB, 0xD5, 0xE0)        # #CBD5E0
HAIRLINE = RGBColor(0xD8, 0xE1, 0xEB)      # #D8E1EB
HEADER_SUB = RGBColor(0xCB, 0xD5, 0xE1)    # #CBD5E1

FONT_NAME = "Arial"

MODEL_LABELS = {
    "heuristic_baseline": "Heuristic\nBaseline",
    "logistic_regression": "Logistic\nRegression",
    "random_forest": "Random\nForest",
    "lightgbm_ranker": "LightGBM\nRanker",
}

FEATURE_VI_LABELS = {
    "title_token_jaccard": "Jaccard từ tiêu đề",
    "title_tfidf_cosine": "TF-IDF Cosine tiêu đề (1-2 gram)",
    "author_surname_recall": "Recall họ tác giả",
    "title_tfidf_rank_inv": "Hạng nghịch đảo TF-IDF trong bài",
    "first_author_surname_match": "Khớp họ tác giả đầu",
    "cite_key_author_year_hit": "Khớp họ và năm từ khóa trích dẫn",
    "title_tfidf_margin_to_best": "Độ lệch so với TF-IDF cao nhất",
    "year_abs_diff": "Độ lệch tuyệt đối năm xuất bản",
    "author_jaccard_margin_to_best": "Độ lệch Jaccard tác giả tốt nhất",
    "hier_context_author_hit": "Họ tác giả trong câu trích dẫn (M2)",
    "year_exact_match": "Khớp chính xác năm xuất bản",
    "hier_context_title_tfidf_cosine": "Cosine câu trích dẫn và tiêu đề (M2)",
}

FEATURE_GROUP_3 = {
    "title_token_jaccard": "meta",
    "title_tfidf_cosine": "meta",
    "author_surname_recall": "meta",
    "first_author_surname_match": "meta",
    "cite_key_author_year_hit": "meta",
    "year_abs_diff": "meta",
    "year_exact_match": "meta",
    "title_tfidf_rank_inv": "pool",
    "title_tfidf_margin_to_best": "pool",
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
    rgb[np.repeat(np.repeat(padded == 1, scale, axis=0), scale, axis=1)] = [0x1B, 0x36, 0x5D]
    out_path.parent.mkdir(parents=True, exist_ok=True)
    Image.fromarray(rgb, mode="RGB").save(out_path)
    return out_path


# ==================== BIỂU ĐỒ HỌC THUẬT TỐI GIẢN (350 DPI, TỶ LỆ 1:1) ====================

def _setup_plt() -> None:
    plt.rcParams.update({
        "font.family": "sans-serif",
        "font.sans-serif": ["Liberation Sans", "Arial", "DejaVu Sans"],
        "mathtext.fontset": "dejavusans",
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

    # 1. Hình M1-M2: Trạng thái parse & Hiệu quả khử trùng
    fig, (ax1, ax2) = plt.subplots(
        1, 2, figsize=(7.30, 2.86), gridspec_kw={"width_ratios": [1.26, 1.0], "wspace": 0.36}
    )
    sc = m2_summary["m2_status_counts"]
    total_ver = sum(sc.values())
    st_labels = [
        "Thành công (success)",
        "Bán phần (partial)",
        "Chỉ có PDF (no TeX)",
        "Lỗi cú pháp (error)",
        "Thiếu nguồn (404)",
    ]
    st_vals = [
        sc.get("success", 0),
        sc.get("partial", 0),
        sc.get("empty_no_tex", 0),
        sc.get("error", 0),
        sc.get("error_missing_source", 0),
    ]
    st_cols = ["#1B365D", "#3B6E8C", "#94A3B8", "#64748B", "#CBD5E1"]
    y_pos = np.arange(len(st_labels))
    bars = ax1.barh(y_pos, st_vals, color=st_cols, height=0.58)
    ax1.set_yticks(y_pos)
    ax1.set_yticklabels(st_labels, fontsize=8.5, color="#1A202C")
    ax1.invert_yaxis()
    ax1.set_xlim(0, 50000)
    ax1.set_xticks([0, 15000, 30000, 45000])
    ax1.xaxis.set_major_formatter(FuncFormatter(lambda v, _: "0" if v == 0 else f"{int(v // 1000)}k"))
    ax1.tick_params(axis="x", labelsize=8.2, colors="#4A5568")
    ax1.set_xlabel("Số phiên bản", fontsize=8.4, color="#4A5568")
    ax1.set_title("a) Kết quả phân tích 41.498 phiên bản (M2)", fontsize=9.3, fontweight="bold", color="#1B365D", pad=9)
    ax1.grid(axis="x", linestyle=":", alpha=0.5, color="#CBD5E1")
    ax1.set_axisbelow(True)
    for b, v in zip(bars, st_vals):
        pct = v * 100.0 / total_ver
        ax1.text(
            v + 700,
            b.get_y() + b.get_height() / 2,
            f"{fmt_int_vi(v)} ({fmt_dec_vi(pct, 1)}%)",
            va="center",
            fontsize=8.1,
            color="#1A202C",
        )

    dd = m2_summary["m2_deduplication"]
    cats = ["Elements\n(23,10M còn 15,01M)", "BibTeX\n(1,83M còn 1,18M)"]
    kept_pct = [(1.0 - dd["elements"]["reduction_rate"]) * 100.0, (1.0 - dd["bibtex"]["reduction_rate"]) * 100.0]
    rem_pct = [dd["elements"]["reduction_rate"] * 100.0, dd["bibtex"]["reduction_rate"] * 100.0]
    y2 = np.arange(len(cats))
    ax2.barh(y2, kept_pct, height=0.44, color="#1B365D", label="Giữ lại")
    ax2.barh(y2, rem_pct, left=kept_pct, height=0.44, color="#CBD5E1", label="Loại bỏ")
    ax2.set_yticks(y2)
    ax2.set_yticklabels(cats, fontsize=8.3, color="#1A202C")
    ax2.invert_yaxis()
    ax2.set_xlim(0, 100)
    ax2.set_xticks([0, 25, 50, 75, 100])
    ax2.xaxis.set_major_formatter(FuncFormatter(lambda v, _: f"{int(v)}%"))
    ax2.tick_params(axis="x", labelsize=8.2, colors="#4A5568")
    ax2.set_xlabel("Tỷ lệ bản ghi (%)", fontsize=8.4, color="#4A5568")
    ax2.set_title("b) Khử trùng xuyên phiên bản", fontsize=9.3, fontweight="bold", color="#1B365D", pad=19)
    ax2.legend(frameon=False, fontsize=8.0, ncol=2, loc="upper center", bbox_to_anchor=(0.48, 1.13))
    for i in range(2):
        ax2.text(kept_pct[i] / 2, y2[i], f"{fmt_dec_vi(kept_pct[i], 2)}%", ha="center", va="center", fontsize=7.9, fontweight="bold", color="white")
        ax2.text(kept_pct[i] + rem_pct[i] / 2, y2[i], f"-{fmt_dec_vi(rem_pct[i], 2)}%", ha="center", va="center", fontsize=7.9, fontweight="bold", color="#1A202C")
    ax2.set_ylim(1.45, -0.55)

    fig.subplots_adjust(left=0.21, right=0.975, top=0.83, bottom=0.17, wspace=0.39)
    p1 = charts_dir / "chart_m1_m2_overview.png"
    fig.savefig(p1)
    plt.close(fig)
    paths["m1_m2"] = p1

    # 2. Hình phụ: Phân bố độ trễ năm xuất bản
    fig, ax = plt.subplots(figsize=(3.20, 1.82))
    yl = feature_eda["metadata_and_year_lag_eda"]["year_lag_distribution"]
    lag_labels = ["-2", "-1", "0", "+1", "+2", "+3..4"]
    lag_pcts = [
        yl["-2"]["pct"],
        yl["-1"]["pct"],
        yl["0"]["pct"],
        yl["1"]["pct"],
        yl["2"]["pct"],
        yl["3"]["pct"] + yl["4"]["pct"],
    ]
    bar_cols = ["#94A3B8", "#94A3B8", "#1B365D", "#3B6E8C", "#64748B", "#94A3B8"]
    lx_pos = np.arange(len(lag_labels))
    lbars = ax.bar(lx_pos, lag_pcts, width=0.58, color=bar_cols)
    ax.set_xticks(lx_pos)
    ax.set_xticklabels(lag_labels, fontsize=8.1, color="#1A202C")
    ax.set_ylim(0, 79)
    ax.set_yticks([0, 30, 60])
    ax.yaxis.set_major_formatter(FuncFormatter(lambda v, _: f"{int(v)}%"))
    ax.tick_params(axis="y", labelsize=8.0, colors="#4A5568")
    ax.set_title("Độ trễ năm BibTeX - arXiv (n = 10.516)", fontsize=8.4, fontweight="bold", color="#1B365D", pad=6)
    ax.grid(axis="y", linestyle=":", alpha=0.5, color="#CBD5E1")
    ax.set_axisbelow(True)
    for b, v in zip(lbars, lag_pcts):
        ax.text(b.get_x() + b.get_width() / 2, v + 1.8, f"{fmt_dec_vi(v, 1)}%", ha="center", va="bottom", fontsize=7.6, color="#1A202C")
    fig.subplots_adjust(left=0.15, right=0.98, top=0.83, bottom=0.16)
    p_lag = charts_dir / "chart_eda_year_lag.png"
    fig.savefig(p_lag)
    plt.close(fig)
    paths["year_lag"] = p_lag

    # 3. Hình ROC-AUC đơn biến (căn giữa chú giải theo toàn khung fig để không bao giờ cắt mép phải)
    fig, ax = plt.subplots(figsize=(7.30, 3.25))
    grp_colors = {"meta": "#1B365D", "pool": "#3B6E8C", "hier": "#64748B"}
    auc_by_name = {item["feature"]: item for item in feature_eda["feature_separation_auc"]}
    showcase = [
        "title_token_jaccard",
        "title_tfidf_cosine",
        "author_surname_recall",
        "title_tfidf_rank_inv",
        "first_author_surname_match",
        "cite_key_author_year_hit",
        "title_tfidf_margin_to_best",
        "year_abs_diff",
        "author_jaccard_margin_to_best",
        "hier_context_author_hit",
        "year_exact_match",
        "hier_context_title_tfidf_cosine",
    ]
    items = [auc_by_name[f] for f in showcase if f in auc_by_name]
    f_labels = [FEATURE_VI_LABELS[it["feature"]] for it in items]
    f_vals = [it["roc_auc"] for it in items]
    f_cols = [grp_colors[FEATURE_GROUP_3[it["feature"]]] for it in items]
    y_pos = np.arange(len(f_labels))
    bars = ax.barh(y_pos, f_vals, color=f_cols, height=0.62)
    ax.set_yticks(y_pos)
    ax.set_yticklabels(f_labels, fontsize=8.3, color="#1A202C")
    ax.invert_yaxis()
    ax.set_xlim(0.50, 1.078)
    ax.set_xticks([0.5, 0.6, 0.7, 0.8, 0.9, 1.0])
    ax.xaxis.set_major_formatter(FuncFormatter(lambda v, _: fmt_dec_vi(v, 2)))
    ax.tick_params(axis="x", labelsize=8.1, colors="#4A5568")
    ax.grid(axis="x", linestyle=":", alpha=0.5, color="#CBD5E1")
    ax.set_axisbelow(True)
    ax.set_xlabel("ROC-AUC đơn biến trên 1.115.447 cặp ứng viên (mốc ngẫu nhiên = 0,50)", fontsize=8.2, color="#4A5568")
    fig.suptitle("Sức phân tách đơn biến của 12 đặc trưng tiêu biểu", fontsize=9.4, fontweight="bold", color="#1B365D", y=0.975)
    for b, v in zip(bars, f_vals):
        ax.text(v + 0.006, b.get_y() + b.get_height() / 2, fmt_dec_vi(v, 4), va="center", fontsize=8.0, color="#1A202C")

    legend_handles = [
        Patch(facecolor="#1B365D", label="Metadata cơ bản"),
        Patch(facecolor="#3B6E8C", label="Tương đối trong tập ứng viên"),
        Patch(facecolor="#64748B", label="Ngữ cảnh câu trích dẫn (M2)"),
    ]
    fig.legend(handles=legend_handles, frameon=False, fontsize=8.1, ncol=3, loc="upper center", bbox_to_anchor=(0.52, 0.905), columnspacing=1.3)
    fig.subplots_adjust(left=0.355, right=0.985, top=0.81, bottom=0.14)
    p3 = charts_dir / "chart_m3_features.png"
    fig.savefig(p3)
    plt.close(fig)
    paths["features"] = p3

    # 4. Dải công thức MRR@5 tối giản
    fig = plt.figure(figsize=(7.30, 0.48))
    axf = fig.add_axes([0, 0, 1, 1])
    axf.set_xlim(0, 7.30)
    axf.set_ylim(0, 0.48)
    axf.axis("off")
    axf.plot([0.0, 7.30], [0.47, 0.47], color="#CBD5E0", lw=0.8)
    axf.plot([0.0, 7.30], [0.01, 0.01], color="#CBD5E0", lw=0.8)
    axf.text(
        0.08, 0.24,
        "Độ đo chính (Q&A M3):   " + r"$\mathrm{MRR@5} = \frac{1}{|Q|}\sum_{i=1}^{|Q|}\frac{1}{\mathrm{rank}_i}$"
        + "   (|Q| = 373 cặp có đích arXiv; chia toàn bảng 540 mục = 0,6907)",
        va="center", ha="left", fontsize=8.1, color="#1A202C",
    )
    p_form = charts_dir / "chart_m3_formula_strip.png"
    fig.savefig(p_form)
    plt.close(fig)
    paths["formula"] = p_form

    # 5. So sánh 4 mô hình cổ điển (đưa đường mức tối đa vào legend để không bao giờ đè số trên cột)
    models_order = ["heuristic_baseline", "logistic_regression", "random_forest", "lightgbm_ranker"]
    labels = [MODEL_LABELS[m] for m in models_order]
    fig, ax = plt.subplots(figsize=(7.30, 2.56))
    x = np.arange(len(models_order))
    w = 0.265
    st = feature_eda["stress_test"]
    s0_vals = [st["S0_clean"]["models"][m]["test"]["mrr_at_5_positive_only"] for m in models_order]
    s2_vals = [st["S2_noisy_bbl_title"]["models"][m]["test"]["mrr_at_5_positive_only"] for m in models_order]
    s3_vals = [st["S3_missing_title_rescue"]["models"][m]["test"]["mrr_at_5_positive_only"] for m in models_order]

    b0 = ax.bar(x - w, s0_vals, w, color="#1B365D", zorder=3)
    b2 = ax.bar(x, s2_vals, w, color="#3B6E8C", zorder=3)
    b3 = ax.bar(x + w, s3_vals, w, color="#94A3B8", edgecolor="#64748B", linewidth=0.5, zorder=3)
    ax.axhline(1.0, color="#4A5568", linestyle="--", linewidth=1.0, zorder=2)

    ax.set_ylim(0.84, 1.055)
    ax.set_yticks([0.85, 0.90, 0.95, 1.00])
    ax.yaxis.set_major_formatter(FuncFormatter(lambda v, _: fmt_dec_vi(v, 2)))
    ax.tick_params(axis="y", labelsize=8.2, colors="#4A5568")
    ax.set_xticks(x)
    ax.set_xticklabels(labels, fontsize=8.5, color="#1A202C")
    ax.set_ylabel("MRR@5 tập Test (|Q| = 373 cặp khớp)", fontsize=8.3, color="#4A5568")
    fig.suptitle("So sánh 4 mô hình trên tập Test cố định và các kịch bản suy giảm tiêu đề", fontsize=9.3, fontweight="bold", color="#1B365D", y=0.975)

    model_leg = [
        Patch(facecolor="#1B365D", label="Test chuẩn (đủ trường)"),
        Patch(facecolor="#3B6E8C", label="Giả lập rút gọn tiêu đề .bbl"),
        Patch(facecolor="#94A3B8", edgecolor="#64748B", label="Giả lập khuyết tiêu đề .bbl"),
        Line2D([0], [0], color="#4A5568", linestyle="--", lw=1.1, label="Mức tối đa (1,0000)"),
    ]
    fig.legend(handles=model_leg, frameon=False, fontsize=7.9, ncol=2, loc="upper center", bbox_to_anchor=(0.53, 0.905), columnspacing=1.6)
    ax.grid(axis="y", linestyle=":", alpha=0.5, color="#CBD5E1", zorder=1)
    ax.set_axisbelow(True)

    for group_bars in (b0, b2, b3):
        for b in group_bars:
            v = b.get_height()
            ax.text(
                b.get_x() + b.get_width() / 2,
                v + 0.0045,
                fmt_dec_vi(v, 4),
                ha="center", va="bottom", fontsize=7.55, color="#1A202C", zorder=5,
                bbox=dict(boxstyle="square,pad=0.09", facecolor="white", edgecolor="none", alpha=0.97),
            )
    fig.subplots_adjust(left=0.105, right=0.985, top=0.73, bottom=0.165)
    p2 = charts_dir / "chart_m3_models.png"
    fig.savefig(p2)
    plt.close(fig)
    paths["models"] = p2

    # 6. Nghiên cứu loại bỏ nhóm đặc trưng (Ablation 5-Fold Manual CV trên |Q| = 1.003 cặp khớp)
    fig, ax = plt.subplots(figsize=(7.30, 2.40))
    cv_s3 = feature_eda["manual_5fold_cv"]["S3_missing_title_rescue"]
    cats_abl = [
        "Heuristic\nBaseline",
        "A1: Metadata\n(17 đặc trưng)",
        "A2: + Tương đối Pool\n(21 đặc trưng)",
        "A3: + Ngữ cảnh M2\n(25 đặc trưng)",
    ]
    mrr_vals = [
        cv_s3["models"]["heuristic_baseline"]["mrr_pos_mean"],
        cv_s3["ablation"]["A1_base_metadata"]["mrr_pos_mean"],
        cv_s3["ablation"]["A2_plus_pool_relative"]["mrr_pos_mean"],
        cv_s3["ablation"]["A3_full_with_m2_hierarchy"]["mrr_pos_mean"],
    ]
    r1_vals = [
        cv_s3["models"]["heuristic_baseline"]["recall_at_1_mean"],
        cv_s3["ablation"]["A1_base_metadata"]["recall_at_1_mean"],
        cv_s3["ablation"]["A2_plus_pool_relative"]["recall_at_1_mean"],
        cv_s3["ablation"]["A3_full_with_m2_hierarchy"]["recall_at_1_mean"],
    ]
    x_abl = np.arange(len(cats_abl))
    w_abl = 0.30
    b1 = ax.bar(
        x_abl - w_abl / 2, mrr_vals, w_abl,
        color="#1B365D", zorder=3,
    )
    b2 = ax.bar(x_abl + w_abl / 2, r1_vals, w_abl, color="#64748B", zorder=3)

    ax.set_xticks(x_abl)
    ax.set_xticklabels(cats_abl, fontsize=8.4, color="#1A202C")
    ax.set_ylim(0.76, 1.055)
    ax.set_yticks([0.80, 0.85, 0.90, 0.95, 1.00])
    ax.yaxis.set_major_formatter(FuncFormatter(lambda v, _: fmt_dec_vi(v, 2)))
    ax.tick_params(axis="y", labelsize=8.2, colors="#4A5568")
    ax.set_ylabel("Điểm 5-Fold CV", fontsize=8.3, color="#4A5568")
    fig.suptitle("Đóng góp từng nhóm đặc trưng trên 5-Fold Manual CV (25 bài, kịch bản khuyết tiêu đề)", fontsize=9.2, fontweight="bold", color="#1B365D", y=0.97)
    ax.grid(axis="y", linestyle=":", alpha=0.5, color="#CBD5E1", zorder=1)
    ax.set_axisbelow(True)

    abl_leg = [
        Patch(facecolor="#1B365D", label="MRR@5 trung bình 5-fold (|Q| = 1.003 cặp khớp)"),
        Patch(facecolor="#64748B", label="Recall@1 trên 1.003 mục có đích arXiv"),
    ]
    fig.legend(handles=abl_leg, frameon=False, fontsize=8.0, ncol=2, loc="upper center", bbox_to_anchor=(0.52, 0.895), columnspacing=1.4)

    for b in b1:
        v = b.get_height()
        ax.text(b.get_x() + b.get_width() / 2, v + 0.008, fmt_dec_vi(v, 4), ha="center", va="bottom", fontsize=7.8, color="#1A202C")
    for b in b2:
        v = b.get_height()
        ax.text(b.get_x() + b.get_width() / 2, v + 0.008, fmt_dec_vi(v, 4), ha="center", va="bottom", fontsize=7.8, color="#1A202C")

    fig.subplots_adjust(left=0.105, right=0.985, top=0.78, bottom=0.18)
    p4 = charts_dir / "chart_m3_ablation.png"
    fig.savefig(p4)
    plt.close(fig)
    paths["ablation"] = p4

    return paths


# ==================== HELPER BỐ CỤC TỐI GIẢN ====================

def _lock_tf(tf, left: float = 0.05, right: float = 0.05, top: float = 0.03, bottom: float = 0.03, anchor=MSO_ANCHOR.TOP):
    tf.word_wrap = True
    tf.auto_size = MSO_AUTO_SIZE.NONE
    tf.vertical_anchor = anchor
    tf.margin_left = Inches(left)
    tf.margin_right = Inches(right)
    tf.margin_top = Inches(top)
    tf.margin_bottom = Inches(bottom)
    return tf


def _set_booktabs_cell_borders(cell, top_hex: str | None = None, bottom_hex: str | None = None, top_pt: float = 0.75, bottom_pt: float = 0.6) -> None:
    """Thiết lập đường kẻ ngang kiểu booktabs học thuật trên ô bảng PowerPoint (xóa hoàn toàn đường kẻ dọc mặc định)."""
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


def _add_rect(slide, x: float, y: float, w: float, h: float, fill: RGBColor, line: RGBColor | None = None, line_pt: float = 0.9):
    shp = slide.shapes.add_shape(MSO_SHAPE.RECTANGLE, Inches(x), Inches(y), Inches(w), Inches(h))
    shp.fill.solid()
    shp.fill.fore_color.rgb = fill
    if line is not None:
        shp.line.color.rgb = line
        shp.line.width = Pt(line_pt)
    else:
        shp.line.fill.background()
    return shp


def _add_section_box(slide, x: float, y: float, w: float, h: float, title: str):
    """Khung mục chuẩn học thuật: nền trắng, viền mảnh vuông vức, thanh tiêu đề xám sáng + vạch nhấn Navy bên trái."""
    card = _add_rect(slide, x, y, w, h, WHITE, line=BORDER, line_pt=0.9)
    hdr = _add_rect(slide, x, y, w, 0.46, HEADER_BAND, line=BORDER, line_pt=0.7)
    _add_rect(slide, x, y, 0.07, 0.46, NAVY, line=None)
    tf = _lock_tf(hdr.text_frame, left=0.18, right=0.12, top=0.02, bottom=0.02, anchor=MSO_ANCHOR.MIDDLE)
    p = tf.paragraphs[0]
    p.text = title
    p.font.name = FONT_NAME
    p.font.size = Pt(13.4)
    p.font.bold = True
    p.font.color.rgb = NAVY
    return card, hdr


def _add_clean_list(
    slide,
    x: float,
    y: float,
    w: float,
    h: float,
    items: list[tuple[str, str]],
    font_size: float = 10.35,
    space_after: float = 5.0,
    line_spacing: float = 1.20,
):
    """Danh sách gạch đầu dòng học thuật sạch sẽ: chỉ in đậm nhãn mở đầu, không tô đậm vụn vặt giữa câu."""
    tb = slide.shapes.add_textbox(Inches(x), Inches(y), Inches(w), Inches(h))
    tf = _lock_tf(tb.text_frame, left=0.04, right=0.04, top=0.02, bottom=0.02, anchor=MSO_ANCHOR.TOP)
    for idx, (lead, body) in enumerate(items):
        p = tf.paragraphs[0] if idx == 0 else tf.add_paragraph()
        p.space_after = Pt(space_after if idx < len(items) - 1 else 0.0)
        p.line_spacing = line_spacing
        r1 = p.add_run()
        r1.text = f"- {lead}: " if lead else "- "
        r1.font.name = FONT_NAME
        r1.font.size = Pt(font_size)
        r1.font.bold = True
        r1.font.color.rgb = TEXT_MAIN

        r2 = p.add_run()
        r2.text = body
        r2.font.name = FONT_NAME
        r2.font.size = Pt(font_size)
        r2.font.bold = False
        r2.font.color.rgb = TEXT_MAIN
    return tb


# ==================== KIỂM ĐỊNH HÌNH HỌC & TRÀN CHỮ ====================

def _measure_lines_px(text: str, font: ImageFont.FreeTypeFont, max_w_px: float) -> int:
    words = text.split(" ")
    if not words:
        return 1
    lines, cur = 1, words[0]
    for w in words[1:]:
        cand = f"{cur} {w}"
        if font.getlength(cand) <= max_w_px:
            cur = cand
        else:
            lines += 1
            cur = w
    return lines


def _verify_geometry(prs: Presentation, card_bounds: list[tuple[str, float, float, float, float]], headers: list[Any]) -> dict[str, Any]:
    assert len(prs.slides) == 1
    w_mm = (prs.slide_width / 914400.0) * 25.4
    h_mm = (prs.slide_height / 914400.0) * 25.4
    assert abs(w_mm - 420.0) < 0.5 and abs(h_mm - 594.0) < 0.5

    for i in range(len(card_bounds)):
        n1, x1a, y1a, x1b, y1b = card_bounds[i]
        assert x1a >= 0.40 and y1a >= 3.8 and x1b <= A2_WIDTH_IN - 0.40 and y1b <= A2_HEIGHT_IN - 0.45
        for j in range(i + 1, len(card_bounds)):
            n2, x2a, y2a, x2b, y2b = card_bounds[j]
            assert not (x1a < x2b and x2a < x1b and y1a < y2b and y2a < y1b), f"Overlap {n1} vs {n2}"

    dpi = 720
    reg_p = "/usr/share/fonts/truetype/liberation/LiberationSans-Regular.ttf"
    bold_p = "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf"
    for hdr in headers:
        tf = hdr.text_frame
        txt = tf.paragraphs[0].text
        pt = tf.paragraphs[0].font.size.pt
        aw = ((hdr.width - tf.margin_left - tf.margin_right) / 914400.0) * dpi
        assert _measure_lines_px(txt, ImageFont.truetype(bold_p, int(round(pt * dpi / 72.0))), aw) == 1, f"Header wrapped: {txt}"

    worst = 0.0
    for shp in prs.slides[0].shapes:
        if getattr(shp, "has_text_frame", False) and shp.text_frame.text.strip():
            tf = shp.text_frame
            aw = (shp.width - tf.margin_left - tf.margin_right) / 914400.0
            ah = (shp.height - tf.margin_top - tf.margin_bottom) / 914400.0
            th = 0.0
            for p in tf.paragraphs:
                ft = "".join(r.text for r in p.runs) if p.runs else p.text
                if not ft:
                    continue
                pt = p.runs[0].font.size.pt if (p.runs and p.runs[0].font.size) else (p.font.size.pt if p.font.size else 10.0)
                fnt = ImageFont.truetype(bold_p if p.font.bold else reg_p, int(round(pt * dpi / 72.0)))
                ls = float(p.line_spacing) if isinstance(p.line_spacing, (int, float)) else 1.18
                sa = (p.space_after.pt / 72.0) if p.space_after else 0.0
                sb = (p.space_before.pt / 72.0) if p.space_before else 0.0
                for sl in ft.split("\n"):
                    th += _measure_lines_px(sl, fnt, aw * dpi) * (pt / 72.0) * ls * 1.05
                th += sa + sb
            ratio = th / max(ah, 0.01)
            worst = max(worst, ratio)
            assert ratio <= 0.96, f"Textbox overflow ({ratio:.2%}): {tf.text[:60]!r}"
    return {"width_mm": round(w_mm, 2), "height_mm": round(h_mm, 2), "max_text_ratio": round(worst, 4)}


# ==================== DỰNG POSTER A2 TỐI GIẢN ====================

def build_poster(*, m2_summary_path: Path, m3_workspace: Path, output_pptx: Path) -> dict[str, Any]:
    m2_summary = json.loads(m2_summary_path.read_text(encoding="utf-8"))
    m3_summary = json.loads((m3_workspace / "m3_results_summary.json").read_text(encoding="utf-8"))
    hf_manifest = json.loads((m3_workspace / "hf_staging_manifest.json").read_text(encoding="utf-8"))
    feature_eda = json.loads((m3_workspace / "m3_feature_eda.json").read_text(encoding="utf-8"))

    charts_dir = output_pptx.parent / "charts"
    charts = render_charts(m2_summary, m3_summary, charts_dir, feature_eda=feature_eda)

    qr_specs = [
        ("Mã nguồn", "https://github.com/NguyenQuocDat06-AI/arxiv-harvester", charts_dir / "qr_github.png"),
        ("Báo cáo Book", "https://nguyenquocdat06-ai.github.io/arxiv-harvester-book/", charts_dir / "qr_book.png"),
        ("Dữ liệu HF", "https://huggingface.co/datasets/nquocdat06/arxiv-harvester-data", charts_dir / "qr_hf.png"),
    ]
    for _, q_url, q_path in qr_specs:
        render_verified_qr_png(q_url, q_path)

    prs = Presentation()
    prs.slide_width = Inches(A2_WIDTH_IN)
    prs.slide_height = Inches(A2_HEIGHT_IN)
    slide = prs.slides.add_slide(prs.slide_layouts[6])

    _add_rect(slide, 0.0, 0.0, A2_WIDTH_IN, A2_HEIGHT_IN, CANVAS_BG)

    # ===== HEADER HỌC THUẬT ĐƠN SẮC (y = 0.00 -> 2.38 in) =====
    _add_rect(slide, 0.0, 0.0, A2_WIDTH_IN, 2.38, NAVY)

    tb_dept = slide.shapes.add_textbox(Inches(0.45), Inches(0.22), Inches(12.00), Inches(0.28))
    _lock_tf(tb_dept.text_frame, left=0.02, right=0.02, top=0.01, bottom=0.01, anchor=MSO_ANCHOR.MIDDLE)
    p = tb_dept.text_frame.paragraphs[0]
    p.text = "TRƯỜNG ĐẠI HỌC KHOA HỌC TỰ NHIÊN, ĐHQG-HCM  |  KHOA CÔNG NGHỆ THÔNG TIN  |  NHẬP MÔN KHOA HỌC DỮ LIỆU"
    p.font.name = FONT_NAME
    p.font.size = Pt(10.8)
    p.font.bold = True
    p.font.color.rgb = HEADER_SUB

    tb_title = slide.shapes.add_textbox(Inches(0.45), Inches(0.54), Inches(12.00), Inches(1.00))
    _lock_tf(tb_title.text_frame, left=0.02, right=0.02, top=0.01, bottom=0.01, anchor=MSO_ANCHOR.MIDDLE)
    p = tb_title.text_frame.paragraphs[0]
    p.line_spacing = 1.14
    p.text = "Thu thập dữ liệu đa phiên bản, phân tích cấu trúc LaTeX và khớp trích dẫn BibTeX trên 25.000 bài báo arXiv"
    p.font.name = FONT_NAME
    p.font.size = Pt(22.0)
    p.font.bold = True
    p.font.color.rgb = WHITE

    tb_auth = slide.shapes.add_textbox(Inches(0.45), Inches(1.58), Inches(12.00), Inches(0.68))
    _lock_tf(tb_auth.text_frame, left=0.02, right=0.02, top=0.01, bottom=0.01, anchor=MSO_ANCHOR.MIDDLE)
    p1 = tb_auth.text_frame.paragraphs[0]
    p1.text = "Nhóm thực hiện: Nguyễn Quốc Đạt (24120282), Nguyễn Đình Tuấn (24120237), Trần Nguyên Tân (24120438), Dương Phan Minh Trí (24120470), Trịnh Vỹ Triết (24120474)"
    p1.font.name = FONT_NAME
    p1.font.size = Pt(10.2)
    p1.font.bold = True
    p1.font.color.rgb = WHITE
    p2 = tb_auth.text_frame.add_paragraph()
    p2.space_before = Pt(3)
    p2.text = "Mã nguồn: github.com/NguyenQuocDat06-AI/arxiv-harvester   |   Báo cáo M1-M2: nguyenquocdat06-ai.github.io/arxiv-harvester-book   |   Dữ liệu: huggingface.co/datasets/nquocdat06/arxiv-harvester-data"
    p2.font.name = FONT_NAME
    p2.font.size = Pt(9.2)
    p2.font.color.rgb = HEADER_SUB

    for qx, (q_lbl, _, q_img) in zip([12.74, 13.86, 14.98], qr_specs):
        _add_rect(slide, qx, 0.46, 1.04, 1.38, WHITE, line=None)
        slide.shapes.add_picture(str(q_img), Inches(qx + 0.08), Inches(0.52), width=Inches(0.88), height=Inches(0.88))
        tb_ql = slide.shapes.add_textbox(Inches(qx + 0.02), Inches(1.44), Inches(1.00), Inches(0.34))
        _lock_tf(tb_ql.text_frame, left=0.01, right=0.01, top=0.01, bottom=0.01, anchor=MSO_ANCHOR.MIDDLE)
        pq = tb_ql.text_frame.paragraphs[0]
        pq.alignment = PP_ALIGN.CENTER
        pq.text = q_lbl
        pq.font.name = FONT_NAME
        pq.font.size = Pt(8.5)
        pq.font.bold = True
        pq.font.color.rgb = NAVY

    # ===== THANH TÓM TẮT SỐ LIỆU ĐỒNG NHẤT (y = 2.58, h = 1.16 in; 1 khung trắng chia 5 cột mảnh) =====
    _add_rect(slide, 0.45, 2.58, 15.635, 1.16, WHITE, line=BORDER, line_pt=0.9)
    best_model = m3_summary["best_model"]
    best_test = m3_summary["models"][best_model]["test"]
    s3_best_pos = feature_eda["stress_test"]["S3_missing_title_rescue"]["models"][best_model]["test"]["mrr_at_5_positive_only"]
    sc = m2_summary["m2_status_counts"]
    tex_verified = m2_summary["source_audit_summary"]["reasons"]["tex_verified"]
    parsed_pct = (sc["success"] + sc["partial"]) / tex_verified * 100.0
    elem_red = m2_summary["m2_deduplication"]["elements"]["reduction_rate"] * 100.0
    bib_red = m2_summary["m2_deduplication"]["bibtex"]["reduction_rate"] * 100.0
    hf_gb = hf_manifest["total_bytes"] / (1024 ** 3)
    total_hf_rows = sum(t["rows"] for t in hf_manifest["tables"].values())

    summary_stats = [
        ("25.000 bài báo", "41.498 phiên bản (5 phân vùng)"),
        (f"{fmt_dec_vi(parsed_pct, 2)}% nguồn TeX", "Dựng được cây cấu trúc (M2)"),
        (f"-{fmt_dec_vi(elem_red, 2)}% / -{fmt_dec_vi(bib_red, 2)}%", "Tỷ lệ khử trùng Elements và BibTeX"),
        (f"MRR@5 = {fmt_dec_vi(best_test['mrr_at_5_positive_only'], 4)}", f"373 cặp khớp (ẩn tiêu đề: {fmt_dec_vi(s3_best_pos, 4)})"),
        (f"{fmt_dec_vi(total_hf_rows / 1e6, 2)} triệu dòng", f"6 bảng Parquet ({fmt_dec_vi(hf_gb, 2)} GiB, 38 shards)"),
    ]
    col_stat_w = 15.635 / 5.0
    for idx, (val_txt, sub_txt) in enumerate(summary_stats):
        sx = 0.45 + idx * col_stat_w
        if idx > 0:
            _add_rect(slide, sx, 2.74, 0.012, 0.84, HAIRLINE, line=None)
        tb = slide.shapes.add_textbox(Inches(sx + 0.06), Inches(2.64), Inches(col_stat_w - 0.12), Inches(1.04))
        tf = _lock_tf(tb.text_frame, left=0.02, right=0.02, top=0.02, bottom=0.02, anchor=MSO_ANCHOR.MIDDLE)
        pv = tf.paragraphs[0]
        pv.alignment = PP_ALIGN.CENTER
        pv.text = val_txt
        pv.font.name = FONT_NAME
        pv.font.size = Pt(17.0)
        pv.font.bold = True
        pv.font.color.rgb = NAVY
        ps = tf.add_paragraph()
        ps.alignment = PP_ALIGN.CENTER
        ps.space_before = Pt(3)
        ps.text = sub_txt
        ps.font.name = FONT_NAME
        ps.font.size = Pt(9.5)
        ps.font.color.rgb = TEXT_MUTED

    # ===== CỘT TRÁI & CỘT PHẢI (y = 3.94 -> 22.66 in, tổng cao 18.72 in) =====
    lx, rx, cw = 0.45, 8.465, 7.62
    card_bounds: list[tuple[str, float, float, float, float]] = []
    headers: list[Any] = []

    # --- Mục 1 (Trái trên: 3.94 -> 7.98, h = 4.04 in) ---
    _, h1 = _add_section_box(slide, lx, 3.94, cw, 4.04, "1. Kiến trúc quy trình xử lý đầu - cuối (M1 - M2 - M3)")
    headers.append(h1)
    card_bounds.append(("S1", lx, 3.94, lx + cw, 7.98))

    stages = [
        ("Giai đoạn M1", "Thu thập metadata, nguồn TeX/Bib/BBL và trích dẫn S2"),
        ("Giai đoạn M2", "Dựng cây phân cấp LaTeX, chuẩn hóa và khử trùng 2 tầng"),
        ("Giai đoạn M3", "Trích xuất 25 đặc trưng cổ điển, huấn luyện LightGBM"),
        ("Đóng gói dữ liệu", "Xuất bản 6 bảng Parquet phẳng chuẩn Hugging Face"),
    ]
    sw, sgap = 1.62, 0.25
    sx0 = lx + (cw - (4 * sw + 3 * sgap)) / 2.0
    for i, (st_t, st_d) in enumerate(stages):
        sx = sx0 + i * (sw + sgap)
        box = _add_rect(slide, sx, 4.54, sw, 0.94, SUBTLE_BG, line=BORDER, line_pt=0.85)
        _add_rect(slide, sx, 4.54, sw, 0.05, NAVY, line=None)
        tf_s = _lock_tf(box.text_frame, left=0.06, right=0.06, top=0.06, bottom=0.04, anchor=MSO_ANCHOR.MIDDLE)
        p_st = tf_s.paragraphs[0]
        p_st.alignment = PP_ALIGN.CENTER
        p_st.text = st_t
        p_st.font.name = FONT_NAME
        p_st.font.size = Pt(9.7)
        p_st.font.bold = True
        p_st.font.color.rgb = NAVY
        p_sd = tf_s.add_paragraph()
        p_sd.alignment = PP_ALIGN.CENTER
        p_sd.space_before = Pt(3)
        p_sd.line_spacing = 1.15
        p_sd.text = st_d
        p_sd.font.name = FONT_NAME
        p_sd.font.size = Pt(8.4)
        p_sd.font.color.rgb = TEXT_MUTED
        if i < 3:
            arr = slide.shapes.add_shape(MSO_SHAPE.RIGHT_ARROW, Inches(sx + sw + 0.045), Inches(4.93), Inches(0.16), Inches(0.15))
            arr.fill.solid()
            arr.fill.fore_color.rgb = BORDER
            arr.line.fill.background()

    _add_clean_list(
        slide, lx + 0.16, 5.64, cw - 0.32, 2.22,
        [
            ("Thu thập dữ liệu (M1)", "Truy vấn lô Atom XML kết hợp OAI-PMH (oaipmh.arxiv.org), tách riêng khóa nhịp mạng arXiv (tối thiểu 3 giây/yêu cầu) và Semantic Scholar; lọc bỏ tệp ảnh ngay trong luồng giải nén tar, giữ lại .tex, .bib và .bbl."),
            ("Phân tích cấu trúc (M2)", "Tự động xác định tệp gốc biên dịch, mở rộng \\input/\\include, xây dựng cây phân cấp (Document, Section, Paragraph, List, Sentence, Formula, Figure), đồng nhất ký hiệu toán và đổi khóa \\cite{} xuyên phiên bản."),
            ("Kiểm chuẩn ngoài bộ nhớ", "Đối soát toàn vẹn khóa chính, khóa ngoại và tính phi chu trình (DAG) cho từng phiên bản bằng chỉ mục SQLite trên đĩa, giữ mức RAM trung bình chỉ 240 MiB trên Google Colab CPU-only."),
        ],
        font_size=10.65,
        space_after=6.2,
        line_spacing=1.22,
    )

    # --- Mục 2 (Trái giữa: 8.18 -> 16.06, h = 7.88 in) ---
    _, h2 = _add_section_box(slide, lx, 8.18, cw, 7.88, "2. Kết quả thu thập (M1), phân tích (M2) và đặc trưng dữ liệu đầu vào")
    headers.append(h2)
    card_bounds.append(("S2", lx, 8.18, lx + cw, 16.06))

    bm = m2_summary["benchmark_summary"]
    _add_clean_list(
        slide, lx + 0.16, 8.76, cw - 0.32, 2.06,
        [
            ("Độ phủ thu thập M1", f"Hợp nhất 25.000 bài báo từ 5 thành viên (0 trùng lặp), kiểm toán 41.487/41.498 phiên bản (38.554 bản có TeX, 2.764 bản chỉ có PDF); giảm 89,30% dung lượng nguồn sau lọc ảnh và thu thập {fmt_int_vi(m2_summary['course_references'])} trích dẫn có đích arXiv."),
            ("Hiệu năng xử lý M2", f"Thực thi 5 phiên độc lập trên Google Colab CPU-only trong {fmt_dec_vi(bm['total_profiler_sec'], 2)} giây (5 giờ 11 phút 32 giây, trung bình {fmt_dec_vi(bm['avg_sec_per_unique_publication'], 4)} giây/bài), đỉnh bộ nhớ RAM đạt {fmt_dec_vi(bm['max_session_peak_rss_mib'], 2)} MiB."),
            ("Chất lượng cây và khử trùng", "Đạt 33.025 phiên bản thành công hoàn toàn (85,66% TeX) và 4.503 phiên bản bán phần (tổng 97,34% dựng được cây); khử trùng giảm 35,04% số dòng elements và 35,83% số dòng bibtex."),
        ],
        font_size=10.2,
        space_after=4.8,
        line_spacing=1.19,
    )
    slide.shapes.add_picture(str(charts["m1_m2"]), Inches(lx + 0.16), Inches(10.88), width=Inches(7.30), height=Inches(2.86))

    # Đường kẻ phân tách thanh lịch thay cho hộp lồng hộp
    _add_rect(slide, lx + 0.16, 13.84, 7.30, 0.012, HAIRLINE, line=None)
    meda = feature_eda["metadata_and_year_lag_eda"]
    _add_clean_list(
        slide, lx + 0.16, 13.94, 4.02, 1.98,
        [
            ("Khảo sát 29.309 mục BibTeX", f"Dữ liệu thực khuyết 13,6% tiêu đề, 14,3% tác giả, 70,8% DOI và chỉ {fmt_dec_vi(meda['has_explicit_arxiv_id_pct'], 1)}% có sẵn mã arXiv; 23,8% cặp khớp đúng lệch số tác giả do viết tắt 'et al.'."),
            ("Độ trễ năm và ngữ cảnh câu", f"Chênh lệch năm xuất bản tập trung ở mức 0 năm (64,3%) và +1 năm (28,8%, cao gấp 95 lần mức -1 năm là 0,30%); {fmt_dec_vi(meda['has_m2_hierarchy_ctx_pct'], 2)}% mục BibTeX truy vết được câu chứa \\cite{{}} trong cây M2."),
        ],
        font_size=9.75,
        space_after=5.0,
        line_spacing=1.18,
    )
    slide.shapes.add_picture(str(charts["year_lag"]), Inches(lx + 4.26), Inches(14.02), width=Inches(3.20), height=Inches(1.82))

    # --- Mục 3 (Trái dưới: 16.26 -> 22.66, h = 6.40 in) ---
    _, h3 = _add_section_box(slide, lx, 16.26, cw, 6.40, "3. Cấu trúc bộ dữ liệu 6 bảng Parquet xuất bản trên Hugging Face")
    headers.append(h3)
    card_bounds.append(("S3", lx, 16.26, lx + cw, 22.66))

    tbl_shape = slide.shapes.add_table(8, 5, Inches(lx + 0.17), Inches(16.84), Inches(7.28), Inches(3.82))
    tbl = tbl_shape.table
    for ci, cw_i in enumerate([1.02, 0.96, 0.64, 1.02, 3.64]):
        tbl.columns[ci].width = Inches(cw_i)
    for ri, rh_i in enumerate([0.42, 0.50, 0.50, 0.50, 0.50, 0.50, 0.50, 0.40]):
        tbl.rows[ri].height = Inches(rh_i)

    tbl_headers = ["Tên bảng", "Số dòng", "Shards", "Dung lượng", "Khóa chính và nội dung lưu trữ chính"]
    tbl_meta = [
        ("papers", "Khóa (arxiv_id); tiêu đề, danh sách tác giả, ngày nộp các phiên bản và nơi công bố"),
        ("references", "Khóa (arxiv_id, ref_arxiv_id); tiêu đề, tác giả, ngày nộp và mã S2 của bài được trích dẫn"),
        ("elements", "Khóa (element_id); phân loại nút cấu trúc và nội dung văn bản, công thức, bảng biểu"),
        ("hierarchy", "Khóa (arxiv_id, version, element_id, parent_id); quan hệ cha - con theo từng phiên bản"),
        ("bibtex", "Khóa (arxiv_id, citation_key); thông tin tham khảo hợp nhất từ .bib, \\bibitem và .bbl"),
        ("predictions", "Khóa (arxiv_id, citation_key); phân vùng dữ liệu, nhãn thực và Top-5 ứng viên dự đoán"),
    ]
    for c_idx, h_txt in enumerate(tbl_headers):
        cell = tbl.cell(0, c_idx)
        cell.margin_left, cell.margin_right = Inches(0.05), Inches(0.05)
        cell.margin_top, cell.margin_bottom = Inches(0.02), Inches(0.02)
        cell.fill.solid()
        cell.fill.fore_color.rgb = HEADER_BAND
        cell.vertical_anchor = MSO_ANCHOR.MIDDLE
        _set_booktabs_cell_borders(cell, top_hex="1B365D", bottom_hex="94A3B8", top_pt=1.2, bottom_pt=0.9)
        p = cell.text_frame.paragraphs[0]
        p.alignment = PP_ALIGN.RIGHT if c_idx in (1, 3) else (PP_ALIGN.CENTER if c_idx == 2 else PP_ALIGN.LEFT)
        p.text = h_txt
        p.font.name = FONT_NAME
        p.font.size = Pt(9.2)
        p.font.bold = True
        p.font.color.rgb = NAVY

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
            p.font.name = FONT_NAME
            p.font.size = Pt(8.6 if c_idx == 4 else 9.0)
            p.font.bold = c_idx == 0
            p.font.color.rgb = NAVY if c_idx == 0 else TEXT_MAIN

    total_shards = sum(t["shards"] for t in hf_manifest["tables"].values())
    tot_vals = [
        "Tổng cộng",
        fmt_int_vi(total_hf_rows),
        str(total_shards),
        f"{fmt_dec_vi(hf_gb, 2)} GiB",
        "Định dạng Parquet nén Snappy, schema phẳng, tương thích trực tiếp với Hugging Face Viewer",
    ]
    for c_idx, val in enumerate(tot_vals):
        cell = tbl.cell(7, c_idx)
        cell.margin_left, cell.margin_right = Inches(0.05), Inches(0.05)
        cell.margin_top, cell.margin_bottom = Inches(0.02), Inches(0.02)
        cell.fill.solid()
        cell.fill.fore_color.rgb = TOTAL_BG
        cell.vertical_anchor = MSO_ANCHOR.MIDDLE
        _set_booktabs_cell_borders(cell, top_hex="94A3B8", bottom_hex="1B365D", top_pt=0.85, bottom_pt=1.2)
        p = cell.text_frame.paragraphs[0]
        p.alignment = PP_ALIGN.RIGHT if c_idx in (1, 3) else (PP_ALIGN.CENTER if c_idx == 2 else PP_ALIGN.LEFT)
        p.text = val
        p.font.name = FONT_NAME
        p.font.size = Pt(8.6 if c_idx == 4 else 9.0)
        p.font.bold = True
        p.font.color.rgb = NAVY

    _add_clean_list(
        slide, lx + 0.16, 20.80, cw - 0.32, 1.72,
        [
            ("Quy cách đóng gói và kiểm chuẩn", "Tổ chức theo cấu trúc data/<tên_bảng>/*.parquet kèm thẻ mô tả YAML, không chứa chuỗi JSON lồng nhau; kiểm định khóa ngoại và cấu trúc cây DAG đạt 0 lỗi (structural_valid = True)."),
            ("Đối chiếu dung lượng lưu trữ", "Gộp 75.000 tệp Parquet thành viên (3,89 GiB) và thư mục parsed/ (3,93 GiB) thành 38 phân mảnh nén Snappy chuẩn Hugging Face giúp tối ưu tổng dung lượng 6 bảng còn 3,92 GiB."),
            ("Phân tách theo thành viên", "Ngoài kho hợp nhất 25.000 bài, dữ liệu được tách thành 5 kho cá nhân (5.000 bài/thành viên) bảo toàn đầy đủ 6 bảng và tập gán nhãn riêng."),
        ],
        font_size=10.25,
        space_after=5.2,
        line_spacing=1.20,
    )

    # --- Mục 4 (Phải trên: 3.94 -> 10.06, h = 6.12 in) ---
    _, h4 = _add_section_box(slide, rx, 3.94, cw, 6.12, "4. Gán nhãn dữ liệu và thiết kế 25 đặc trưng khớp trích dẫn (M3)")
    headers.append(h4)
    card_bounds.append(("S4", rx, 3.94, rx + cw, 10.06))

    lbl = m3_summary["labeling"]
    _add_clean_list(
        slide, rx + 0.16, 4.52, cw - 0.32, 2.08,
        [
            ("Tập gán nhãn và chia tách dữ liệu", f"Gồm {lbl['manual_papers']} bài gán nhãn thủ công (5 bài/thành viên, {fmt_int_vi(lbl['manual_entries'])} mục) và {fmt_int_vi(lbl['auto_papers'])} bài tự động (12,0%, {fmt_int_vi(lbl['auto_entries'])} mục, tạo 5,80 triệu cặp ứng viên). Chia theo arxiv_id gồm Train (161.515 mục), Valid (414 mục) và Test (540 mục); TF-IDF chỉ huấn luyện trên Train."),
            ("Nhóm đặc trưng metadata và tương đối (21 biến)", "Làm sạch macro LaTeX và dấu tiếng châu Âu; kết hợp 7 độ đo tiêu đề, 5 độ đo họ tác giả (bền với 'et al.'), 5 biến thời gian/khóa trích dẫn cùng 4 biến vị trí tương đối trong danh sách tham khảo của bài."),
            ("Nhóm đặc trưng ngữ cảnh cây cấu trúc M2 (4 biến)", "Truy vết câu văn chứa lệnh \\cite{} và tiêu đề mục cha từ bảng elements/hierarchy: tỷ lệ xuất hiện họ tác giả trong câu trích dẫn ở cặp đúng cao gấp 8,6 lần cặp sai (63,9% so với 7,4%, ROC-AUC = 0,7825)."),
        ],
        font_size=10.4,
        space_after=5.4,
        line_spacing=1.20,
    )
    slide.shapes.add_picture(str(charts["features"]), Inches(rx + 0.16), Inches(6.68), width=Inches(7.30), height=Inches(3.25))

    # --- Mục 5 (Phải giữa: 10.26 -> 18.14, h = 7.88 in) ---
    _, h5 = _add_section_box(slide, rx, 10.26, cw, 7.88, "5. Kết quả thực nghiệm xếp hạng và kiểm định độ bền mô hình (M3)")
    headers.append(h5)
    card_bounds.append(("S5", rx, 10.26, rx + cw, 18.14))

    slide.shapes.add_picture(str(charts["formula"]), Inches(rx + 0.16), Inches(10.80), width=Inches(7.30), height=Inches(0.48))
    slide.shapes.add_picture(str(charts["models"]), Inches(rx + 0.16), Inches(11.34), width=Inches(7.30), height=Inches(2.56))
    slide.shapes.add_picture(str(charts["ablation"]), Inches(rx + 0.16), Inches(13.96), width=Inches(7.30), height=Inches(2.40))

    best_manual = m3_summary["models"][best_model]["test_manual"]
    best_auto = m3_summary["models"][best_model]["test_auto"]
    _add_rect(slide, rx + 0.16, 16.44, 7.30, 0.012, HAIRLINE, line=None)
    _add_clean_list(
        slide, rx + 0.16, 16.54, cw - 0.32, 1.52,
        [
            ("Kết quả trên tập Test cố định (|Q| = 373 cặp khớp)", f"Theo Q&A M3 (|Q| chỉ gồm mục có đích arXiv), LightGBM Ranker đạt MRR@5 = {fmt_dec_vi(best_test['mrr_at_5_positive_only'], 4)} và Recall@1 = 100% trên cả Test-Manual (231 mục) lẫn Test-Auto (142 mục), kể cả khi ẩn ID/DOI (nếu chia toàn bảng 540 dòng bằng 0,6907: Manual 0,8885; Auto 0,5071)."),
            ("Kiểm định suy giảm tiêu đề .bbl (S2, S3 và 5-Fold CV)", f"Khi ẩn hoàn toàn tiêu đề trên Test (S3), LightGBM đạt MRR@5 = {fmt_dec_vi(s3_best_pos, 4)} (Recall@1 = 97,32% so với 80,97% của Heuristic, tăng +0,1037). Trên 5-Fold CV Manual (|Q| = 1.003), A3 đủ 25 đặc trưng có ngữ cảnh M2 đạt cao nhất (0,9781; Recall@1 = 96,05%)."),
        ],
        font_size=9.85,
        space_after=4.8,
        line_spacing=1.18,
    )

    # --- Mục 6 (Phải dưới: 18.34 -> 22.66, h = 4.32 in) ---
    _, h6 = _add_section_box(slide, rx, 18.34, cw, 4.32, "6. Phân tích lỗi và kết luận")
    headers.append(h6)
    card_bounds.append(("S6", rx, 18.34, rx + cw, 22.66))

    _add_clean_list(
        slide, rx + 0.16, 18.92, cw - 0.32, 3.58,
        [
            ("Phạm vi phủ arXiv và lý do MRR@5 chuẩn đạt 1,0000", "Trong 540 mục của tập Test có 373 mục mang đích arXiv (231/260 Manual, 142/280 Auto) và 167 mục (30,93%) là sách hoặc bài ngoài arXiv được để null rồi loại khỏi |Q| theo Q&A M3. Nhóm bổ sung kiểm định ẩn ID/tiêu đề (S1, S2, S3) để phân tách năng lực thực giữa các mô hình."),
            ("Các trường hợp gây nhầm lẫn khi thiếu tiêu đề", "Trong thử nghiệm ẩn tiêu đề trên tập Test, chỉ có 10/373 mục (2,68%) không xếp hạng 1 do ba nguyên nhân thực tế: (1) hai bài cùng tác giả đầu và năm được trích dẫn gộp trong cùng lệnh \\cite{a,b}, (2) bài báo đổi tiêu đề hoàn toàn khi đăng tạp chí (5,4%), và (3) mục \\nocite{*} không xuất hiện trong văn bản (1,95%)."),
            ("Chuyển dịch độ quan trọng đặc trưng", "Khi đủ trường dữ liệu, hai đặc trưng vị trí tương đối trong tập ứng viên đóng góp 98,3% mức tăng thông tin (Gain) của LightGBM; khi thiếu tiêu đề, mô hình tự động dựa vào họ tác giả, độ trễ năm có dấu và độ tương đồng câu trích dẫn từ cây M2."),
            ("Tính tái lập và tuân thủ quy định", "Toàn bộ hệ thống chỉ sử dụng các thuật toán học máy truyền thống (không dùng LLM hoặc mô hình ngôn ngữ tiền huấn luyện), có kiểm thử tự động trên GitHub Actions, báo cáo thực thi động trên Jupyter Book và dữ liệu mở trên Hugging Face."),
        ],
        font_size=10.35,
        space_after=5.6,
        line_spacing=1.20,
    )

    # ===== CHÂN TRANG ĐƠN GIẢN (y = 22.84, h = 0.546 in) =====
    _add_rect(slide, 0.0, 22.84, A2_WIDTH_IN, A2_HEIGHT_IN - 22.84, NAVY)
    tb_f = slide.shapes.add_textbox(Inches(0.45), Inches(22.90), Inches(15.64), Inches(0.30))
    _lock_tf(tb_f.text_frame, left=0.02, right=0.02, top=0.01, bottom=0.01, anchor=MSO_ANCHOR.MIDDLE)
    pf = tb_f.text_frame.paragraphs[0]
    pf.alignment = PP_ALIGN.CENTER
    pf.text = "Đồ án Nhập môn Khoa học Dữ liệu (Chương trình Chuẩn)  |  Trường ĐH Khoa học Tự nhiên, ĐHQG-HCM  |  Khổ đứng A2 (420 x 594 mm)"
    pf.font.name = FONT_NAME
    pf.font.size = Pt(9.8)
    pf.font.color.rgb = HEADER_SUB

    output_pptx.parent.mkdir(parents=True, exist_ok=True)
    prs.save(str(output_pptx))

    check_prs = Presentation(str(output_pptx))
    geom = _verify_geometry(check_prs, card_bounds, headers)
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
    ap.add_argument("--output", type=Path, default=Path("build/poster/arXiv_Harvester_Poster_A2.pptx"))
    args = ap.parse_args()
    info = build_poster(m2_summary_path=args.m2_summary, m3_workspace=args.m3_workspace, output_pptx=args.output)
    print(json.dumps(info, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
