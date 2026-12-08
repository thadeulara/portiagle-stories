#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
dolar_comercial.py
Dolar comercial de fechamento (USD/BRL) para a arte do Fechamento de Mercado.

Por que existe: a cotacao USDBRL da brapi e a PTAX do Banco Central (formada
ate ~13h), nao o dolar comercial que fecha por volta das 17h. A imprensa
(InfoMoney etc.) divulga o comercial das 17h, entao a arte divergia.

Regra usada:
  - Fonte: grafico de 1 minuto do par BRL=X no Yahoo Finance (5 dias).
  - Fechamento do dia = fechamento da barra de 1 minuto das 17:00 (horario de
    Brasilia). Se ela faltar, a ultima barra entre 16:50 e 17:00.
  - Variacao = fechamento de hoje contra o fechamento (mesma regra) do dia
    util anterior. O dia util anterior vem das datas da PTAX do BCB, que so
    existem em dia util no Brasil (assim um feriado brasileiro nao vira base).
  - Trava: se o comercial ficar a mais de 3% da PTAX do dia, o valor e
    descartado (a arte volta para a PTAX, com o rotulo "DOLAR PTAX").

Conferido contra a InfoMoney (fechamento do comercial):
  30/11 5,568 | 01/12 5,587 (+0,33%) | 02/12 5,587 (+0,01%) | 03/12 5,686 (+1,76%)
  Yahoo 17:00 -> 5,5676 | 5,5858 (+0,33%) | 5,5871 (+0,02%) | 5,6855 (+1,76%)
