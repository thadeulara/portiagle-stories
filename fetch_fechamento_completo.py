#!/usr/bin/env python3
"""
fetch_fechamento_completo.py
Projeto: Automação do Fechamento de Mercado / Boletim Focus - Portiagle

Busca os 7 campos do Fechamento de Mercado:
  1. IBOVESPA
  2. NASDAQ
  3. S&P 500
  4. Dólar (USD/BRL)
  5. Bitcoin
  6. Maiores Altas (Ibovespa)
  7. Maiores Baixas (Ibovespa)

Fontes usadas (domínios liberados no sandbox):
  - brapi.dev      -> cotações de índices, câmbio, cripto e ranking de ações da B3
  - api.bcb.gov.br -> câmbio PTAX (Banco Central) como referência cruzada do dólar

Travas de segurança:
  T1 - Ticker fora da lista de 78 ativos confirmados da carteira teórica do
       Ibovespa aparecendo entre os 10 maiores altas/baixas do dia (universo
       B3 completo, não filtrado). Indica possível contaminação do ranking
       por ações de baixíssima liquidez (BDRs, FIIs, penny stocks).
  T2 - Data do dado retornado (convertida para America/Sao_Paulo) diferente
       da data de hoje. Indica possível dado zerado, defasado ou fora do
       pregão.
  T3 - Composição do Ibovespa possivelmente desatualizada: (a) a lista
       embutida no script (IBOV_TICKERS) difere do snapshot salvo em
       dados/ibovespa_composicao.json, ou (b) a data de hoje já passou do
       fim da vigência declarada (IBOV_LIST_VIGENCIA). Qualquer um dos dois
       sinaliza que a carteira pode ter sido revisada pela B3 (jan/mai/set)
       e a lista precisa ser atualizada.

IMPORTANTE sobre a lista de referência do Ibovespa:
  A lista abaixo foi obtida em tempo real, diretamente do endpoint oficial
  da B3 (GetPortfolioDay, índice IBOV) -- domínio fora do allowlist de rede
  do sandbox (brapi.dev, api.bcb.gov.br, finance.yahoo.com), buscado por uma
  ferramenta externa ao script. Por isso ela é um snapshot fixo (hardcoded),
  capturado na data indicada em IBOV_LIST_SOURCE_DATE, e este script SOZINHO
  não consegue re-buscá-la a cada execução (confirmado: curl para
  b3.com.br/sistemaswebb3-listados.b3.com.br retorna bloqueio do proxy do
  sandbox). A carteira teórica do Ibovespa é revista pela B3 a cada
  quadrimestre (janeiro, maio, setembro). Para automatizar de verdade a
  rebusca, libere b3.com.br (ou sistemaswebb3-listados.b3.com.br) no
  allowlist do sandbox; até lá, a trava T3 abaixo é o melhor substituto
  possível (checagem de consistência + validade de vigência).

  NOTA (correção de registro): a lista já havia sido capturada numa sessão
  anterior (dados/ibovespa_composicao.json, fonte dadosdemercado.com.br) e o
  texto daquele arquivo dizia "77 tickers confirmados" -- mas o array
  salvo ali sempre teve 78 tickers; era um erro de contagem no texto, não
  uma mudança real de composição. A busca direta ao endpoint oficial da B3
  feita nesta sessão bate 100% (mesmos 78 tickers) com aquele snapshot
  anterior. Não houve rebalanceamento entre as duas capturas.

CONFIG (token brapi.dev):
  O token não fica mais escrito no código. Ele é lido de "config.json",
  na mesma pasta deste script, no formato: {"BRAPI_TOKEN": "seu_token"}.
  Isso facilita trocar o token sem mexer no código e reduz o risco de
  vazamento caso o script seja compartilhado.
"""

import json
import os
import sys
import urllib.request
import urllib.error
import urllib.parse
from datetime import datetime, date
from zoneinfo import ZoneInfo

import dolar_comercial

# ---------------------------------------------------------------------------
# CONFIG
# ---------------------------------------------------------------------------

CONFIG_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "config.json")


