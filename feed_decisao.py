#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Post de feed 4:5 (1080x1350) "Decisão do Fed" / "Decisão do Copom", visual claro dos Stories.
Reaproveita a coleta de dados (com todas as travas) dos scripts do repositório.
Uso: python3 feed_decisao.py <fed|selic> <saida.png> [AAAA-MM-DD forçada, p/ teste]
(selic: rodar fetch_focus.py antes; aceita SELIC_DECISAO_OFICIAL como o Story.)
Layout 4:5 aprovado pelo Thadeu em 09/12/2026."""
import sys, json, os
from datetime import datetime
from zoneinfo import ZoneInfo
from pathlib import Path
REPO = str(Path(__file__).resolve().parent)
tipo, out = sys.argv[1], str(Path(sys.argv[2]).resolve())
forc = datetime.strptime(sys.argv[3], "%Y-%m-%d").date() if len(sys.argv) > 3 else None
sys.path.insert(0, REPO)
os.chdir(REPO)
from PIL import Image, ImageDraw
import render_meta_selic_final as R
from render_focus_final import rounded_rect, text_h, center_text, ls_text, MF
import fed_story as FS
import render_selic_story as SS
import render_fed_story as RF

W, H = 1080, 1350
FS.W, FS.H, SS.W, SS.H = W, H, W, H
t = FS.TEMAS["claro"]
hoje = datetime.now(ZoneInfo("America/Sao_Paulo")).date()

if tipo == "fed":
    d = RF.montar(hoje, forc)
    yy, mm, dd = d["reuniao"]
    titulo, label = "Decisão do Fed", "FED FUNDS · EUA"
    numero = f"{d['faixa'][0]} – {d['faixa'][1]}"
    sub = "faixa-alvo ao ano"
    dif = d["selic"] - d["atual"]
    quadros = [("PRÓXIMA REUNIÃO", d["proxima"]), ("DIFERENCIAL SELIC × FED", f"{dif:.2f}".replace(".", ",") + " p.p.")]
    fonte = "Fonte: Federal Reserve (FOMC) · Banco Central do Brasil"
else:
    d = SS.montar_dados(hoje, forc)
    r = d["reuniao"]
    yy, mm, dd = r.year, r.month, r.day
    titulo, label = "Decisão do Copom", "TAXA SELIC"
    numero, sub = d["valor"], "meta ao ano"
    quadros = [("PRÓXIMA REUNIÃO", d["proxima"]), (f"FOCUS · FIM DE {d['focus_ano']}", d["focus_valor"])]
    fonte = "Fonte: Banco Central do Brasil (Copom e Boletim Focus)"
print(json.dumps({k: str(v) for k, v in d.items()}, ensure_ascii=False))

img = FS.bg_img(t)
draw = ImageDraw.Draw(img, "RGBA")
y = 72
logo = Image.open(R.BASE_DIR / t["logo"]).convert("RGBA")
lw = 440
lh = int(lw * logo.height / logo.width)
logo = logo.resize((lw, lh), Image.LANCZOS)
img.paste(logo, (int(W / 2 - lw / 2), y), logo)
y += lh + 58
center_text(draw, W / 2, y, titulo, MF(300, 50), t["title"], letter_spacing=0.5)
y += 62
center_text(draw, W / 2, y, f"{dd} de {FS.MESES[mm-1]} de {yy}", MF(400, 24), t["muted"])
y += 30 + 40
M, CW = 80, W - 160

hero_h = 320
rounded_rect(draw, [M, y, M + CW, y + hero_h], 22, fill=t["card"], outline=t["border"])
img = FS.card_flag(img, t, "claro", M, y, CW, hero_h) if tipo == "fed" else SS.card_flag_br(img, M, y, CW, hero_h, True)
draw = ImageDraw.Draw(img, "RGBA")
ls_text(draw, M + 34, y + 32, label, MF(500, 21), t["muted"], letter_spacing=1.5)
if tipo == "fed":
    R.draw_mixed_number_hq(img, W / 2, y + 88, numero, 200, 96, t["big"], align="center")
    tsub = y + 196
else:
    R.draw_mixed_number_hq(img, W / 2, y + 74, numero, 200, 128, t["big"], align="center")
    tsub = y + 204
draw = ImageDraw.Draw(img, "RGBA")
center_text(draw, W / 2, tsub, sub, MF(400, 19), t["muted"])
FS.badge(draw, W / 2, y + hero_h - 78, d, t, size=22)
y += hero_h + 26

ch = 318
rounded_rect(draw, [M, y, M + CW, y + ch], 22, fill=t["card"], outline=t["border"])
ls_text(draw, M + 34, y + 32, f"ÚLTIMAS {len(d['pontos'])} REUNIÕES", MF(500, 21), t["muted"], letter_spacing=1.5)
R.LINE_SILVER, R.WHITE, R.SUPPORT_TXT, R.NUMBER_GRAY, R.BG = t["line"], t["point_last"], t["support"], t["axis"], t["card"]
R.draw_step_timeline(draw, M + 60, y + 66, CW - 120, ch - 80, d["pontos"], MF(500, 17), MF(400, 16),
                     depth=0.55, band_align=0.6)
y += ch + 26

sw, sh = (CW - 26) / 2, 140
for i, (lbl, val) in enumerate(quadros):
    x0 = M + i * (sw + 26)
    rounded_rect(draw, [x0, y, x0 + sw, y + sh], 22, fill=t["card"], outline=t["border"])
    center_text(draw, x0 + sw / 2, y + 28, lbl, MF(500, 19), t["muted"], letter_spacing=1.2)
    vf = MF(400, 36)
    vh, vtop = text_h(draw, "0123456789", vf)
    top = y + 56
    center_text(draw, x0 + sw / 2, top + (y + sh - top - vh) / 2 - vtop, val, vf, t["small_val"])
y += sh + 34
draw.line([(80, y), (W - 80, y)], fill=t["divider"], width=1)
center_text(draw, W / 2, y + 24, f"{fonte} · {dd:02d}/{mm:02d}/{yy}", MF(400, 18), t["footer"])
center_text(draw, W / 2, y + 52, "Conteúdo informativo. Não constitui recomendação de investimento.", MF(400, 18), t["footer"])
print("bottom", y + 76, "of", H)
img.save(out)
print("FEED_OK", out)
