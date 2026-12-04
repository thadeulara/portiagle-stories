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


def baixar_grafico(timeout=20):
    """Tenta os hosts do Yahoo em ordem. Retorna (json, url) ou (None, erro)."""
    ultimo_erro = None
    for url in YAHOO_URLS:
        req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept": "application/json"})
        try:
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                return json.loads(resp.read().decode("utf-8")), url
        except (urllib.error.HTTPError, urllib.error.URLError, TimeoutError, ValueError) as e:
            ultimo_erro = f"{url}: {e}"
    return None, ultimo_erro


def _barras(chart):
    r = chart["chart"]["result"][0]
    closes = r["indicators"]["quote"][0]["close"]
    out = []
    for ts, c in zip(r["timestamp"], closes):
        if c is None:
            continue
        out.append((datetime.fromtimestamp(ts, TZ_BR), float(c)))
    return out


def fechamento_do_dia(barras, dia):
    """Fechamento da barra das 17:00 do dia; se faltar, a ultima entre 16:50 e 17:00."""
    alvo = datetime.combine(dia, HORA_FECHAMENTO, TZ_BR)
    inicio = alvo - timedelta(minutes=JANELA_FALLBACK_MIN)
    candidatas = [(dt, c) for dt, c in barras if inicio <= dt <= alvo]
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
    except Exception as e:
        res["erro"] = f"grafico ilegivel: {e}"
        return res

    anteriores = [d for d in datas_ptax if d < hoje]
    if not anteriores:
        res["erro"] = "sem dia util anterior nas datas da PTAX"
        return res
    dia_ant = anteriores[-1]

    preco, dt = fechamento_do_dia(barras, hoje)
    base, dt_base = fechamento_do_dia(barras, dia_ant)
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
