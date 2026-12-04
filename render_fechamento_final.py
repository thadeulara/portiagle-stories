#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
render_fechamento_final.py
Le o JSON gerado por fetch_fechamento_completo.py (fechamento_completo_resultado.json,
na mesma pasta) e renderiza o PNG do Fechamento de Mercado no design final aprovado:
- fundo #09101d
- 4 cards de Indices e Moedas (IBOVESPA, S&P 500, DOLAR, BITCOIN -- NASDAQ fica de
  fora da peca por decisao de design, mesmo estando no JSON de dados)
- 2 cards de Acoes (Maiores Altas / Maiores Baixas, 3+3), titulo esquerda caixa alta
- logo real em assets/logos/portiagle_azul.png
- safe zone oficial: 125px topo, 161px base (rodape pode ficar fora da safe zone)

Uso:
    python3 render_fechamento_final.py [caminho_json] [caminho_saida_png]
Padrao: le "fechamento_completo_resultado.json" e salva
    "fechamento_<DD-MM-AAAA>.png" na mesma pasta deste script.
"""
import json
import math
import sys
from datetime import datetime
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont

BASE_DIR = Path(__file__).resolve().parent
FONT_DIR = BASE_DIR / "fonts"
LOGO_PATH = BASE_DIR / "assets" / "logos" / "portiagle_azul.png"

W, H = 1080, 1920
SAFE_TOP = 125
SAFE_BOTTOM = H - 161

MESES = ["janeiro", "fevereiro", "março", "abril", "maio", "junho", "julho",
          "agosto", "setembro", "outubro", "novembro", "dezembro"]

def MF(weight, size):
    return ImageFont.truetype(str(FONT_DIR / f"Montserrat-{weight}.ttf"), size)

BG = (236, 238, 242)
CARD_BG = (255, 255, 255)
CARD_BORDER = (9, 25, 72, 30)
DIVIDER = (9, 25, 72, 35)
WHITE = (10, 22, 52)
MUTED = (110, 118, 135)
MUTED_SOFT = (95, 106, 130)
GREEN = (18, 150, 100)
RED = (200, 50, 60)
FOOTER_COLOR = (130, 137, 152)
PCT_SIZE = 32

# --------------------------------------------------------------------------
# formatting helpers
# --------------------------------------------------------------------------

def fmt_thousands_int(v):
    return f"{round(v):,}".replace(",", ".")

def fmt_price_brl(v):
    s = f"{v:,.2f}"
    s = s.replace(",", "X").replace(".", ",").replace("X", ".")
    return f"R$ {s}"

def fmt_pct(v):
    sign = "+" if v >= 0 else "−"
    return f"{sign}{abs(v):.2f}%"

def fmt_date_pt(iso_date):
    d = datetime.strptime(iso_date, "%Y-%m-%d")
    return f"{d.day} de {MESES[d.month - 1]} de {d.year}"

def fmt_date_br(iso_date):
    d = datetime.strptime(iso_date, "%Y-%m-%d")
    return d.strftime("%d/%m/%Y")

# --------------------------------------------------------------------------
# drawing helpers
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

def rounded_rect(draw, box, radius, fill=None, outline=None, width=1):
    draw.rounded_rectangle(box, radius=radius, fill=fill, outline=outline, width=width)

def text_w(draw, txt, font):
    b = draw.textbbox((0, 0), txt, font=font)
    return b[2] - b[0]

def text_h(draw, txt, font):
    b = draw.textbbox((0, 0), txt, font=font)
    return b[3] - b[1], b[1]

def center_text(draw, cx, y, txt, font, fill, letter_spacing=0):
    if letter_spacing == 0:
        w = text_w(draw, txt, font)
        draw.text((cx - w / 2, y), txt, font=font, fill=fill)
        return
    widths = [text_w(draw, ch, font) for ch in txt]
    total_w = sum(widths) + letter_spacing * (len(txt) - 1)
    x = cx - total_w / 2
    for ch, cw in zip(txt, widths):
        draw.text((x, y), ch, font=font, fill=fill)
        x += cw + letter_spacing

def ls_text(draw, x, y, txt, font, fill, letter_spacing=0, anchor_right=False):
    if letter_spacing == 0:
        if anchor_right:
            w = text_w(draw, txt, font)
            draw.text((x - w, y), txt, font=font, fill=fill)
        else:
            draw.text((x, y), txt, font=font, fill=fill)
        return text_w(draw, txt, font)
    widths = [text_w(draw, ch, font) for ch in txt]
    total_w = sum(widths) + letter_spacing * (len(txt) - 1)
    start = x - total_w if anchor_right else x
    cx = start
    for ch, cw in zip(txt, widths):
        draw.text((cx, y), ch, font=font, fill=fill)
        cx += cw + letter_spacing
    return total_w

def triangle(draw, cx, cy, size, up=True, fill=GREEN):
    if up:
        pts = [(cx, cy - size), (cx - size, cy + size), (cx + size, cy + size)]
    else:
        pts = [(cx, cy + size), (cx - size, cy - size), (cx + size, cy - size)]
    draw.polygon(pts, fill=fill)

# --------------------------------------------------------------------------

def build_image(data_json, out_path):
    campos = data_json["campos"]
    data_ref = data_json["data_referencia"]

    ibov = campos["ibovespa"]
    sp500 = campos["sp500"]
    dolar = campos["dolar"]
    btc = campos["bitcoin"]
    altas_raw = campos["altas_baixas"]["maiores_altas_ibov"][:3]
    baixas_raw = campos["altas_baixas"]["maiores_baixas_ibov"][:3]

    indices = [
        ("IBOVESPA", fmt_thousands_int(ibov["preco"]), fmt_pct(ibov["variacao_pct"]), ibov["variacao_pct"] >= 0),
        ("S&P 500", fmt_thousands_int(sp500["preco"]), fmt_pct(sp500["variacao_pct"]), sp500["variacao_pct"] >= 0),
        ("DÓLAR" if dolar.get("tipo") == "comercial" else "DÓLAR PTAX", fmt_price_brl(dolar["preco"]), fmt_pct(dolar["variacao_pct"]), dolar["variacao_pct"] >= 0),
        ("BITCOIN (24/7)", f'US$ {fmt_thousands_int(btc["preco"])}', fmt_pct(btc["variacao_pct"]), btc["variacao_pct"] >= 0),
    ]
    altas = [(r["ticker"], fmt_price_brl(r["preco"]), fmt_pct(r["variacao_pct"])) for r in altas_raw]
    baixas = [(r["ticker"], fmt_price_brl(r["preco"]), fmt_pct(r["variacao_pct"])) for r in baixas_raw]

    MARGIN = 80
    CONTENT_W = W - 2 * MARGIN
    CARD_GAP_X = 48
    CARD_GAP_Y = 66
    CARD_W = (CONTENT_W - CARD_GAP_X) / 2
    CARD_H = 158
    RADIUS = 22

    img = dotted_background(W, H)
    draw = ImageDraw.Draw(img, "RGBA")

    y = SAFE_TOP + 90

    if LOGO_PATH.exists():
        logo = Image.open(LOGO_PATH).convert("RGBA")
        logo_target_w = 520
        ratio = logo.height / logo.width
        logo_target_h = int(logo_target_w * ratio)
        logo_resized = logo.resize((logo_target_w, logo_target_h), Image.LANCZOS)
        logo_x = int(W / 2 - logo_target_w / 2)
        img.paste(logo_resized, (logo_x, y), logo_resized)
        y += logo_target_h
    else:
        y += 80
    y += 90

    title_font = MF(300, 52)
    subtitle_font = MF(400, 26)
    center_text(draw, W / 2, y, "Fechamento de Mercado", title_font, WHITE, letter_spacing=0.5)
    y += 64
    center_text(draw, W / 2, y, fmt_date_pt(data_ref), subtitle_font, MUTED)
    y += 34 + 60

    draw.line([(MARGIN, y), (W - MARGIN, y)], fill=DIVIDER, width=1)
    y += 60

    section_font = MF(600, 22)
    ls_text(draw, MARGIN, y, "ÍNDICES E MOEDAS", section_font, MUTED, letter_spacing=2)
    y += 70

    label_font = MF(500, 21)
    value_font = MF(400, 38)
    pct_font = MF(600, PCT_SIZE)

    def draw_card(x0, y0, label, value, pct, up):
        x1 = x0 + CARD_W
        y1 = y0 + CARD_H
        rounded_rect(draw, [x0, y0, x1, y1], RADIUS, fill=CARD_BG, outline=CARD_BORDER, width=1)
        tx = x0 + 34
        ty = y0 + 28
        ls_text(draw, tx, ty, label, label_font, MUTED, letter_spacing=1.3)
        ty += 42
        vh, vtop = text_h(draw, value, value_font)
        ph, ptop = text_h(draw, pct, pct_font)
        baseline_h = max(vh, ph)
        draw.text((tx, ty - vtop + (baseline_h - vh) / 2), value, font=value_font, fill=WHITE)
        color = GREEN if up else RED
        pct_w = text_w(draw, pct, pct_font)
        right_x = x1 - 34
        pct_x = right_x - pct_w
        pct_y = ty - ptop + (baseline_h - ph) / 2
        triangle(draw, pct_x - 18, ty + baseline_h / 2, 8, up=up, fill=color)
        draw.text((pct_x, pct_y), pct, font=pct_font, fill=color)

    col_x = [MARGIN, MARGIN + CARD_W + CARD_GAP_X]
    row = 0
    col = 0
    for label, value, pct, up in indices:
        x0 = col_x[col]
        y0 = y + row * (CARD_H + CARD_GAP_Y)
        draw_card(x0, y0, label, value, pct, up)
        col += 1
        if col > 1:
            col = 0
            row += 1

    n_rows = math.ceil(len(indices) / 2)
    y += n_rows * CARD_H + (n_rows - 1) * CARD_GAP_Y
    y += 74

    draw.line([(MARGIN, y), (W - MARGIN, y)], fill=DIVIDER, width=1)
    y += 58

    ls_text(draw, MARGIN, y, "AÇÕES", section_font, MUTED, letter_spacing=2)
    y += 60

    ticker_font = MF(500, 26)
    acoes_pct_size = 28
    price_font = MF(400, acoes_pct_size)
    row_pct_font = MF(600, acoes_pct_size)

    AC_PAD_X = 34
    AC_PAD_TOP = 28
    title_gap = 46
    line_gap = 20
    entry_gap = 46
    AC_PAD_BOTTOM = 26

    ticker_h, ticker_top = text_h(draw, "HAPV3", ticker_font)
    price_pct_h, _ = text_h(draw, "R$ 0,00", price_font)
    entry_h = ticker_h + line_gap + price_pct_h
    entry_stride = entry_h + entry_gap

    title_h, title_top = text_h(draw, "MAIORES ALTAS", label_font)
    n_entries = 3
    AC_CARD_H = int(AC_PAD_TOP + title_h + title_gap + n_entries * entry_h + (n_entries - 1) * entry_gap + AC_PAD_BOTTOM)

    def draw_acoes_card(x0, y0, title, rows, color):
        x1 = x0 + CARD_W
        y1 = y0 + AC_CARD_H
        rounded_rect(draw, [x0, y0, x1, y1], RADIUS, fill=CARD_BG, outline=CARD_BORDER, width=1)
        tx = x0 + AC_PAD_X
        px1 = x1 - AC_PAD_X
        ty = y0 + AC_PAD_TOP
        ls_text(draw, tx, ty, title.upper(), label_font, MUTED, letter_spacing=1.3)
        ry = ty + title_h + title_gap
        for ticker, price, pct in rows:
            th, ttop = text_h(draw, ticker, ticker_font)
            draw.text((tx, ry - ttop), ticker, font=ticker_font, fill=WHITE)
            line2_y = ry + ticker_h + line_gap
            ph, ptop = text_h(draw, price, price_font)
            pph, pptop = text_h(draw, pct, row_pct_font)
            line2_ref_h = max(ph, pph)
            py = line2_y + (line2_ref_h - ph) / 2 - ptop
            pcty = line2_y + (line2_ref_h - pph) / 2 - pptop
            draw.text((tx, py), price, font=price_font, fill=MUTED)
            pct_w = text_w(draw, pct, row_pct_font)
            draw.text((px1 - pct_w, pcty), pct, font=row_pct_font, fill=color)
            ry += entry_stride

    draw_acoes_card(col_x[0], y, "Maiores Altas", altas, GREEN)
    draw_acoes_card(col_x[1], y, "Maiores Baixas", baixas, RED)

    y += AC_CARD_H
    y += 74

    draw.line([(MARGIN, y), (W - MARGIN, y)], fill=DIVIDER, width=1)
    y += 58

    footer_font = MF(400, 19)
    footer_txt = f"Fechamento B3 e mercados internacionais · {fmt_date_br(data_ref)} · brapi.dev / BCB"
    center_text(draw, W / 2, y, footer_txt, footer_font, FOOTER_COLOR)

    footer_h, _ = text_h(draw, footer_txt, footer_font)
    content_bottom = y + footer_h
    img.save(out_path)
    return content_bottom


def main():
    json_path = Path(sys.argv[1]) if len(sys.argv) > 1 else BASE_DIR / "fechamento_completo_resultado.json"
    data = json.loads(json_path.read_text(encoding="utf-8"))
    data_ref = data["data_referencia"]
    d = datetime.strptime(data_ref, "%Y-%m-%d")
    default_name = f"fechamento_{d.strftime('%d-%m-%Y')}.png"
    # a arte final fica "solta" na raiz de Automação Stories (um nível acima
    # desta pasta "Configurações Gerais", onde ficam scripts/dados/config)
    out_path = Path(sys.argv[2]) if len(sys.argv) > 2 else BASE_DIR.parent / default_name

    content_bottom = build_image(data, str(out_path))

    print(f"PNG gerado: {out_path}")
    print(f"Conteúdo termina em y={content_bottom} (limite seguro: {SAFE_BOTTOM})")
    if content_bottom > SAFE_BOTTOM:
        print("AVISO: conteúdo passou do limite da safe zone inferior — revisar espaçamentos.")

    warnings = data.get("warnings", [])
    if warnings:
        print(f"\n{len(warnings)} aviso(s) de trava de segurança:")
        for w in warnings:
            print(f"  - {w}")
    else:
        print("\nNenhum aviso de trava de segurança.")


if __name__ == "__main__":
    main()
