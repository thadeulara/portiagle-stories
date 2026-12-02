#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
render_selic_story.py  -  Story "Decisão do Copom" (1080x1920), design aprovado
em 30/11/2026 (Opção A: cards, últimas 5 reuniões, quadrinhos de baixo com
título e valor centralizados, valor em cinza claro).

Sem estado local (roda na nuvem): a cada execução recalcula tudo direto da
fonte oficial:
  - calendário de reuniões: dados/copom_calendario.json (datas oficiais do BCB)
  - Meta Selic: API SGS do BCB, série 432 (valor vigente no dia seguinte à reunião)
  - Focus Selic fim de ano: focus_resultado.json (gerado por fetch_focus.py)

Regra: só gera arte se ONTEM (ou anteontem, tolerância de 1 dia de atraso da
API) houve reunião do Copom e o valor novo já está publicado na série 432.
Nunca inventa decisão.

Uso:  python3 render_selic_story.py <saida.png> [AAAA-MM-DD da reunião, opcional p/ teste]
Imprime "SELIC_OK" ou "SELIC_BLOQUEADO <motivo>".
"""
import json
import os
import sys
import urllib.request
from datetime import datetime, timedelta, date
from pathlib import Path
from zoneinfo import ZoneInfo
from PIL import Image, ImageDraw

import render_meta_selic_final as R
from render_focus_final import (dotted_background, rounded_rect, text_w, text_h,
                                center_text, ls_text, triangle, MF)

BASE = Path(__file__).resolve().parent
CAL = BASE / "dados" / "copom_calendario.json"
FOCUS = BASE / "focus_resultado.json"
SGS = "https://api.bcb.gov.br/dados/serie/bcdata.sgs.432/dados?dataInicial={i}&dataFinal={f}&formato=json"

W, H = 1080, 1920
SAFE_TOP = 125
CARD_BG = (255, 255, 255)
CARD_BORDER = (9, 25, 72, 30)
DIVIDER = (9, 25, 72, 35)
WHITE = (10, 22, 52)
MUTED = (110, 118, 135)
FOOTER = (130, 137, 152)
SMALL_VALUE = (10, 22, 52)
GREEN, RED, YELLOW = (18, 150, 100), (200, 50, 60), (190, 140, 20)
SILVER = (10, 22, 52)
MESES = ["janeiro", "fevereiro", "março", "abril", "maio", "junho", "julho",
         "agosto", "setembro", "outubro", "novembro", "dezembro"]


def bloquear(m):
    print(f"SELIC_BLOQUEADO {m}")
    sys.exit(3)


def pct(v):
    return f"{v:.2f}".replace(".", ",") + "%"


# ------------------------------------------------------------------ dados
def sgs_series(ini, fim):
    url = SGS.format(i=ini.strftime("%d/%m/%Y"), f=fim.strftime("%d/%m/%Y"))
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
    with urllib.request.urlopen(req, timeout=25) as r:
        data = json.loads(r.read().decode("utf-8"))
    out = {}
    for row in data:
        out[datetime.strptime(row["data"], "%d/%m/%Y").date()] = float(row["valor"])
    return out


def valor_em(series, d, lookahead=4):
    for k in range(lookahead + 1):
        x = d + timedelta(days=k)
        if x in series:
            return series[x]
    return None


def montar_dados(hoje, reuniao_forcada=None):
    cal = json.loads(CAL.read_text(encoding="utf-8"))
    datas = sorted({datetime.strptime(r["data"], "%Y-%m-%d").date() for r in cal["reunioes_passadas"]} |
                   {datetime.strptime(d, "%Y-%m-%d").date() for d in cal["proximas_reunioes"]})
    if reuniao_forcada:
        reuniao = reuniao_forcada
    else:
        cands = [d for d in datas if 0 <= (hoje - d).days <= 1]
        if not cands:
            bloquear("sem reunião do Copom hoje (normal - só posta no dia de cada reunião)")
        reuniao = max(cands)
    passadas = [d for d in datas if d <= reuniao]
    futuras = [d for d in datas if d > reuniao]
    if len(passadas) < 6:
        bloquear("histórico de reuniões insuficiente no calendário")
    if not futuras:
        bloquear("calendário do Copom sem próximas reuniões - atualizar copom_calendario.json")

    try:
        series = sgs_series(passadas[-6] - timedelta(days=2), hoje)
    except Exception as e:
        bloquear(f"falha na API SGS do BCB: {e}")

    ult6 = passadas[-6:]
    vals = []
    override = os.environ.get("SELIC_DECISAO_OFICIAL", "").replace(",", ".").replace("%", "").strip()
    fonte_atual = "SGS 432"
    for d in ult6:
        v = valor_em(series, d + timedelta(days=1))
        if v is None and d == reuniao and override:
            v = float(override)
            fonte_atual = "comunicado oficial do Copom (SGS 432 ainda não atualizada)"
        if v is None:
            bloquear(f"DECISAO_AINDA_NAO_PUBLICADA: valor da Meta Selic da reunião de {d:%d/%m/%Y} ainda não está na série 432 do BCB")
        vals.append(v)
    if fonte_atual != "SGS 432":
        ant = vals[-2]
        if abs(vals[-1] * 4 - round(vals[-1] * 4)) > 1e-9 or abs(vals[-1] - ant) > 1.5:
            bloquear(f"valor informado do comunicado ({vals[-1]}) não passou na checagem de consistência (anterior {ant})")
    print(f"Fonte do valor atual: {fonte_atual}")
    atual, anterior = vals[-1], vals[-2]

    # Focus: fim do ano corrente se ainda houver reunião no ano; senão, ano seguinte
    ano_ref = reuniao.year if any(d.year == reuniao.year for d in futuras) else reuniao.year + 1
    focus_val = None
    try:
        fj = json.loads(FOCUS.read_text(encoding="utf-8"))
        sel = next(i for i in fj["indicadores"] if i["nome"].upper() == "SELIC")
        for col in ("ano_atual", "ano_seguinte"):
            if str(sel[col]["ano"]) == str(ano_ref):
                focus_val = sel[col]["valor"]
    except Exception as e:
        bloquear(f"Focus indisponível: {e}")
    if not focus_val:
        bloquear(f"Focus sem projeção de Selic para {ano_ref}")

    return {
        "reuniao": reuniao,
        "valor": pct(atual), "atual": atual, "anterior": anterior,
        "pontos": [(d.strftime("%d/%m"), v, pct(v)) for d, v in zip(ult6[1:], vals[1:])],
        "proxima": futuras[0].strftime("%d/%m/%Y"),
        "focus_ano": ano_ref, "focus_valor": focus_val,
    }


# ------------------------------------------------------------------ arte
def decisao(d):
    diff = round((d["atual"] - d["anterior"]) * 100)
    if diff == 0:
        return "MANTIDA", YELLOW, "flat"
    pp = f"{abs(diff)/100:.2f}".replace(".", ",")
    return (f"CORTE DE {pp} P.P.", GREEN, "down") if diff < 0 else (f"ALTA DE {pp} P.P.", RED, "up")


def badge(draw, cx, y, d, size=24):
    txt, color, direc = decisao(d)
    f = MF(600, size)
    tw = sum(text_w(draw, ch, f) for ch in txt) + 1.5 * (len(txt) - 1)
    bw, bh = tw + 78, size + 30
    x0 = cx - bw / 2
    rounded_rect(draw, [x0, y, x0 + bw, y + bh], bh / 2, fill=(*color, 28), outline=(*color, 140), width=2)
    triangle(draw, x0 + 30, y + bh / 2, 7, direc, fill=color)
    ls_text(draw, x0 + 48, y + (bh - size) / 2 - 3, txt, f, color, letter_spacing=1.5)


def card_flag_br(img, x0, y0, w, h, claro):
    """Bandeira do Brasil quase transparente no lado direito do card, sumindo para a esquerda."""
    from PIL import ImageChops
    ov = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    od = ImageDraw.Draw(ov)
    fx0 = x0 + w * 0.40
    od.rectangle([fx0, y0, x0 + w, y0 + h], fill=(0, 151, 57, 255))
    cx, cy = x0 + w * 0.74, y0 + h / 2
    rw, rh = w * 0.27, h * 0.40
    od.polygon([(cx - rw, cy), (cx, cy - rh), (cx + rw, cy), (cx, cy + rh)], fill=(254, 221, 0, 255))
    r = h * 0.24
    od.ellipse([cx - r, cy - r, cx + r, cy + r], fill=(0, 39, 118, 255))
    # faixa branca curva
    arc = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    ImageDraw.Draw(arc).arc([cx - r * 1.9, cy - r * 0.35, cx + r * 1.9, cy + r * 3.2], 200, 340,
                            fill=(255, 255, 255, 255), width=int(r * 0.18))
    circ = Image.new("L", (W, H), 0)
    ImageDraw.Draw(circ).ellipse([cx - r + 1, cy - r + 1, cx + r - 1, cy + r - 1], fill=255)
    arc.putalpha(ImageChops.multiply(arc.getchannel("A"), circ))
    ov = Image.alpha_composite(ov, arc)
    mask = Image.new("L", (W, H), 0)
    ImageDraw.Draw(mask).rounded_rectangle([x0, y0, x0 + w, y0 + h], 22, fill=255)
    band = Image.composite(ov.getchannel("A"), Image.new("L", (W, H), 0), mask)
    grad = Image.new("L", (W, H), 0)
    gd = ImageDraw.Draw(grad)
    peak = 34 if claro else 55
    for xx in range(int(x0), int(x0 + w)):
        tt = (xx - (x0 + w * 0.45)) / (w * 0.55)
        gd.line([(xx, y0), (xx, y0 + h)], fill=int(peak * max(0.0, min(1.0, tt)) ** 1.6))
    ov.putalpha(ImageChops.multiply(band, grad))
    return Image.alpha_composite(img.convert("RGBA"), ov).convert("RGB")


def build(d, out):
    img = dotted_background(W, H)
    draw = ImageDraw.Draw(img, "RGBA")
    y = SAFE_TOP + 90
    logo = Image.open(R.LOGO_PATH).convert("RGBA")
    lw = 520
    lh = int(lw * logo.height / logo.width)
    logo = logo.resize((lw, lh), Image.LANCZOS)
    img.paste(logo, (int(W / 2 - lw / 2), y), logo)
    y += lh + 100
    r = d["reuniao"]
    center_text(draw, W / 2, y, "Decisão do Copom", MF(300, 52), WHITE, letter_spacing=0.5)
    y += 64
    center_text(draw, W / 2, y, f"{r.day} de {MESES[r.month-1]} de {r.year}", MF(400, 26), MUTED)
    y += 34 + 60
    M, CW = 80, W - 160

    hero_h = 380
    rounded_rect(draw, [M, y, M + CW, y + hero_h], 22, fill=CARD_BG, outline=CARD_BORDER)
    img = card_flag_br(img, M, y, CW, hero_h, CARD_BG == (255, 255, 255))
    draw = ImageDraw.Draw(img, "RGBA")
    ls_text(draw, M + 34, y + 34, "TAXA SELIC", MF(500, 22), MUTED, letter_spacing=1.5)
    ls_text(draw, M + CW - 34, y + 36, "ao ano", MF(400, 20), MUTED, anchor_right=True)
    R.draw_mixed_number_hq(img, W / 2, y + 100, d["valor"], 200, 150, (10, 22, 52), align="center")
    draw = ImageDraw.Draw(img, "RGBA")
    badge(draw, W / 2, y + hero_h - 100, d)
    y += hero_h + 40

    ch = 420
    rounded_rect(draw, [M, y, M + CW, y + ch], 22, fill=CARD_BG, outline=CARD_BORDER)
    ls_text(draw, M + 34, y + 34, f"ÚLTIMAS {len(d['pontos'])} REUNIÕES", MF(500, 22), MUTED, letter_spacing=1.5)
    R.LINE_SILVER = SILVER
    R.draw_step_timeline(draw, M + 50, y + 70, CW - 100, ch - 90, d["pontos"], MF(500, 19), MF(400, 17),
                         depth=0.55, band_align=0.6)
    y += ch + 40

    sw, sh = (CW - 30) / 2, 170
    for i, (lbl, val) in enumerate([("PRÓXIMA REUNIÃO", d["proxima"]),
                                    (f"FOCUS · FIM DE {d['focus_ano']}", d["focus_valor"])]):
        x0 = M + i * (sw + 30)
        rounded_rect(draw, [x0, y, x0 + sw, y + sh], 22, fill=CARD_BG, outline=CARD_BORDER)
        center_text(draw, x0 + sw / 2, y + 34, lbl, MF(500, 20), MUTED, letter_spacing=1.2)
        vf = MF(400, 40)
        vh, vtop = text_h(draw, "0123456789", vf)
        area_top = y + 34 + 30
        center_text(draw, x0 + sw / 2, area_top + (y + sh - area_top - vh) / 2 - vtop, val, vf, SMALL_VALUE)
    y += sh + 60
    draw.line([(80, y), (W - 80, y)], fill=DIVIDER, width=1)
    center_text(draw, W / 2, y + 40, f"Fonte: Banco Central do Brasil (Copom e Boletim Focus) · {r:%d/%m/%Y}",
                MF(400, 19), FOOTER)
    img.save(out)


def main():
    out = sys.argv[1]
    forc = datetime.strptime(sys.argv[2], "%Y-%m-%d").date() if len(sys.argv) > 2 else None
    hoje = datetime.now(ZoneInfo("America/Sao_Paulo")).date()
    d = montar_dados(hoje, forc)
    print(json.dumps({k: (str(v) if isinstance(v, date) else v) for k, v in d.items()}, ensure_ascii=False))
    build(d, out)
    print("SELIC_OK")


if __name__ == "__main__":
    main()