"""
import json
import urllib.error
import urllib.request
from datetime import date, datetime, time, timedelta
from zoneinfo import ZoneInfo

TZ_BR = ZoneInfo("America/Sao_Paulo")
HORA_FECHAMENTO = time(17, 0)
JANELA_FALLBACK_MIN = 10
DESVIO_MAX_PTAX = 0.03

YAHOO_URLS = [
    "https://query1.finance.yahoo.com/v8/finance/chart/BRL=X?interval=1m&range=5d",
    "https://query2.finance.yahoo.com/v8/finance/chart/BRL=X?interval=1m&range=5d",
]
UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/124.0 Safari/537.36")


def ler_grafico_arquivo(caminho):
    """Le o grafico do Yahoo salvo em arquivo (plano B da rotina).

    Aceita o JSON do Yahoo puro ({"chart": ...}) ou o JSON que a ferramenta
    de raspagem devolve, com o texto da pagina em "rawHtml"/"html"/"markdown".
    Retorna (json, origem) ou (None, erro).
    """
    if not caminho:
        return None, "sem arquivo de reserva (DOLAR_GRAFICO_JSON vazio)"
    try:
        texto = open(caminho, encoding="utf-8").read()
    except OSError as e:
        return None, f"arquivo de reserva ilegivel: {e}"
    candidatos = [texto]
    try:
        obj = json.loads(texto)
        if isinstance(obj, dict) and "chart" in obj:
            return obj, f"arquivo {caminho}"
        if isinstance(obj, dict):
            for k in ("rawHtml", "html", "markdown", "content", "text"):
                if isinstance(obj.get(k), str):
                    candidatos.insert(0, obj[k])
    except ValueError:
        pass
    if '{\\"chart\\"' in texto:  # texto copiado ainda com aspas escapadas
        candidatos.append(texto.replace('\\"', '"'))
    for t in candidatos:
        i = t.find('{"chart"')
        if i < 0:
            continue
        try:
            obj, _ = json.JSONDecoder().raw_decode(t[i:])
            return obj, f"arquivo {caminho}"
        except ValueError:
            continue
    return None, f"arquivo de reserva sem grafico do Yahoo ({caminho})"


def baixar_grafico(timeout=20, arquivo_reserva=None):
    """Tenta os hosts do Yahoo em ordem e, se falharem, o arquivo de reserva.

    Retorna (json, origem, erros): erros lista cada tentativa que falhou.
    """
    erros = []
    for url in YAHOO_URLS:
        req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept": "application/json"})
        try:
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                obj = json.loads(resp.read().decode("utf-8"))
            if not (obj.get("chart") or {}).get("result"):
                raise ValueError(f"resposta sem dados: {str(obj)[:200]}")
            return obj, url, erros
        except urllib.error.HTTPError as e:
            erros.append(f"{url}: HTTP {e.code} {e.reason}")
        except Exception as e:  # rede, proxy, SSL, JSON
            erros.append(f"{url}: {type(e).__name__}: {e}")
    if arquivo_reserva:
        obj, origem = ler_grafico_arquivo(arquivo_reserva)
        if obj is not None:
            return obj, origem, erros
        erros.append(origem)
    return None, None, erros


def _granularidade_min(chart):
    """Tamanho da barra do grafico em minutos (1m, 5m, 30m, 1h...)."""
    g = str(chart["chart"]["result"][0].get("meta", {}).get("dataGranularity", "1m"))
    try:
        if g.endswith("m"):
            return int(g[:-1])
        if g.endswith("h"):
            return int(g[:-1]) * 60
    except ValueError:
        pass
    return 1


def _barras(chart):
    """[(inicio da barra, fechamento, abertura)] em horario de Brasilia."""
    r = chart["chart"]["result"][0]
    q = r["indicators"]["quote"][0]
    closes = q["close"]
    opens = q.get("open") or [None] * len(closes)
    out = []
    for ts, c, o in zip(r["timestamp"], closes, opens):
        if c is None:
            continue
        out.append((datetime.fromtimestamp(ts, TZ_BR), float(c),
                    float(o) if o is not None else None))
    return out


def fechamento_do_dia(barras, dia, granularidade_min=1):
    """Cotacao das 17:00 do dia.

    Barras de ate 5 min: fechamento da barra das 17:00; se faltar, a ultima
    entre 16:50 e 17:00 (regra conferida contra a InfoMoney).
    Barras maiores (15 min, 30 min, 1 h), usadas quando a rotina so consegue um
    grafico menor: abertura da barra que comeca as 17:00 (primeiro negocio
    das 17h); se faltar, o fechamento da barra que termina as 17:00.
    """
    alvo = datetime.combine(dia, HORA_FECHAMENTO, TZ_BR)
    if granularidade_min > 5:
        for dt, c, o in barras:
            if dt == alvo and o is not None:
                return o, dt
        inicio = alvo - timedelta(minutes=granularidade_min)
        antes = [(dt, c) for dt, c, _ in barras if inicio <= dt < alvo]
        if antes:
            return antes[-1][1], alvo
        return None, None
    inicio = alvo - timedelta(minutes=JANELA_FALLBACK_MIN)
    candidatas = [(dt, c) for dt, c, _ in barras if inicio <= dt <= alvo]
    if not candidatas:
        return None, None
    exata = [x for x in candidatas if x[0] == alvo]
    dt, c = exata[0] if exata else candidatas[-1]
    return c, dt


def calcular(chart, hoje, datas_ptax, ptax_hoje=None):
    """Calcula o dolar comercial de fechamento.

    chart: JSON do Yahoo; hoje: date; datas_ptax: lista de date (dias uteis BR,
    em ordem); ptax_hoje: float ou None (para a trava).
    Retorna dict no mesmo formato dos outros campos (ok, preco, variacao_pct...).
    """
    res = {"campo": "Dólar comercial (USD/BRL)", "tipo": "comercial",
           "fonte": "Yahoo Finance BRL=X, barra de 1 min das 17:00", "ok": False,
           "moeda": "BRL"}
    try:
        barras = _barras(chart)
        gran = _granularidade_min(chart)
    except Exception as e:
        res["erro"] = f"grafico ilegivel: {e}"
        return res

    anteriores = [d for d in datas_ptax if d < hoje]
    if not anteriores:
        res["erro"] = "sem dia util anterior nas datas da PTAX"
        return res
    dia_ant = anteriores[-1]

    preco, dt = fechamento_do_dia(barras, hoje, gran)
    base, dt_base = fechamento_do_dia(barras, dia_ant, gran)
    if preco is None:
        res["erro"] = f"sem cotacao perto das 17:00 de {hoje.isoformat()}"
        return res
    if base is None:
        res["erro"] = f"sem cotacao perto das 17:00 de {dia_ant.isoformat()}"
        return res

    if ptax_hoje:
        desvio = abs(preco - ptax_hoje) / ptax_hoje
        if desvio > DESVIO_MAX_PTAX:
            res["erro"] = (f"comercial {preco:.4f} a {desvio:.1%} da PTAX {ptax_hoje:.4f} "
                           f"(limite {DESVIO_MAX_PTAX:.0%})")
            return res

    if gran > 5:
        res["fonte"] = f"Yahoo Finance BRL=X, abertura da barra de {gran} min das 17:00"
    elif gran > 1:
        res["fonte"] = f"Yahoo Finance BRL=X, barra de {gran} min das 17:00"
    res.update({
        "ok": True,
        "preco": round(preco, 4),
        "variacao": round(preco - base, 4),
        "variacao_pct": (preco / base - 1) * 100,
        "base_anterior": round(base, 4),
        "data_base": dia_ant.isoformat(),
        "hora_base": dt_base.strftime("%H:%M"),
        "data_mercado_br": dt.date().isoformat(),
        "hora_mercado_br": dt.strftime("%H:%M"),
    })
    return res


def datas_ptax_de(ptax_lista):
    """Converte [{'data': 'dd/mm/aaaa', 'valor': '5.6'}, ...] em lista de date."""
    out = []
    for item in ptax_lista or []:
        try:
            d, m, y = item["data"].split("/")
            out.append(date(int(y), int(m), int(d)))
        except Exception:
            continue
    return sorted(out)


# ---------------------------------------------------------------------------
# Dias uteis sem depender do BCB (reserva quando a PTAX do BCB nao vem)
# ---------------------------------------------------------------------------

def _pascoa(ano):
    a = ano % 19
    b, c = divmod(ano, 100)
    d, e = divmod(b, 4)
    f = (b + 8) // 25
    g = (b - f + 1) // 3
    h = (19 * a + b - d - g + 15) % 30
    i, k = divmod(c, 4)
    l = (32 + 2 * e + 2 * i - h - k) % 7
    m = (a + 11 * h + 22 * l) // 451
    mes, dia = divmod(h + l - 7 * m + 114, 31)
    return date(ano, mes, dia + 1)


def feriados_nacionais(ano):
    """Feriados nacionais em que nao ha PTAX nem mercado de cambio no Brasil."""
    p = _pascoa(ano)
    fixos = [(1, 1), (4, 21), (5, 1), (9, 7), (10, 12), (11, 2), (11, 15), (11, 20), (12, 25)]
    moveis = [p - timedelta(days=48), p - timedelta(days=47),  # Carnaval (seg, ter)
              p - timedelta(days=2),                           # Sexta-feira Santa
              p + timedelta(days=60)]                          # Corpus Christi
    return {date(ano, m, d) for m, d in fixos} | set(moveis)


def dias_uteis_calendario(hoje, n=10):
    """Os n dias uteis ate hoje (inclusive), pelo calendario de feriados nacionais."""
    out, d = [], hoje
    while len(out) < n:
        if d.weekday() < 5 and d not in feriados_nacionais(d.year):
            out.append(d)
        d -= timedelta(days=1)
    return sorted(out)