def _load_brapi_token():
    """Le o token da brapi.dev de config.json (mesma pasta deste script).
    Nunca deixe o token escrito direto no codigo -- fica em arquivo separado
    para facilitar troca futura e reduzir risco de vazamento caso o script
    seja compartilhado."""
    if not os.path.exists(CONFIG_PATH):
        print(f"ERRO: arquivo de configuração não encontrado em {CONFIG_PATH}\n"
              'Crie um config.json com: {"BRAPI_TOKEN": "seu_token"}')
        sys.exit(1)
    try:
        with open(CONFIG_PATH, "r", encoding="utf-8") as f:
            cfg = json.load(f)
    except Exception as e:
        print(f"ERRO: não foi possível ler/parsear {CONFIG_PATH}: {e}")
        sys.exit(1)
    token = cfg.get("BRAPI_TOKEN")
    if not token:
        print(f"ERRO: chave 'BRAPI_TOKEN' ausente ou vazia em {CONFIG_PATH}")
        sys.exit(1)
    return token


BRAPI_TOKEN = _load_brapi_token()
BRAPI_BASE = "https://brapi.dev/api"
BCB_BASE = "https://api.bcb.gov.br"

TZ_BR = ZoneInfo("America/Sao_Paulo")
TODAY_BR = datetime.now(TZ_BR).date()

# Lista de referência: carteira teórica do Ibovespa (78 ativos), capturada
# em tempo real via B3 (sistemaswebb3-listados.b3.com.br/indexProxy/indexCall/
# GetPortfolioDay) nesta sessão de automação.
IBOV_LIST_SOURCE = "B3 - carteira set-dez/2026 (lista de jul/2026 + TEND3, - RECV3/SLCE3, conforme comunicado B3 de 31/08/2026)"
IBOV_LIST_SOURCE_DATE = "2026-10-27"
IBOV_LIST_VIGENCIA = "08/09/2026 a 31/12/2026"
IBOV_LIST_VIGENCIA_FIM = date(2026, 12, 31)

# Snapshot local usado pela trava T3 para detectar mudança de composição
# entre execuções (o script sozinho não alcança b3.com.br dentro do sandbox).
IBOV_SNAPSHOT_PATH = os.path.join(
    os.path.dirname(os.path.abspath(__file__)), "dados", "ibovespa_composicao.json"
)

IBOV_TICKERS = sorted(set("""
ALOS3 ABEV3 ASAI3 AURE3 AXIA3 AZZA3 B3SA3 BBSE3 BBDC3 BBDC4 BRAP4 BBAS3
BRAV3 BPAC11 CXSE3 CEAB3 CMIG4 COGN3 CSMG3 CPLE3 CSAN3 CPFE3 CMIN3
CURY3 CYRE3 DIRR3 EMBJ3 ENGI11 ENEV3 EGIE3 EQTL3 FLRY3 GGBR4 GOAU4 HAPV3
HYPE3 IGTI11 ISAE4 ITSA4 ITUB4 KLBN11 RENT3 LREN3 MGLU3 POMO4 MBRF3 BEEF3
MOTV3 MRVE3 MULT3 NATU3 PETR3 PETR4 PSSA3 PRIO3 RADL3 RDOR3 RAIL3 TEND3
SBSP3 SANB11 CSNA3 SMFT3 SUZB3 TAEE11 VIVT3 TIMS3 TOTS3 UGPA3 USIM5
VALE3 VAMO3 VBBR3 VIVA3 WEGE3 YDUQ3
""".split()))
# 2026-08-27: BRKM5 removido — B3 excluiu Braskem (BRKM3/BRKM5) do Ibovespa em
# 25/08/2026 (recuperação extrajudicial), fora do ciclo normal de revisão.
# Lista caiu de 78 para 77 tickers. Ver aviso em dados/ibovespa_composicao.json.

# 2026-10-27: carteira set-dez/2026 (vigente desde 08/09/2026): entrou TEND3; saíram RECV3 e SLCE3. 77 -> 76.
assert len(IBOV_TICKERS) == 76, f"Lista IBOV com {len(IBOV_TICKERS)} tickers, esperado 76"

WARNINGS = []


# ---------------------------------------------------------------------------
# HTTP helpers
# ---------------------------------------------------------------------------

