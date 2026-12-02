#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Story "Decisão do Fed" (1080x1920) - mesmo layout da Decisão do Copom,
com detalhe da bandeira dos EUA. Dois temas: escuro (padrão) e claro (cinza + azul)."""
import sys
from PIL import Image, ImageDraw
import render_meta_selic_final as R
from render_focus_final import rounded_rect, text_w, text_h, center_text, ls_text, triangle, MF

W, H = 1080, 1920
SAFE_TOP = 125
MESES = ["janeiro", "fevereiro", "março", "abril", "maio", "junho", "julho",
         "agosto", "setembro", "outubro", "novembro", "dezembro"]
US_RED = (178, 34, 52)
US_BLUE = (60, 59, 110)

TEMAS = {
    "escuro": dict(
        bg=(9, 16, 29), dot=(255, 255, 255, 8), card=(16, 26, 46), border=(255, 255, 255, 58),
        divider=(255, 255, 255, 30), title=(255, 255, 255), muted=(128, 141, 168), footer=(104, 116, 142),
        big=(235, 238, 244), small_val=(184, 192, 207), line=(196, 201, 212), point_last=(255, 255, 255),
        support=(139, 147, 163), axis=(180, 187, 199), stripe_white=(255, 255, 255, 22), stripe_red=(178, 34, 52, 70),
        canton=(60, 59, 110, 120), star=(255, 255, 255, 120),
        logo="assets/logos/Portiagle Necton 01.png",
        green=(61, 219, 158), red=(250, 114, 120), yellow=(230, 196, 100), badge_alpha=28),
    "claro": dict(
        bg=(236, 238, 242), dot=(9, 25, 72, 14), card=(255, 255, 255), border=(9, 25, 72, 30),
        divider=(9, 25, 72, 35), title=(10, 22, 52), muted=(110, 118, 135), footer=(130, 137, 152),
        big=(10, 22, 52), small_val=(10, 22, 52), line=(10, 22, 52), point_last=(10, 22, 52),
        support=(90, 104, 140), axis=(110, 118, 135), stripe_white=(255, 255, 255, 255), stripe_red=(178, 34, 52, 60),
        canton=(9, 25, 72, 200), star=(255, 255, 255, 230),
        logo="assets/logos/portiagle_azul.png",
        green=(18, 150, 100), red=(200, 50, 60), yellow=(190, 140, 20), badge_alpha=22),
}

D = {  # Fed - reunião de 28/10/2026 (dados reais)
    "reuniao": (2026, 10, 28),
    "faixa": ("3,75%", "4,00%"), "atual": 4.00, "anterior": 4.00,
    "pontos": [("29/04", 3.75, "3,50–3,75%"), ("17/06", 3.75, "3,50–3,75%"), ("29/07", 3.75, "3,50–3,75%"),
               ("16/09", 4.00, "3,75–4,00%"), ("28/10", 4.00, "3,75–4,00%")],
    "proxima": "09/12/2026",
    "selic": 13.75,
}


def bg_img(t):
    img = Image.new("RGB", (W, H), t["bg"])
    ov = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    od = ImageDraw.Draw(ov)
    for yy in range(46, H, 46):
        for xx in range(46, W, 46):
            od.ellipse([xx - 1, yy - 1, xx + 1, yy + 1], fill=t["dot"])
    return Image.alpha_composite(img.convert("RGBA"), ov).convert("RGB")


def star(draw, cx, cy, r, fill):
    import math
    pts = []
    for i in range(10):
        ang = -math.pi / 2 + i * math.pi / 5
        rr = r if i % 2 == 0 else r * 0.42
        pts.append((cx + rr * math.cos(ang), cy + rr * math.sin(ang)))
    draw.polygon(pts, fill=fill)


def flag_band(img, t, y0=0, h=96):
    """Faixa da bandeira no topo: listras finas + cantão azul com estrelas."""
    ov = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    od = ImageDraw.Draw(ov)
    n = 7
    sh = h / n
    for i in range(n):
        od.rectangle([0, y0 + i * sh, W, y0 + (i + 1) * sh],
                     fill=t["stripe_red"] if i % 2 == 0 else (t["stripe_white"] if t is TEMAS["claro"] else (0, 0, 0, 0)))
    cw = 300
    od.rectangle([0, y0, cw, y0 + h], fill=t["canton"])
    for row in range(3):
        for col in range(6):
            off = 23 if row % 2 else 0
            x = 26 + col * 46 + off
            if x > cw - 14:
                continue
            star(od, x, y0 + 18 + row * 30, 7, t["star"])
    # degradê para sumir suavemente
    fade = Image.new("L", (W, H), 0)
    fd = ImageDraw.Draw(fade)
    for yy in range(int(y0), int(y0 + h)):
        fd.line([(0, yy), (W, yy)], fill=255)
    for xx in range(W):
        a = int(255 * max(0.0, 1 - max(0, xx - 380) / 700))
        fd.line([(xx, y0), (xx, y0 + h)], fill=a)
    ov.putalpha(Image.composite(ov.getchannel("A"), Image.new("L", (W, H), 0), fade))
    return Image.alpha_composite(img.convert("RGBA"), ov).convert("RGB")


def card_flag(img, t, tema, x0, y0, w, h):
    """Listras dos EUA no lado direito do card (somem para a esquerda) + cantão com estrelas no canto superior direito."""
    ov = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    od = ImageDraw.Draw(ov)
    n = 13
    sh = h / n
    for i in range(n):
        if i % 2 == 0:
            od.rectangle([x0, y0 + i * sh, x0 + w, y0 + (i + 1) * sh], fill=(178, 34, 52, 255))
    cw, chh = 190, sh * 4
    od.rectangle([x0 + w - cw, y0, x0 + w, y0 + chh], fill=(60, 59, 110, 255) if tema == "escuro" else (20, 50, 130, 255))
    for row in range(3):
        for col in range(5):
            off = 18 if row % 2 else 0
            sx = x0 + w - cw + 22 + col * 36 + off
            if sx > x0 + w - 14:
                continue
            star(od, sx, y0 + 20 + row * 32, 6, (255, 255, 255, 255))
    # máscara: só o card (cantos arredondados) e degradê da direita para a esquerda
    mask = Image.new("L", (W, H), 0)
    md = ImageDraw.Draw(mask)
    md.rounded_rectangle([x0, y0, x0 + w, y0 + h], 22, fill=255)
    grad = Image.new("L", (W, H), 0)
    gd = ImageDraw.Draw(grad)
    peak = 55 if tema == "escuro" else 34
    for xx in range(int(x0), int(x0 + w)):
        tt = (xx - (x0 + w * 0.45)) / (w * 0.55)
        gd.line([(xx, y0), (xx, y0 + h)], fill=int(peak * max(0.0, min(1.0, tt)) ** 1.6))
    from PIL import ImageChops
    alpha = ImageChops.multiply(ImageChops.multiply(ov.getchannel("A"), mask), grad)
    ov.putalpha(alpha)
    return Image.alpha_composite(img.convert("RGBA"), ov).convert("RGB")


def decisao(d, t):
    diff = round((d["atual"] - d["anterior"]) * 100)
    if diff == 0:
        return "MANTIDA", t["yellow"], "flat"
    pp = f"{abs(diff)/100:.2f}".replace(".", ",")
    return (f"CORTE DE {pp} P.P.", t["green"], "down") if diff < 0 else (f"ALTA DE {pp} P.P.", t["red"], "up")


def badge(draw, cx, y, d, t, size=24):
    txt, color, direc = decisao(d, t)
    f = MF(600, size)
    tw = sum(text_w(draw, ch, f) for ch in txt) + 1.5 * (len(txt) - 1)
    bw, bh = tw + 78, size + 30
    x0 = cx - bw / 2
    rounded_rect(draw, [x0, y, x0 + bw, y + bh], bh / 2, fill=(*color, t["badge_alpha"]), outline=(*color, 150), width=2)
    triangle(draw, x0 + 30, y + bh / 2, 7, direc, fill=color)
    ls_text(draw, x0 + 48, y + (bh - size) / 2 - 3, txt, f, color, letter_spacing=1.5)


def build(d, tema, out):
    t = TEMAS[tema]
    img = bg_img(t)
    draw = ImageDraw.Draw(img, "RGBA")
    y = SAFE_TOP + 90
    logo = Image.open(R.BASE_DIR / t["logo"]).convert("RGBA")
    lw = 520
    lh = int(lw * logo.height / logo.width)
    logo = logo.resize((lw, lh), Image.LANCZOS)
    img.paste(logo, (int(W / 2 - lw / 2), y), logo)
    y += lh + 100
    yy, mm, dd = d["reuniao"]
    center_text(draw, W / 2, y, "Decisão do Fed", MF(300, 52), t["title"], letter_spacing=0.5)
    y += 64
    center_text(draw, W / 2, y, f"{dd} de {MESES[mm-1]} de {yy}", MF(400, 26), t["muted"])
    y += 34 + 60
    M, CW = 80, W - 160

    # hero
    hero_h = 380
    rounded_rect(draw, [M, y, M + CW, y + hero_h], 22, fill=t["card"], outline=t["border"])
    img = card_flag(img, t, tema, M, y, CW, hero_h)
    draw = ImageDraw.Draw(img, "RGBA")
    ls_text(draw, M + 34, y + 34, "FED FUNDS · EUA", MF(500, 22), t["muted"], letter_spacing=1.5)
    faixa = f"{d['faixa'][0]} – {d['faixa'][1]}"
    R.draw_mixed_number_hq(img, W / 2, y + 108, faixa, 200, 104, t["big"], align="center")
    draw = ImageDraw.Draw(img, "RGBA")
    center_text(draw, W / 2, y + 222, "faixa-alvo ao ano", MF(400, 20), t["muted"])
    badge(draw, W / 2, y + hero_h - 100, d, t)
    y += hero_h + 40

    # chart
    ch = 420
    rounded_rect(draw, [M, y, M + CW, y + ch], 22, fill=t["card"], outline=t["border"])
    ls_text(draw, M + 34, y + 34, f"ÚLTIMAS {len(d['pontos'])} REUNIÕES", MF(500, 22), t["muted"], letter_spacing=1.5)
    R.LINE_SILVER, R.WHITE, R.SUPPORT_TXT, R.NUMBER_GRAY, R.BG = t["line"], t["point_last"], t["support"], t["axis"], t["card"]
    R.draw_step_timeline(draw, M + 70, y + 70, CW - 140, ch - 90, d["pontos"], MF(500, 17), MF(400, 17),
                         depth=0.55, band_align=0.6)
    y += ch + 40

    # quadrinhos
    dif = d["selic"] - d["atual"]
    sw, sh = (CW - 30) / 2, 170
    for i, (lbl, val) in enumerate([("PRÓXIMA REUNIÃO", d["proxima"]),
                                    ("DIFERENCIAL SELIC × FED", f"{dif:.2f}".replace(".", ",") + " p.p.")]):
        x0 = M + i * (sw + 30)
        rounded_rect(draw, [x0, y, x0 + sw, y + sh], 22, fill=t["card"], outline=t["border"])
        center_text(draw, x0 + sw / 2, y + 34, lbl, MF(500, 20), t["muted"], letter_spacing=1.2)
        vf = MF(400, 40)
        vh, vtop = text_h(draw, "0123456789", vf)
        area_top = y + 64
        center_text(draw, x0 + sw / 2, area_top + (y + sh - area_top - vh) / 2 - vtop, val, vf, t["small_val"])
    y += sh + 60
    draw.line([(80, y), (W - 80, y)], fill=t["divider"], width=1)
    center_text(draw, W / 2, y + 40,
                f"Fonte: Federal Reserve (FOMC) · Banco Central do Brasil · {dd:02d}/{mm:02d}/{yy}",
                MF(400, 19), t["footer"])
    img.save(out)


if __name__ == "__main__":
    build(D, "escuro", "out/fed_escuro.png")
    build(D, "claro", "out/fed_claro.png")
    print("ok")
