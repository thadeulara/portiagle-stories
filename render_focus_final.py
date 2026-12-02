#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
render_focus_final.py
Le o JSON gerado por fetch_focus.py (focus_resultado.json, na mesma pasta) e
renderiza o PNG do Boletim Focus no design final aprovado:
- fundo #09101d, Montserrat real, logo real (mesma identidade do Fechamento)
- cards full-width, um por indicador, ordem: IPCA, Selic, PIB, Câmbio
- cada card: nome à esquerda, tag de tendência à direita (seta + palavra +
  cor), duas colunas de valor (ano atual / ano seguinte) com divisor central
- safe zone oficial: 125px topo, 161px base — com margem confortável (não
  encostar no limite)

Uso:
    python3 render_focus_final.py [caminho_json] [caminho_saida_png]
Padrao: le "focus_resultado.json" e salva "focus_<DD-MM-AAAA>.png" na mesma
pasta deste script.
"""
import json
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
FOOTER_COLOR = (130, 137, 152)
GREEN = (18, 150, 100)
RED = (200, 50, 60)
YELLOW = (190, 140, 20)

TREND_STYLE = {
    "alta":    (GREEN, "up",   "Alta"),
    "queda":   (RED,   "down", "Queda"),
    "estavel": (YELLOW,"flat", "Estável"),
}

# --------------------------------------------------------------------------
# formatting helpers
# --------------------------------------------------------------------------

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

def triangle(draw, cx, cy, size, direction="up", fill=GREEN):
    if direction == "up":
        pts = [(cx, cy - size), (cx - size, cy + size), (cx + size, cy + size)]
    elif direction == "down":
        pts = [(cx, cy + size), (cx - size, cy - size), (cx + size, cy - size)]
    else:
        draw.line([(cx - size, cy), (cx + size, cy)], fill=fill, width=4)
        return
    draw.polygon(pts, fill=fill)

# --------------------------------------------------------------------------

def build_image(data_json, out_path):
    indicadores = data_json["indicadores"]
    data_ref = data_json["data_referencia"]

    MARGIN = 80
    CONTENT_W = W - 2 * MARGIN
    CARD_H = 210
    CARD_GAP_Y = 40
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
    y += 100

    title_font = MF(300, 52)
    subtitle_font = MF(400, 26)
    center_text(draw, W / 2, y, "Boletim Focus", title_font, WHITE, letter_spacing=0.5)
    y += 64
    center_text(draw, W / 2, y, fmt_date_pt(data_ref), subtitle_font, MUTED)
    y += 34 + 60

    draw.line([(MARGIN, y), (W - MARGIN, y)], fill=DIVIDER, width=1)
    y += 50

    section_font = MF(600, 22)
    caption_font = MF(400, 19)
    ls_text(draw, MARGIN, y, "PROJEÇÕES DE MERCADO", section_font, MUTED, letter_spacing=2)
    ls_text(draw, W - MARGIN, y + 1, "vs. semana anterior", caption_font, MUTED, anchor_right=True)
    y += 64

    label_font = MF(500, 22)
    year_font = MF(500, 20)
    value_font = MF(400, 46)
    trend_font = MF(600, 18)

    def draw_trend_badge(right_x, y, tendencia):
        """Selo de tendência (seta + palavra) de UMA coluna/ano, ancorado
        pela direita em right_x. Cada coluna tem o seu - nunca uma seta so
        para o card inteiro, porque os dois anos podem divergir."""
        color, direction, word = TREND_STYLE.get(tendencia, (MUTED, "flat", "Sem histórico"))
        w = text_w(draw, word, trend_font)
        text_x = right_x - w
        if tendencia in TREND_STYLE:
            triangle(draw, text_x - 13, y + 9, 6, direction, fill=color)
        draw.text((text_x, y), word, font=trend_font, fill=color)

    def draw_focus_card(x0, y0, nome, ano1, valor1, tend1, ano2, valor2, tend2):
        x1 = x0 + CONTENT_W
        y1 = y0 + CARD_H
        rounded_rect(draw, [x0, y0, x1, y1], RADIUS, fill=CARD_BG, outline=CARD_BORDER, width=1)
        pad = 34
        tx = x0 + pad
        ty = y0 + pad
        ls_text(draw, tx, ty, nome, label_font, MUTED, letter_spacing=1.5)

        row_y = ty + 54
        col1_x = tx
        mid_x = x0 + CONTENT_W / 2
        col2_text_x = mid_x + pad - 4

        v1 = valor1 if valor1 is not None else "—"
        v2 = valor2 if valor2 is not None else "—"

        ls_text(draw, col1_x, row_y, ano1, year_font, MUTED, letter_spacing=1)
        draw_trend_badge(mid_x - 20, row_y, tend1)
        draw.text((col1_x, row_y + 30), v1, font=value_font, fill=WHITE)

        draw.line([(mid_x, row_y - 6), (mid_x, y1 - pad)], fill=(9, 25, 72, 35), width=1)

        ls_text(draw, col2_text_x, row_y, ano2, year_font, MUTED, letter_spacing=1)
        draw_trend_badge(x1 - pad, row_y, tend2)
        draw.text((col2_text_x, row_y + 30), v2, font=value_font, fill=WHITE)

    for i, ind in enumerate(indicadores):
        y0 = y + i * (CARD_H + CARD_GAP_Y)
        draw_focus_card(
            MARGIN, y0,
            ind["nome"],
            ind["ano_atual"]["ano"], ind["ano_atual"]["valor"], ind["ano_atual"].get("tendencia"),
            ind["ano_seguinte"]["ano"], ind["ano_seguinte"]["valor"], ind["ano_seguinte"].get("tendencia"),
        )

    y += len(indicadores) * CARD_H + (len(indicadores) - 1) * CARD_GAP_Y
    y += 60

    draw.line([(MARGIN, y), (W - MARGIN, y)], fill=DIVIDER, width=1)
    y += 40

    footer_font = MF(400, 19)
    footer_txt = f"{data_json.get('rodape', 'Projeções de mercado · Boletim Focus, Banco Central do Brasil')} · {fmt_date_br(data_ref)}"
    center_text(draw, W / 2, y, footer_txt, footer_font, FOOTER_COLOR)

    footer_h, _ = text_h(draw, footer_txt, footer_font)
    content_bottom = y + footer_h
    img.save(out_path)
    return content_bottom


def main():
    json_path = Path(sys.argv[1]) if len(sys.argv) > 1 else BASE_DIR / "focus_resultado.json"
    data = json.loads(json_path.read_text(encoding="utf-8"))
    data_ref = data["data_referencia"]
    d = datetime.strptime(data_ref, "%Y-%m-%d")
    default_name = f"focus_{d.strftime('%d-%m-%Y')}.png"
    # a arte final fica "solta" na raiz de Automação Stories (um nível acima
    # desta pasta "Configurações Gerais", onde ficam scripts/dados/config)
    out_path = Path(sys.argv[2]) if len(sys.argv) > 2 else BASE_DIR.parent / default_name

    content_bottom = build_image(data, str(out_path))

    print(f"PNG gerado: {out_path}")
    print(f"Conteúdo termina em y={content_bottom} (limite seguro: {SAFE_BOTTOM})")
    if content_bottom > SAFE_BOTTOM:
        print("AVISO: conteúdo passou do limite da safe zone inferior — revisar espaçamentos.")
    margem = SAFE_BOTTOM - content_bottom
    print(f"Margem até o limite seguro: {margem}px")

    warnings = data.get("warnings", [])
    if warnings:
        print(f"\n{len(warnings)} aviso(s) do fetch:")
        for w in warnings:
            print(f"  - {w}")
    else:
        print("\nNenhum aviso do fetch (fetch_focus.py).")


if __name__ == "__main__":
    main()
