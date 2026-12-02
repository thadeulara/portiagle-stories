#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
render_fed_story.py - Story "Decisão do Fed" (1080x1920, tema claro aprovado em 30/11/2026).
Sem estado local: lê a faixa-alvo direto dos comunicados oficiais do FOMC em
federalreserve.gov (monetaryAAAAMMDDa.htm) para as últimas 5 decisões, e a Selic
vigente na série 432 do BCB (para o diferencial). Só gera arte em dia de decisão
do FOMC (ou no dia seguinte). Nunca inventa dado.
Uso: python3 render_fed_story.py <saida.png> [AAAA-MM-DD da decisão, p/ teste]
Imprime FED_OK ou FED_BLOQUEADO <motivo>.
"""
import json, re, sys, urllib.request, urllib.error
from datetime import datetime, timedelta, date
from pathlib import Path
from zoneinfo import ZoneInfo

BASE = Path(__file__).resolve().parent
sys.path.insert(0, str(BASE))
CAL = BASE / "dados" / "fomc_calendario.json"
URL = "https://www.federalreserve.gov/newsevents/pressreleases/monetary{d}a.htm"
SGS = "https://api.bcb.gov.br/dados/serie/bcdata.sgs.432/dados/ultimos/1?formato=json"
RX = re.compile(r"target range for the federal funds rate (?:by [0-9/\- ]+ percentage points? )?(?:at|to) ([0-9][0-9/\-]*) to ([0-9][0-9/\-]*) percent", re.I)


def bloquear(m):
    print(f"FED_BLOQUEADO {m}")
    sys.exit(3)


def frac(s):
    s = s.strip()
    if "-" in s:
        i, f = s.split("-", 1)
        n, d = f.split("/")
        return int(i) + int(n) / int(d)
    if "/" in s:
        n, d = s.split("/")
        return int(n) / int(d)
    return float(s)


def get(url):
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 (Portiagle Stories)"})
    with urllib.request.urlopen(req, timeout=25) as r:
        return r.read().decode("utf-8", "ignore")


def faixa_da_decisao(d):
    try:
        html = get(URL.format(d=d.strftime("%Y%m%d")))
    except urllib.error.HTTPError as e:
        return None, f"HTTP {e.code}"
    except Exception as e:
        return None, str(e)
    import html as _h
    txt = _h.unescape(re.sub(r"<[^>]+>", " ", html))
    for ch in ("\u2010", "\u2011", "\u2012", "\u2013", "\u2014", "\u2212"):
        txt = txt.replace(ch, "-")
    txt = re.sub(r"\s+", " ", txt.replace("\u00a0", " "))
    m = RX.search(txt)
    if not m:
        return None, "frase da faixa-alvo não encontrada no comunicado"
    return (frac(m.group(1)), frac(m.group(2))), None


def pct(v):
    return f"{v:.2f}".replace(".", ",")


def montar(hoje, forcada=None):
    datas = sorted(datetime.strptime(x, "%Y-%m-%d").date() for x in json.loads(CAL.read_text())["decisoes"])
    if forcada:
        reuniao = forcada
    else:
        c = [d for d in datas if 0 <= (hoje - d).days <= 1]
        if not c:
            bloquear("sem decisão do Fed hoje (normal - só posta no dia de cada decisão)")
        reuniao = max(c)
    passadas = [d for d in datas if d <= reuniao]
    futuras = [d for d in datas if d > reuniao]
    if len(passadas) < 6 or not futuras:
        bloquear("calendário do FOMC incompleto - atualizar fomc_calendario.json")
    faixas = []
    for d in passadas[-6:]:
        f, erro = faixa_da_decisao(d)
        if f is None:
            if d == reuniao:
                bloquear(f"FED_AINDA_NAO_PUBLICADO: comunicado do FOMC de {d:%d/%m/%Y} ainda não disponível ({erro})")
            bloquear(f"comunicado do FOMC de {d:%d/%m/%Y} ilegível ({erro})")
        if f[1] - f[0] != 0.25 or f[0] < 0 or f[1] > 15:
            bloquear(f"faixa estranha no comunicado de {d:%d/%m/%Y}: {f}")
        faixas.append(f)
    try:
        selic = float(json.loads(get(SGS))[-1]["valor"])
    except Exception as e:
        bloquear(f"falha ao ler a Selic (SGS 432): {e}")
    atual, ant = faixas[-1], faixas[-2]
    return {
        "reuniao": (reuniao.year, reuniao.month, reuniao.day),
        "faixa": (pct(atual[0]) + "%", pct(atual[1]) + "%"),
        "atual": atual[1], "anterior": ant[1],
        "pontos": [(d.strftime("%d/%m"), f[1], f"{pct(f[0])}–{pct(f[1])}%") for d, f in zip(passadas[-5:], faixas[1:])],
        "proxima": futuras[0].strftime("%d/%m/%Y"),
        "selic": selic,
    }


def main():
    out = sys.argv[1]
    forc = datetime.strptime(sys.argv[2], "%Y-%m-%d").date() if len(sys.argv) > 2 else None
    hoje = datetime.now(ZoneInfo("America/Sao_Paulo")).date()
    d = montar(hoje, forc)
    print(json.dumps(d, ensure_ascii=False))
    import fed_story
    fed_story.build(d, "claro", out)
    print("FED_OK")


if __name__ == "__main__":
    main()