def http_get_json(url: str, timeout: int = 20):
    req = urllib.request.Request(url, headers={"User-Agent": "Portiagle-Fechamento/1.0"})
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


def brapi_quote(symbol: str):
    url = f"{BRAPI_BASE}/quote/{urllib.parse.quote(symbol, safe='')}?token={BRAPI_TOKEN}"
    status, data = http_get_json(url)
    return status, data, url


def brapi_list(sort_order: str, limit: int = 2000):
    url = (f"{BRAPI_BASE}/quote/list?sortBy=change&sortOrder={sort_order}"
           f"&limit={limit}&token={BRAPI_TOKEN}")
    status, data = http_get_json(url)
    return status, data, url


def bcb_ptax_ultimos(n: int = 5):
    url = f"{BCB_BASE}/dados/serie/bcdata.sgs.1/dados/ultimos/{n}?formato=json"
    status, data = http_get_json(url)
    return status, data, url


# ---------------------------------------------------------------------------
# Date-match check (trava 2)
# ---------------------------------------------------------------------------

def check_date_trava(campo: str, iso_timestamp_utc: str):
    """Compara a data (em America/Sao_Paulo) do timestamp retornado pela API
    com a data de hoje. Registra aviso em WARNINGS se não bater."""
    try:
        dt_utc = datetime.fromisoformat(iso_timestamp_utc.replace("Z", "+00:00"))
        dt_br = dt_utc.astimezone(TZ_BR)
        data_dado = dt_br.date()
    except Exception as e:
        WARNINGS.append(f"[T2] Não foi possível interpretar a data retornada para '{campo}': {iso_timestamp_utc!r} ({e})")
        return None, None

    if data_dado != TODAY_BR:
        WARNINGS.append(
            f"[T2] Campo '{campo}': data do dado ({data_dado.isoformat()}) "
            f"difere da data de hoje ({TODAY_BR.isoformat()})."
        )
    return data_dado, dt_br


def check_date_trava_br_string(campo: str, data_br_str: str):
    """Para fontes que já retornam data no formato dd/mm/aaaa (ex.: BCB)."""
    try:
        d, m, y = data_br_str.split("/")
        data_dado = date(int(y), int(m), int(d))
    except Exception as e:
        WARNINGS.append(f"[T2] Não foi possível interpretar a data (BCB) para '{campo}': {data_br_str!r} ({e})")
        return None
    if data_dado != TODAY_BR:
        WARNINGS.append(
            f"[T2] Campo '{campo}': data do dado ({data_dado.isoformat()}) "
            f"difere da data de hoje ({TODAY_BR.isoformat()})."
        )
    return data_dado


# ---------------------------------------------------------------------------
# Trava 3: consistência da composição do Ibovespa
# ---------------------------------------------------------------------------

