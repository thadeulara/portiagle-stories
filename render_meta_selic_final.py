#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
render_meta_selic_final.py
Le o JSON gerado por fetch_meta_selic.py (meta_selic_resultado.json, na
mesma pasta) e renderiza o PNG final do post de feed "Meta Selic" (Instagram,
1080x1080), no design ja validado com o usuario (identico ao ultimo mockup
aprovado em mockup_feed_formats.py - mesmas cores, fontes, brilho, grafico
de degrau achatado e centralizacao do numero grande).

So gera o PNG se houver decisao nova (nova_decisao=true no JSON de entrada) -
nunca reposta a mesma decisao de novo nem inventa dado. Se nao houver decisao
nova, o script encerra sem gerar nada (e imprime o motivo).

Uso:
    python3 fetch_meta_selic.py && python3 render_meta_selic_final.py
Gera, na mesma pasta deste script:
    meta_selic_<DD-MM-AAAA>.png
"""
import json
import sys
from datetime import datetime
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont

BASE_DIR = Path(__file__).resolve().parent
FONT_DIR = BASE_DIR / "fonts"
LOGO_PATH = BASE_DIR / "assets" / "logos" / "portiagle_azul.png"
RESULTADO_PATH = BASE_DIR / "meta_selic_resultado.json"

W = H = 1080
MARGIN = 116
CONTENT_W = W - 2 * MARGIN
CHART_MARGIN = 185
CHART_W = W - 2 * CHART_MARGIN

def MF(weight, size):
    return ImageFont.truetype(str(FONT_DIR / f"Montserrat-{weight}.ttf"), size)

# ---- paleta/design final aprovado (identico ao mockup_feed_formats.py) ----
BG = (236, 238, 242)
DIVIDER = (9, 25, 72, 35)
WHITE = (10, 22, 52)
FOOTER_COLOR = (94, 101, 118)
LINE_SILVER = (10, 22, 52)
SUPPORT_TXT = (90, 104, 140)
LABEL_GRAY = (115, 115, 115)     # #737373
SECTION_GRAY = (180, 180, 180)   # #b4b4b4
NUMBER_GRAY = (110, 118, 135)    # #b4bbc7 - datas do eixo X
VALUE_COLOR = (221, 221, 221)    # #dddddd
DIVIDER_GAP = 22
LABEL_LS = 2.5
NUMBER_WEIGHT = 200
TITLE_NUMBER_GAP = 120

# --------------------------------------------------------------------------
# drawing helpers (identicos ao mockup aprovado)
# --------------------------------------------------------------------------

def dotted_background(w, h):
    img = Image.new("RGB", (w, h), BG)
    overlay = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    od = ImageDraw.Draw(overlay)
    step = 46
    r = 1
    for yy in range(step, h, step):
        for xx in range(step, w, step):
            od.ellipse([xx - r, yy - r, xx + r, yy + r], fill=(9, 25, 72, 14))
    return Image.alpha_composite(img.convert("RGBA"), overlay).convert("RGB")

def add_radial_glow(img, cx, cy, radius, color, max_alpha, steps=60):
    overlay = Image.new("RGBA", img.size, (0, 0, 0, 0))
    od = ImageDraw.Draw(overlay)
    for i in range(steps, 0, -1):
        t = i / steps
        r = radius * t
        alpha = int(max_alpha * (1 - t) ** 2)
        if alpha <= 0:
            continue
        od.ellipse([cx - r, cy - r, cx + r, cy + r], fill=(*color, alpha))
    return Image.alpha_composite(img.convert("RGBA"), overlay).convert("RGB")

def text_w(draw, txt, font):
    b = draw.textbbox((0, 0), txt, font=font)
    return b[2] - b[0]

def text_h(draw, txt, font):
    b = draw.textbbox((0, 0), txt, font=font)
    return b[3] - b[1], b[1]

def center_text(draw, cx, y, txt, font, fill):
    w = text_w(draw, txt, font)
    draw.text((cx - w / 2, y), txt, font=font, fill=fill)

def ls_text(draw, x, y, txt, font, fill, ls=0):
    cx = x
    for ch in txt:
        draw.text((cx, y), ch, font=font, fill=fill)
        cx += text_w(draw, ch, font) + ls

COMMA_RATIO = 0.6

def _split_comma(text):
    parts, buf = [], ""
    for ch in text:
        if ch == ",":
            if buf:
                parts.append(("big", buf))
            parts.append(("comma", ","))
            buf = ""
        else:
            buf += ch
    if buf:
        parts.append(("big", buf))
    return parts

def mixed_number_width(draw, text, font_big, font_small):
    return sum(text_w(draw, seg, font_small if k == "comma" else font_big)
               for k, seg in _split_comma(text))

def fit_mixed_font(draw, txt, weight, max_w, start=120, floor=40, step=2):
    size = start
    while size > floor:
        big = MF(weight, size)
        small = MF(weight, max(int(size * COMMA_RATIO), 10))
        if mixed_number_width(draw, txt, big, small) <= max_w:
            return big, small
        size -= step
    return MF(weight, floor), MF(weight, max(int(floor * COMMA_RATIO), 10))

def draw_mixed_number_hq(img, x, y_top, text, weight, size, fill, align="left", supersample=4):
    tmp = Image.new("RGBA", (10, 10), (0, 0, 0, 0))
    tdraw = ImageDraw.Draw(tmp)
    big_size = size * supersample
    small_size = max(int(size * COMMA_RATIO), 10) * supersample
    font_big = MF(weight, big_size)
    font_small = MF(weight, small_size)
    total_w_big = mixed_number_width(tdraw, text, font_big, font_small)
    pad = supersample * 12
    canvas_h = int(big_size * 1.7)
    canvas = Image.new("RGBA", (int(total_w_big) + pad * 2, canvas_h), (0, 0, 0, 0))
    cdraw = ImageDraw.Draw(canvas)
    baseline_c = int(canvas_h * 0.72)
    cx = pad
    for kind, seg in _split_comma(text):
        f = font_small if kind == "comma" else font_big
        cdraw.text((cx, baseline_c), seg, font=f, fill=fill, anchor="ls")
        cx += text_w(cdraw, seg, f)
    bbox = canvas.getbbox()
    if bbox is None:
        return 0
    baseline_in_crop = baseline_c - bbox[1]
    canvas = canvas.crop(bbox)
    new_w = max(1, round(canvas.width / supersample))
    new_h = max(1, round(canvas.height / supersample))
    small_canvas = canvas.resize((new_w, new_h), Image.LANCZOS)
    baseline_small = baseline_in_crop / supersample
    orig_font_big = MF(weight, size)
    _, orig_top_big = text_h(tdraw, text.replace(",", "1"), orig_font_big)
    orig_ascent, _ = orig_font_big.getmetrics()
    baseline_final = y_top - orig_top_big + orig_ascent
    paste_y = int(round(baseline_final - baseline_small))
    if align == "right":
        paste_x = x - small_canvas.width
    elif align == "center":
        paste_x = x - small_canvas.width / 2
    else:
        paste_x = x
    img.paste(small_canvas, (int(round(paste_x)), paste_y), small_canvas)
    return small_canvas.width

def step_timeline_visual_top(draw, y0, h, points, val_font, depth, band_align):
    values = [p[1] for p in points]
    vmax = max(values)
    pad_top, pad_bottom = 44, 30
    plot_h = h - pad_top - pad_bottom
    band_h = plot_h * depth
    band_offset = (plot_h - band_h) * band_align
    top_py = y0 + pad_top + band_offset
    label_txt = next(lbl for (_, v, lbl) in points if v == vmax)
    _, top_offset = text_h(draw, label_txt, val_font)
    draw_y = top_py - 4 - 28
    return draw_y + top_offset

def draw_step_timeline(draw, x0, y0, w, h, points, val_font, date_font, depth=0.32, band_align=0.85):
    n = len(points)
    values = [p[1] for p in points]
    vmin, vmax = min(values), max(values)
    vrange = (vmax - vmin) or 1
    pad_top, pad_bottom = 44, 30
    plot_h = h - pad_top - pad_bottom
    band_h = plot_h * depth
    band_offset = (plot_h - band_h) * band_align
    inset = 14
    usable_w = w - 2 * inset
    step_x = usable_w / (n - 1) if n > 1 else 0

    coords = []
    for i, (_, val, _) in enumerate(points):
        t = (val - vmin) / vrange
        py = y0 + pad_top + band_offset + (1 - t) * band_h
        px = x0 + inset + i * step_x
        coords.append((px, py))

    path = [coords[0]]
    for i in range(1, len(coords)):
        prev_x, prev_y = coords[i - 1]
        cur_x, cur_y = coords[i]
        mid_x = (prev_x + cur_x) / 2
        path.append((mid_x, prev_y))
        path.append((mid_x, cur_y))
        path.append((cur_x, cur_y))
    draw.line(path, fill=LINE_SILVER, width=2)

    for i, ((px, py), (date_lbl, val, val_lbl)) in enumerate(zip(coords, points)):
        is_last = i == n - 1
        r = 5 if is_last else 4
        color = WHITE if is_last else LINE_SILVER
        draw.ellipse([px - r, py - r, px + r, py + r], fill=color, outline=BG, width=1)

        vw = text_w(draw, val_lbl, val_font)
        vx = min(max(px - vw / 2, x0), x0 + w - vw)
        draw.text((vx, py - r - 28), val_lbl, font=val_font, fill=WHITE if is_last else SUPPORT_TXT)

        dw = text_w(draw, date_lbl, date_font)
        dx = min(max(px - dw / 2, x0), x0 + w - dw)
        draw.text((dx, y0 + h - pad_bottom + 10), date_lbl, font=date_font, fill=NUMBER_GRAY)

# --------------------------------------------------------------------------

def build_meta_selic_post(data, out_path):
    img = dotted_background(W, H)
    draw = ImageDraw.Draw(img, "RGBA")

    label_font = MF(700, 15)
    section_font = MF(500, 30)
    label_h, _ = text_h(draw, data["label_linha"], label_font)
    section_h, section_top = text_h(draw, data["secao"], section_font)

    valor_lines = [data["valor_final"]]
    max_w = CONTENT_W - 40
    start_size = 170
    value_font, comma_font = fit_mixed_font(draw, valor_lines[0], NUMBER_WEIGHT, max_w, start=start_size, floor=80)
    val_heights = [text_h(draw, ln.replace(",", "1"), value_font)[0] for ln in valor_lines]
    value_block_h = sum(val_heights)

    logo_w = 289
    if LOGO_PATH.exists():
        logo_ratio = Image.open(LOGO_PATH).size[1] / Image.open(LOGO_PATH).size[0]
        logo_h = int(logo_w * logo_ratio)
    else:
        logo_h = 40

    logo_top = 108
    logo_bottom = logo_top + logo_h
    label_y = logo_bottom + 60
    divider1_y = label_y + label_h + DIVIDER_GAP
    section_ink_top = divider1_y + 1 + DIVIDER_GAP
    section_y = section_ink_top - section_top

    nominal_number_y = section_ink_top + section_h + TITLE_NUMBER_GAP
    nominal_number_bottom = nominal_number_y + value_block_h

    footer_font = MF(400, 16)
    footer_h, _ = text_h(draw, data["rodape"], footer_font)
    fixed_tail = 1 + 26 + footer_h + 70

    gap_before_chart = 24
    gap_after_chart = 80
    chart_h = max(H - nominal_number_bottom - gap_before_chart - gap_after_chart - fixed_tail, 150)

    chart_y = nominal_number_bottom + gap_before_chart
    divider2_y = chart_y + chart_h + gap_after_chart
    footer_y = divider2_y + 1 + 26

    chart_visual_top = step_timeline_visual_top(draw, chart_y, chart_h, data["pontos"], MF(500, 19), depth=0.32, band_align=0.85)
    available_span = chart_visual_top - (section_ink_top + section_h)
    number_y = section_ink_top + section_h + (available_span - value_block_h) / 2
    number_center_y = number_y + value_block_h / 2

    img = add_radial_glow(img, W / 2, number_center_y, 480, (255, 255, 255), 30)
    draw = ImageDraw.Draw(img, "RGBA")

    if LOGO_PATH.exists():
        logo = Image.open(LOGO_PATH).convert("RGBA")
        logo_resized = logo.resize((logo_w, logo_h), Image.LANCZOS)
        img.paste(logo_resized, (int(W / 2 - logo_w / 2), logo_top), logo_resized)

    ls_text(draw, MARGIN, label_y, data["label_linha"], label_font, LABEL_GRAY, ls=LABEL_LS)
    draw.line([(MARGIN, divider1_y), (W - MARGIN, divider1_y)], fill=DIVIDER, width=1)
    ls_text(draw, MARGIN, section_y, data["secao"], section_font, SECTION_GRAY, ls=4)

    draw_mixed_number_hq(img, W / 2, number_y, valor_lines[0], NUMBER_WEIGHT, value_font.size, VALUE_COLOR, align="center")
    draw = ImageDraw.Draw(img, "RGBA")

    val_font = MF(500, 19)
    date_font = MF(400, 16)
    draw_step_timeline(draw, CHART_MARGIN, chart_y, CHART_W, chart_h, data["pontos"], val_font, date_font, depth=0.32, band_align=0.85)

    draw.line([(MARGIN, divider2_y), (W - MARGIN, divider2_y)], fill=DIVIDER, width=1)
    center_text(draw, W / 2, footer_y, data["rodape"], footer_font, FOOTER_COLOR)

    img.save(out_path)
    content_bottom = footer_y + footer_h
    return content_bottom, H - content_bottom


def main():
    if not RESULTADO_PATH.exists():
        print(f"ERRO: {RESULTADO_PATH} nao encontrado - rode fetch_meta_selic.py primeiro.")
        sys.exit(1)

    resultado = json.loads(RESULTADO_PATH.read_text(encoding="utf-8"))

    if resultado.get("warnings"):
        print(f"{len(resultado['warnings'])} aviso(s) do fetch:")
        for w in resultado["warnings"]:
            print(f"  - {w}")

    if not resultado.get("nova_decisao"):
        print("Sem decisao nova do Copom ainda - nada a gerar. "
              f"(ultima decisao conhecida: {resultado.get('decisao_data')} -> {resultado.get('valor_atual')})")
        sys.exit(0)

    pontos = [tuple(p) for p in resultado["pontos"]]
    data = {
        "label_linha": f"DECISÃO COPOM  -  {resultado['decisao_data']}",
        "secao": "TAXA SELIC",
        "valor_final": resultado["valor_atual"],
        "pontos": pontos,
        "rodape": "Fonte: Banco Central do Brasil",
    }

    d = datetime.strptime(resultado["decisao_data_iso"], "%Y-%m-%d")
    # a arte final fica "solta" na raiz de Automação Stories (um nível acima
    # desta pasta "Configurações Gerais", onde ficam scripts/dados/config)
    out_path = BASE_DIR.parent / f"meta_selic_{d.strftime('%d-%m-%Y')}.png"

    content_bottom, margin = build_meta_selic_post(data, str(out_path))
    print(f"PNG gerado: {out_path}")
    print(f"Conteúdo termina em y={content_bottom:.0f} (margem até a borda: {margin:.0f}px, especificado: 70px)")


if __name__ == "__main__":
    main()
