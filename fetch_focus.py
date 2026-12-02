#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
fetch_focus.py
Projeto: Automação do Boletim Focus - Portiagle

Busca os 4 indicadores do Boletim Focus (Expectativas de Mercado do BCB):
  1. IPCA
  2. Selic
  3. PIB (PIB Total)
  4. Câmbio

Fonte: olinda.bcb.gov.br (ODATA) - Expectativas de Mercado do Banco Central,
NÃO a API SGS (que só tem dado realizado, não projeção).
Endpoints usados:
  - ExpectativasMercadoAnuais  -> IPCA, PIB Total, Câmbio (por DataReferencia = ano)
  - ExpectativasMercadoSelic   -> Selic (por Reuniao = reunião do COPOM, sem ano direto)

Não exige token (confirmado nesta sessão via curl).

Mecanismo de "vs. semana anterior":
  Principal: busca uma janela de ~15 leituras diárias mais recentes por
  indicador/ano (ou indicador/reunião, no caso da Selic), ordenada por Data
  desc. Compara a leitura mais recente ("essa semana") com a leitura cuja
  Data mais se aproxima de (data_mais_recente - 7 dias), sem ultrapassar
  esse alvo ("semana anterior"). Recalculado do zero a cada execução,
  direto na fonte.
  Secundário (fallback/auditoria): grava o resultado de cada semana em
  dados/focus_snapshot_semanal.json.
  Caso especial: se não houver leitura de ~7 dias atrás na janela nem
  snapshot local anterior, reporta "sem histórico disponível" - nunca
  inventa uma tendência.

Selic - qual "reunião" representa o ano:
  A Selic não tem DataReferencia por ano, só Reuniao (ex: "R8/2026"). Por
  decisão do usuário, cada coluna de ano usa a ÚLTIMA reunião do COPOM
  daquele ano (ex: R8/2026 para a coluna 2026), pois é a projeção de Selic
  de fim de ano - a leitura mais comum em relatórios Focus. A reunião é
  descoberta dinamicamente a cada execução (não hardcoded), olhando as
  reuniões disponíveis na leitura mais recente.