def check_composicao_trava():
    """T3a: compara IBOV_TICKERS com o snapshot salvo em disco.
    T3b: avisa se a vigência declarada já expirou."""
    resultado = {
        "snapshot_path": IBOV_SNAPSHOT_PATH,
        "snapshot_encontrado": False,
        "lista_bate_com_snapshot": None,
        "vigencia_expirada": TODAY_BR > IBOV_LIST_VIGENCIA_FIM,
    }

    if resultado["vigencia_expirada"]:
        WARNINGS.append(
            f"[T3] A vigência declarada da carteira do Ibovespa ({IBOV_LIST_VIGENCIA}) "
            f"terminou em {IBOV_LIST_VIGENCIA_FIM.isoformat()} e hoje é {TODAY_BR.isoformat()}. "
            "A B3 revisa a carteira em jan/mai/set -- provavelmente já existe uma nova "
            "vigência. Atualize IBOV_TICKERS (via B3 GetPortfolioDay, fora do sandbox) "
            "antes de confiar no campo Maiores Altas/Baixas."
        )

    if os.path.exists(IBOV_SNAPSHOT_PATH):
        resultado["snapshot_encontrado"] = True
        try:
            with open(IBOV_SNAPSHOT_PATH, "r", encoding="utf-8") as f:
                snapshot = json.load(f)
            snapshot_tickers = set(snapshot.get("tickers", []))
            bate = snapshot_tickers == set(IBOV_TICKERS)
            resultado["lista_bate_com_snapshot"] = bate
            resultado["snapshot_capturado_em"] = snapshot.get("capturado_em")
            if not bate:
                diff_novos = sorted(set(IBOV_TICKERS) - snapshot_tickers)
                diff_saiu = sorted(snapshot_tickers - set(IBOV_TICKERS))
                WARNINGS.append(
                    "[T3] A lista IBOV_TICKERS embutida no script difere do snapshot salvo "
                    f"em '{IBOV_SNAPSHOT_PATH}' (capturado em {snapshot.get('capturado_em')}). "
                    f"Entraram: {diff_novos or '—'} | Saíram: {diff_saiu or '—'}. "
                    "Verifique se houve rebalanceamento da carteira e atualize os dois arquivos."
                )
        except Exception as e:
            WARNINGS.append(f"[T3] Não foi possível ler/comparar o snapshot '{IBOV_SNAPSHOT_PATH}': {e}")
    else:
        WARNINGS.append(
            f"[T3] Snapshot de composição não encontrado em '{IBOV_SNAPSHOT_PATH}' -- "
            "não é possível comparar contra a execução anterior. Criando um agora."
        )
        try:
            os.makedirs(os.path.dirname(IBOV_SNAPSHOT_PATH), exist_ok=True)
            with open(IBOV_SNAPSHOT_PATH, "w", encoding="utf-8") as f:
                json.dump({
                    "indice": "IBOV",
                    "fonte": IBOV_LIST_SOURCE,
                    "carteira_valida": IBOV_LIST_VIGENCIA,
                    "capturado_em": IBOV_LIST_SOURCE_DATE,
                    "tickers": IBOV_TICKERS,
                }, f, ensure_ascii=False, indent=2)
            resultado["snapshot_criado_agora"] = True
        except Exception as e:
            WARNINGS.append(f"[T3] Falha ao criar snapshot inicial: {e}")

    return resultado


# ---------------------------------------------------------------------------
# Campos 1-5: quotes simples via brapi
# ---------------------------------------------------------------------------

def fetch_simple_field(nome: str, symbol: str, moeda: str):
    captured_at = datetime.now(TZ_BR).isoformat()
    status, data, url = brapi_quote(symbol)

    resultado = {
        "campo": nome,
        "symbol": symbol,
        "fonte": "brapi.dev",
        "url": url,
        "http_status": status,
        "capturado_em": captured_at,
        "ok": False,
    }

    if status == 403:
        WARNINGS.append(f"[REDE] 403 Forbidden ao buscar '{nome}' ({symbol}) em brapi.dev.")
        resultado["erro"] = data
        return resultado

    if status != 200:
        WARNINGS.append(f"[API] Status {status} inesperado ao buscar '{nome}' ({symbol}): {data}")
        resultado["erro"] = data
        return resultado

    results = data.get("results") or []
    if not results:
        WARNINGS.append(f"[API] Resposta sem 'results' para '{nome}' ({symbol}).")
        resultado["erro"] = data
        return resultado

    r = results[0]
    resultado.update({
        "ok": True,
        "nome_completo": r.get("longName") or r.get("shortName"),
        "preco": r.get("regularMarketPrice"),
        "variacao": r.get("regularMarketChange"),
        "variacao_pct": r.get("regularMarketChangePercent"),
        "moeda": r.get("currency", moeda),
        "data_mercado_utc": r.get("regularMarketTime"),
    })

    if r.get("regularMarketTime"):
        data_dado, dt_br = check_date_trava(nome, r["regularMarketTime"])
        resultado["data_mercado_br"] = data_dado.isoformat() if data_dado else None
        resultado["hora_mercado_br"] = dt_br.strftime("%H:%M:%S") if dt_br else None

    return resultado


# ---------------------------------------------------------------------------
# Campo 4 (extra): Dólar - cross-check via BCB PTAX
# ---------------------------------------------------------------------------

def fetch_ptax_crosscheck():
    captured_at = datetime.now(TZ_BR).isoformat()
    status, data, url = bcb_ptax_ultimos(5)

    resultado = {
        "fonte": "api.bcb.gov.br (PTAX, série 1 - dólar venda)",
        "url": url,
        "http_status": status,
        "capturado_em": captured_at,
        "ok": False,
    }

    if status != 200 or not isinstance(data, list) or not data:
        WARNINGS.append(f"[API] Falha ao buscar PTAX no BCB para cross-check do dólar: status={status}, data={data}")
        resultado["erro"] = data
        return resultado

    ultimo = data[-1]
    resultado.update({
        "ok": True,
        "data_br": ultimo.get("data"),
        "valor": ultimo.get("valor"),
        "ultimos": data,
    })
    if ultimo.get("data"):
        check_date_trava_br_string("Dólar (cross-check BCB/PTAX)", ultimo["data"])

    return resultado


# ---------------------------------------------------------------------------
# Campo 4: Dólar comercial de fechamento (substitui a PTAX da brapi na arte)
# ---------------------------------------------------------------------------

def aplicar_dolar_comercial(report):
    """A cotação USDBRL da brapi é a PTAX do BC (~13h). Aqui buscamos o dólar
    comercial das 17h (ver dolar_comercial.py). Se der certo, ele vira o campo
    "dolar" da arte e a PTAX da brapi fica guardada em "dolar_ptax_brapi". Se
    falhar, a arte segue com a PTAX e o rótulo muda para "DÓLAR PTAX"."""
    campos = report["campos"]
    ptax_brapi = campos["dolar"]
    ptax_brapi["tipo"] = "ptax"
    ptax_bcb = campos.get("dolar_ptax_crosscheck") or {}
    try:
        ptax_hoje = float(ptax_bcb.get("valor")) if ptax_bcb.get("ok") else None
    except (TypeError, ValueError):
        ptax_hoje = None
    datas = dolar_comercial.datas_ptax_de(ptax_bcb.get("ultimos"))
    if not datas:
        # Sem a PTAX do BCB, o dia util anterior sai do calendario de feriados.
        datas = dolar_comercial.dias_uteis_calendario(TODAY_BR)
        WARNINGS.append("[DOLAR] PTAX do BCB indisponível; dia útil anterior tirado do calendário de feriados.")

    reserva = os.environ.get("DOLAR_GRAFICO_JSON", "").strip() or None
    chart, origem, erros = dolar_comercial.baixar_grafico(arquivo_reserva=reserva)
    if erros:
        WARNINGS.append("[DOLAR] Tentativas que falharam: " + " | ".join(erros)[:600])
    if chart is None:
        WARNINGS.append("[DOLAR] Dólar comercial indisponível; arte usa a PTAX com rótulo DÓLAR PTAX.")
        return
    com = dolar_comercial.calcular(chart, TODAY_BR, datas, ptax_hoje)
    com["url"] = origem
    com["capturado_em"] = datetime.now(TZ_BR).isoformat()
    if not com.get("ok"):
        WARNINGS.append(f"[DOLAR] Dólar comercial descartado ({com.get('erro')}); arte usa a PTAX com rótulo DÓLAR PTAX.")
        campos["dolar_comercial_falhou"] = com
        return
    campos["dolar_ptax_brapi"] = ptax_brapi
    campos["dolar"] = com


# ---------------------------------------------------------------------------
# Campos 6-7: Maiores Altas / Maiores Baixas
# ---------------------------------------------------------------------------