"""

import json
import os
import sys
import re
import urllib.request
import urllib.error
import urllib.parse
from datetime import datetime, date, timedelta
from zoneinfo import ZoneInfo

# ---------------------------------------------------------------------------
# CONFIG
# ---------------------------------------------------------------------------

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
CONFIG_PATH = os.path.join(BASE_DIR, "config.json")
SNAPSHOT_PATH = os.path.join(BASE_DIR, "dados", "focus_snapshot_semanal.json")

BCB_ODATA_BASE = "https://olinda.bcb.gov.br/olinda/servico/Expectativas/versao/v1/odata"

TZ_BR = ZoneInfo("America/Sao_Paulo")
TODAY_BR = datetime.now(TZ_BR).date()
ANO1 = str(TODAY_BR.year)
ANO2 = str(TODAY_BR.year + 1)

# Ordem final aprovada: IPCA, Selic, PIB, Câmbio (Selic em 2º por pedido do
# usuário - indicador que mais impacta a carteira de renda fixa dos clientes).
INDICADORES_ANUAIS_ORDEM = ["IPCA", "Selic", "PIB Total", "Câmbio"]

# Nome de exibição no card (mockup usa maiúsculas para os rótulos)
NOME_EXIBICAO = {
    "IPCA": "IPCA",
    "Selic": "SELIC",
    "PIB Total": "PIB",
    "Câmbio": "CÂMBIO",
}

WARNINGS = []

# Não exige token confirmado por curl nesta sessão; config.json fica
# reservado caso a API passe a exigir no futuro (mesmo padrão do Fechamento).
def _load_config():
    if not os.path.exists(CONFIG_PATH):
        return {}
    try:
        with open(CONFIG_PATH, "r", encoding="utf-8") as f:
            return json.load(f)
    except Exception as e:
        WARNINGS.append(f"[CONFIG] Não foi possível ler config.json: {e}")
        return {}

CONFIG = _load_config()
BCB_ODATA_TOKEN = CONFIG.get("BCB_ODATA_TOKEN")  # opcional, só se um dia exigirem


# ---------------------------------------------------------------------------
# HTTP helpers
# ---------------------------------------------------------------------------

def http_get_json(url: str, timeout: int = 20):
    req = urllib.request.Request(url, headers={"User-Agent": "Portiagle-Focus/1.0"})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            status = resp.status
            body = resp.read().decode("utf-8")
            return status, json.loads(body)
    except urllib.error.HTTPError as e:
        body = e.read().decode("utf-8", errors="replace")
        try:
            parsed = json.loads(body)
        except Exception:
            parsed = {"raw_error_body": body}
        return e.code, parsed
    except urllib.error.URLError as e:
        return None, {"network_error": str(e)}


def build_odata_url(entity: str, filter_str: str, top: int = 15, orderby: str = "Data desc"):
    qs = (
        f"$top={top}"
        f"&$filter={urllib.parse.quote(filter_str, safe=chr(39))}"
        f"&$orderby={urllib.parse.quote(orderby)}"
        f"&$format=json"
    )
    if BCB_ODATA_TOKEN:
        qs += f"&token={urllib.parse.quote(BCB_ODATA_TOKEN)}"
    return f"{BCB_ODATA_BASE}/{entity}?{qs}"


# ---------------------------------------------------------------------------
# Selic: descobrir dinamicamente a "última reunião do ano" para ANO1/ANO2
# ---------------------------------------------------------------------------

def descobrir_reuniao_fim_de_ano():
    """Olha a leitura mais recente disponível (qualquer reunião) e, entre as
    reuniões presentes nesse instantâneo, escolhe a de maior número (Rn) para
    cada ano-alvo (última reunião do COPOM do ano = proxy de Selic fim de ano)."""
    url_latest = build_odata_url("ExpectativasMercadoSelic", "baseCalculo eq 0", top=1, orderby="Data desc")
    status, data = http_get_json(url_latest)
    if status != 200 or not data.get("value"):
        WARNINGS.append(f"[API] Não foi possível descobrir a data mais recente da Selic: status={status}")
        return {}, None

    data_mais_recente = data["value"][0]["Data"]

    url_snapshot = build_odata_url(
        "ExpectativasMercadoSelic",
        f"Data eq '{data_mais_recente}' and baseCalculo eq 0",
        top=200,
        orderby="Reuniao desc",
    )
    status, data = http_get_json(url_snapshot)
    if status != 200:
        WARNINGS.append(f"[API] Falha ao buscar reuniões disponíveis em {data_mais_recente}: status={status}")
        return {}, data_mais_recente

    por_ano = {}
    for row in data.get("value", []):
        m = re.match(r"R(\d+)/(\d{4})", row.get("Reuniao", ""))
        if not m:
            continue
        n, ano = int(m.group(1)), m.group(2)
        if ano not in por_ano or n > por_ano[ano][0]:
            por_ano[ano] = (n, row["Reuniao"])

    mapa = {ano: reuniao for ano, (n, reuniao) in por_ano.items()}
    return mapa, data_mais_recente


# ---------------------------------------------------------------------------
# Comparação semanal (fonte + fallback local)
# ---------------------------------------------------------------------------

def escolher_leitura_semana_anterior(readings):
    """readings: lista de dicts com 'Data' (YYYY-MM-DD) e 'Mediana', ordenada
    Data desc. Retorna (leitura_atual, leitura_semana_anterior_ou_None)."""
    if not readings:
        return None, None
    atual = readings[0]
    data_atual = date.fromisoformat(atual["Data"])
    alvo = data_atual - timedelta(days=7)

    candidata = None
    for r in readings[1:]:
        d = date.fromisoformat(r["Data"])
        if d <= alvo:
            candidata = r
            break
    return atual, candidata


def carregar_snapshot_anterior():
    if not os.path.exists(SNAPSHOT_PATH):
        return None
    try:
        with open(SNAPSHOT_PATH, "r", encoding="utf-8") as f:
            return json.load(f)
    except Exception as e:
        WARNINGS.append(f"[SNAPSHOT] Não foi possível ler {SNAPSHOT_PATH}: {e}")
        return None


def salvar_snapshot(indicadores_resultado):
    os.makedirs(os.path.dirname(SNAPSHOT_PATH), exist_ok=True)
    payload = {
        "gerado_em": datetime.now(TZ_BR).isoformat(),
        "data_referencia": TODAY_BR.isoformat(),
        "indicadores": indicadores_resultado,
    }
    try:
        with open(SNAPSHOT_PATH, "w", encoding="utf-8") as f:
            json.dump(payload, f, ensure_ascii=False, indent=2)
    except Exception as e:
        WARNINGS.append(f"[SNAPSHOT] Falha ao salvar {SNAPSHOT_PATH}: {e}")


# ---------------------------------------------------------------------------
# Fetch por indicador anual (IPCA, PIB Total, Câmbio) x (ANO1, ANO2)
# ---------------------------------------------------------------------------

def fetch_coluna_anual(indicador: str, ano: str):
    filtro = f"Indicador eq '{indicador}' and baseCalculo eq 0 and DataReferencia eq '{ano}'"
    url = build_odata_url("ExpectativasMercadoAnuais", filtro, top=15, orderby="Data desc")
    status, data = http_get_json(url)

    resultado = {
        "indicador": indicador,
        "ano": ano,
        "fonte": "olinda.bcb.gov.br (Expectativas de Mercado, ExpectativasMercadoAnuais)",
        "url": url,
        "http_status": status,
        "ok": False,
    }

    if status != 200:
        WARNINGS.append(f"[API] Status {status} inesperado para '{indicador}' ({ano}).")
        resultado["erro"] = data
        return resultado

    readings = data.get("value", [])
    if not readings:
        WARNINGS.append(f"[API] Sem leituras para '{indicador}' ({ano}).")
        resultado["erro"] = "sem_dados"
        return resultado

    atual, anterior = escolher_leitura_semana_anterior(readings)
    resultado.update({
        "ok": True,
        "leitura_atual": {"data": atual["Data"], "mediana": atual["Mediana"], "media": atual.get("Media")},
        "leitura_semana_anterior": (
            {"data": anterior["Data"], "mediana": anterior["Mediana"], "media": anterior.get("Media")}
            if anterior else None
        ),
        "janela_consultada": [r["Data"] for r in readings],
    })
    return resultado


# ---------------------------------------------------------------------------
# Fetch Selic (por reunião, sem ano direto)
# ---------------------------------------------------------------------------

def fetch_coluna_selic(reuniao: str, ano: str):
    filtro = f"Reuniao eq '{reuniao}' and baseCalculo eq 0"
    url = build_odata_url("ExpectativasMercadoSelic", filtro, top=15, orderby="Data desc")
    status, data = http_get_json(url)

    resultado = {
        "indicador": "Selic",
        "ano": ano,
        "reuniao_usada": reuniao,
        "fonte": "olinda.bcb.gov.br (Expectativas de Mercado, ExpectativasMercadoSelic)",
        "url": url,
        "http_status": status,
        "ok": False,
    }

    if status != 200:
        WARNINGS.append(f"[API] Status {status} inesperado para Selic ({reuniao}).")
        resultado["erro"] = data
        return resultado

    readings = data.get("value", [])
    if not readings:
        WARNINGS.append(f"[API] Sem leituras para Selic ({reuniao}).")
        resultado["erro"] = "sem_dados"
        return resultado

    atual, anterior = escolher_leitura_semana_anterior(readings)
    resultado.update({
        "ok": True,
        "leitura_atual": {"data": atual["Data"], "mediana": atual["Mediana"], "media": atual.get("Media")},
        "leitura_semana_anterior": (
            {"data": anterior["Data"], "mediana": anterior["Mediana"], "media": anterior.get("Media")}
            if anterior else None
        ),
        "janela_consultada": [r["Data"] for r in readings],
    })
    return resultado


# ---------------------------------------------------------------------------
# Formatação / tendência
# ---------------------------------------------------------------------------

def formatar_valor(indicador: str, mediana: float):
    if indicador == "Câmbio":
        return f"R$ {mediana:.2f}".replace(".", ",")
    return f"{mediana:.2f}%".replace(".", ",")


def calcular_tendencia(atual_mediana, anterior_mediana):
    """Compara os valores JÁ ARREDONDADOS (2 casas) usados no card - evita
    marcar 'alta/queda' por ruído de milésimos que não aparece no card."""
    if anterior_mediana is None:
        return None
    a = round(atual_mediana, 2)
    b = round(anterior_mediana, 2)
    if a == b:
        return "estavel"
    return "alta" if a > b else "queda"


# ---------------------------------------------------------------------------
# MAIN
# ---------------------------------------------------------------------------

def main():
    print("=== Boletim Focus - Portiagle ===")
    print(f"Data de referência (America/Sao_Paulo): {TODAY_BR.isoformat()}")
    print(f"Colunas de ano: {ANO1} / {ANO2}")
    print()

    reuniao_map, data_snapshot_selic = descobrir_reuniao_fim_de_ano()
    print(f"Reuniões Selic descobertas (fim de ano, snapshot de {data_snapshot_selic}): {reuniao_map}")
    if ANO1 not in reuniao_map or ANO2 not in reuniao_map:
        WARNINGS.append(
            f"[SELIC] Não encontrei reunião de fim de ano para {ANO1} e/ou {ANO2} "
            f"no snapshot mais recente ({reuniao_map})."
        )
    print()

    snapshot_anterior = carregar_snapshot_anterior()

    indicadores_saida = []
    snapshot_atual = {}

    def processar_coluna(indicador, ano, col, campo_snapshot):
        """Retorna (valor_fmt, tendencia, fallback_usado) para UMA coluna
        (um ano) especifica - a tendencia e sempre calculada e exibida por
        ano, nunca compartilhada entre as duas colunas do card (cada ano
        pode se mover em direcao diferente)."""
        if not col.get("ok"):
            return None, "sem_dados", False

        atual = col["leitura_atual"]["mediana"]
        anterior = col["leitura_semana_anterior"]["mediana"] if col["leitura_semana_anterior"] else None
        valor_fmt = formatar_valor(indicador, atual)
        tendencia = calcular_tendencia(atual, anterior)

        fallback_usado = False
        if tendencia is None and snapshot_anterior:
            prev = next(
                (i for i in snapshot_anterior.get("indicadores", []) if i.get("indicador_api") == indicador),
                None,
            )
            if prev and prev.get(campo_snapshot) is not None:
                tendencia = calcular_tendencia(atual, prev[campo_snapshot])
                fallback_usado = True

        return valor_fmt, (tendencia or "sem_historico"), fallback_usado, atual

    for indicador in INDICADORES_ANUAIS_ORDEM:
        print(f"--- {NOME_EXIBICAO[indicador]} ---")

        if indicador == "Selic":
            col1 = fetch_coluna_selic(reuniao_map.get(ANO1, ""), ANO1) if ANO1 in reuniao_map else {"ok": False, "erro": "reuniao_nao_encontrada", "ano": ANO1, "indicador": "Selic"}
            col2 = fetch_coluna_selic(reuniao_map.get(ANO2, ""), ANO2) if ANO2 in reuniao_map else {"ok": False, "erro": "reuniao_nao_encontrada", "ano": ANO2, "indicador": "Selic"}
        else:
            col1 = fetch_coluna_anual(indicador, ANO1)
            col2 = fetch_coluna_anual(indicador, ANO2)

        entry = {
            "nome": NOME_EXIBICAO[indicador],
            "indicador_api": indicador,
            "coluna_ano1": col1,
            "coluna_ano2": col2,
        }

        snapshot_entry = {"indicador_api": indicador}

        r1 = processar_coluna(indicador, ANO1, col1, "ano1_mediana")
        valor1_fmt, tendencia1, fallback1 = r1[0], r1[1], r1[2]
        entry["ano_atual"] = {"ano": ANO1, "valor": valor1_fmt, "tendencia": tendencia1, "tendencia_fallback_usado": fallback1}
        if col1.get("ok"):
            snapshot_entry["ano1_mediana"] = r1[3]
            print(f"  {ANO1}: {valor1_fmt}  (data leitura: {col1['leitura_atual']['data']}) -> {tendencia1}"
                  f"{' (via snapshot local)' if fallback1 else ''}")
        else:
            print(f"  [FALHOU] {ANO1}: {col1.get('erro')}")

        r2 = processar_coluna(indicador, ANO2, col2, "ano2_mediana")
        valor2_fmt, tendencia2, fallback2 = r2[0], r2[1], r2[2]
        entry["ano_seguinte"] = {"ano": ANO2, "valor": valor2_fmt, "tendencia": tendencia2, "tendencia_fallback_usado": fallback2}
        if col2.get("ok"):
            snapshot_entry["ano2_mediana"] = r2[3]
            print(f"  {ANO2}: {valor2_fmt}  (data leitura: {col2['leitura_atual']['data']}) -> {tendencia2}"
                  f"{' (via snapshot local)' if fallback2 else ''}")
        else:
            print(f"  [FALHOU] {ANO2}: {col2.get('erro')}")

        print()
        indicadores_saida.append(entry)
        snapshot_atual[indicador] = snapshot_entry

    salvar_snapshot(list(snapshot_atual.values()))

    report = {
        "gerado_em": datetime.now(TZ_BR).isoformat(),
        "data_referencia": TODAY_BR.isoformat(),
        "semana": f"Semana de {TODAY_BR.day} de "
                  f"{['janeiro','fevereiro','março','abril','maio','junho','julho','agosto','setembro','outubro','novembro','dezembro'][TODAY_BR.month-1]}"
                  f" de {TODAY_BR.year}",
        "reuniao_selic_map": reuniao_map,
        "indicadores": indicadores_saida,
        "rodape": "Projeções de mercado · Boletim Focus, Banco Central do Brasil",
        "warnings": WARNINGS,
    }

    print("=== AVISOS ===")
    if WARNINGS:
        for w in WARNINGS:
            print(f"  ⚠ {w}")
    else:
        print("  Nenhum aviso. Todas as leituras e tendências vieram direto da fonte, sem fallback.")

    out_path = os.path.join(BASE_DIR, "focus_resultado.json")
    with open(out_path, "w", encoding="utf-8") as f:
        json.dump(report, f, ensure_ascii=False, indent=2)
    print(f"\nRelatório completo salvo em: {out_path}")

    return report


if __name__ == "__main__":
    main()