def fetch_altas_baixas():
    captured_at = datetime.now(TZ_BR).isoformat()

    status_desc, data_desc, url_desc = brapi_list("desc")
    status_asc, data_asc, url_asc = brapi_list("asc")

    resultado = {
        "fonte": "brapi.dev (/api/quote/list, ranking por variação % no dia)",
        "url_altas": url_desc,
        "url_baixas": url_asc,
        "http_status_altas": status_desc,
        "http_status_baixas": status_asc,
        "capturado_em": captured_at,
        "ok": False,
    }

    if status_desc == 403 or status_asc == 403:
        WARNINGS.append("[REDE] 403 Forbidden ao buscar ranking de altas/baixas em brapi.dev.")
        resultado["erro"] = {"desc": data_desc, "asc": data_asc}
        return resultado

    if status_desc != 200 or status_asc != 200:
        WARNINGS.append(f"[API] Status inesperado no ranking de altas/baixas: altas={status_desc}, baixas={status_asc}")
        resultado["erro"] = {"desc": data_desc, "asc": data_asc}
        return resultado

    stocks_desc = data_desc.get("stocks") or []
    stocks_asc = data_asc.get("stocks") or []

    # --- Trava 1: checar os 10 maiores movimentos do dia (universo B3
    # completo, SEM filtrar por Ibovespa) contra a lista de 78 confirmados.
    top10_altas_raw = stocks_desc[:10]
    top10_baixas_raw = stocks_asc[:10]

    fora_da_lista = []
    for s in top10_altas_raw + top10_baixas_raw:
        cod = s.get("stock")
        if cod and cod not in IBOV_TICKERS:
            fora_da_lista.append(cod)

    if fora_da_lista:
        WARNINGS.append(
            "[T1] Ticker(s) fora dos 78 confirmados do Ibovespa entre os 10 "
            f"maiores movimentos do dia (universo B3 completo): {sorted(set(fora_da_lista))}. "
            "Esses tickers foram EXCLUÍDOS do campo Maiores Altas/Baixas do boletim "
            "(que é filtrado apenas para ativos do Ibovespa)."
        )

    # --- Filtragem: Maiores Altas / Baixas do boletim = apenas ativos do
    # Ibovespa (os 78 confirmados), ordenados por variação %.
    altas_ibov = [s for s in stocks_desc if s.get("stock") in IBOV_TICKERS][:3]
    baixas_ibov = [s for s in stocks_asc if s.get("stock") in IBOV_TICKERS][:3]

    if len(altas_ibov) < 3 or len(baixas_ibov) < 3:
        WARNINGS.append(
            f"[API] Menos de 3 ativos do Ibovespa encontrados no ranking "
            f"(altas={len(altas_ibov)}, baixas={len(baixas_ibov)})."
        )

    resultado.update({
        "ok": True,
        "maiores_altas_ibov": [
            {"ticker": s["stock"], "nome": s.get("name"), "variacao_pct": s.get("change"), "preco": s.get("close")}
            for s in altas_ibov
        ],
        "maiores_baixas_ibov": [
            {"ticker": s["stock"], "nome": s.get("name"), "variacao_pct": s.get("change"), "preco": s.get("close")}
            for s in baixas_ibov
        ],
        "top10_altas_raw_b3_completo": [s.get("stock") for s in top10_altas_raw],
        "top10_baixas_raw_b3_completo": [s.get("stock") for s in top10_baixas_raw],
        "tickers_fora_da_lista_ibov_no_top10": sorted(set(fora_da_lista)),
    })

    return resultado


# ---------------------------------------------------------------------------
# MAIN
# ---------------------------------------------------------------------------

def main():
    print(f"=== Fechamento de Mercado / Boletim Focus - Portiagle ===")
    print(f"Data de referência (America/Sao_Paulo): {TODAY_BR.isoformat()}")
    print(f"Lista Ibovespa de referência: {len(IBOV_TICKERS)} tickers "
          f"(fonte: {IBOV_LIST_SOURCE}, capturada em {IBOV_LIST_SOURCE_DATE}, "
          f"vigência {IBOV_LIST_VIGENCIA})")
    print()

    composicao_check = check_composicao_trava()

    report = {
        "data_referencia": TODAY_BR.isoformat(),
        "gerado_em": datetime.now(TZ_BR).isoformat(),
        "ibov_lista_referencia": {
            "quantidade": len(IBOV_TICKERS),
            "fonte": IBOV_LIST_SOURCE,
            "capturada_em": IBOV_LIST_SOURCE_DATE,
            "vigencia": IBOV_LIST_VIGENCIA,
        },
        "trava_t3_composicao": composicao_check,
        "campos": {},
    }

    report["campos"]["ibovespa"] = fetch_simple_field("IBOVESPA", "^BVSP", "BRL")
    report["campos"]["nasdaq"] = fetch_simple_field("NASDAQ", "^IXIC", "USD")
    report["campos"]["sp500"] = fetch_simple_field("S&P 500", "^GSPC", "USD")
    report["campos"]["dolar"] = fetch_simple_field("Dólar (USD/BRL)", "USDBRL=X", "BRL")
    report["campos"]["dolar_ptax_crosscheck"] = fetch_ptax_crosscheck()
    aplicar_dolar_comercial(report)
    report["campos"]["bitcoin"] = fetch_simple_field("Bitcoin (BTC/USD)", "BTC-USD", "USD")
    report["campos"]["altas_baixas"] = fetch_altas_baixas()

    report["warnings"] = WARNINGS

    # ---- Impressão legível ----
    def fmt_simple(nome, campo):
        if not campo.get("ok"):
            print(f"[FALHOU] {nome}: http_status={campo.get('http_status')} erro={campo.get('erro')}")
            return
        print(f"{nome}: {campo['preco']} {campo['moeda']} "
              f"({campo['variacao']:+} / {campo['variacao_pct']:+.2f}%)")
        print(f"  Fonte: {campo['fonte']} ({campo['url']})")
        print(f"  Capturado em: {campo['capturado_em']}")
        print(f"  Data/hora do dado (BR): {campo.get('data_mercado_br')} {campo.get('hora_mercado_br')}")
        if campo.get("tipo"):
            print(f"  Tipo: {campo['tipo']}" + (f" (base {campo['base_anterior']} em {campo['data_base']} {campo['hora_base']})" if campo.get("base_anterior") else ""))

    print("--- 1. IBOVESPA ---")
    fmt_simple("IBOVESPA", report["campos"]["ibovespa"])
    print()

    print("--- 2. NASDAQ ---")
    fmt_simple("NASDAQ Composite", report["campos"]["nasdaq"])
    print()

    print("--- 3. S&P 500 ---")
    fmt_simple("S&P 500", report["campos"]["sp500"])
    print()

    print("--- 4. Dólar (USD/BRL) ---")
    fmt_simple("Dólar", report["campos"]["dolar"])
    ptax = report["campos"]["dolar_ptax_crosscheck"]
    if ptax.get("ok"):
        print(f"  Cross-check PTAX/BCB: R$ {ptax['valor']} em {ptax['data_br']} (fonte: {ptax['fonte']})")
    else:
        print(f"  Cross-check PTAX/BCB indisponível: {ptax.get('erro')}")
    print()

    print("--- 5. Bitcoin ---")
    fmt_simple("Bitcoin", report["campos"]["bitcoin"])
    print()

    ab = report["campos"]["altas_baixas"]
    print("--- 6. Maiores Altas (Ibovespa) ---")
    if ab.get("ok"):
        print(f"  Fonte: {ab['fonte']} ({ab['url_altas']})")
        print(f"  Capturado em: {ab['capturado_em']}")
        for i, s in enumerate(ab["maiores_altas_ibov"], 1):
            print(f"  {i}. {s['ticker']} ({s['nome']}): {s['variacao_pct']:+.2f}% -> R$ {s['preco']}")
    else:
        print(f"  [FALHOU] {ab.get('erro')}")
    print()

    print("--- 7. Maiores Baixas (Ibovespa) ---")
    if ab.get("ok"):
        print(f"  Fonte: {ab['fonte']} ({ab['url_baixas']})")
        print(f"  Capturado em: {ab['capturado_em']}")
        for i, s in enumerate(ab["maiores_baixas_ibov"], 1):
            print(f"  {i}. {s['ticker']} ({s['nome']}): {s['variacao_pct']:+.2f}% -> R$ {s['preco']}")
    else:
        print(f"  [FALHOU] {ab.get('erro')}")
    print()

    print("=== TRAVAS DE SEGURANÇA ===")
    if WARNINGS:
        for w in WARNINGS:
            print(f"  ⚠ {w}")
    else:
        print("  Nenhum aviso disparado. Nenhum ticker fora da lista Ibovespa nos 10 "
              "maiores movimentos, e todas as datas dos dados batem com hoje.")
    print()

    out_path = "fechamento_completo_resultado.json"
    with open(out_path, "w", encoding="utf-8") as f:
        json.dump(report, f, ensure_ascii=False, indent=2)
    print(f"Relatório completo salvo em: {out_path}")

    return report


if __name__ == "__main__":
    main()
