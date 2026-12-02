#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
rodar_story.py <focus|fechamento>
Executor da nuvem: roda fetch + travas + render e imprime uma linha final
  RESULTADO=OK PNG=<caminho>
ou
  RESULTADO=BLOQUEADO MOTIVO=<texto>
O token da brapi vem da variavel de ambiente BRAPI_TOKEN (grava config.json).
Nao publica nada: a publicacao e feita pela tarefa agendada depois do OK.
"""
import json
import os
import subprocess
import sys
from datetime import datetime
from zoneinfo import ZoneInfo
from pathlib import Path

BASE = Path(__file__).resolve().parent
HOJE = datetime.now(ZoneInfo("America/Sao_Paulo")).date()


def bloquear(motivo):
    print(f"RESULTADO=BLOQUEADO MOTIVO={motivo}")
    sys.exit(2)


def run(cmd):
    p = subprocess.run([sys.executable] + cmd, cwd=BASE, capture_output=True, text=True)
    print(p.stdout[-6000:])
    if p.returncode != 0:
        print(p.stderr[-3000:])
        bloquear(f"script {cmd[0]} terminou com erro (codigo {p.returncode})")


def checar_fechamento(d):
    if d.get("data_referencia") != HOJE.isoformat():
        bloquear(f"data de referencia {d.get('data_referencia')} diferente de hoje {HOJE}")
    for nome in ["ibovespa", "sp500", "dolar", "bitcoin", "altas_baixas"]:
        c = d["campos"].get(nome) or {}
        if not c.get("ok"):
            bloquear(f"campo {nome} falhou na fonte")
    ib = d["campos"]["ibovespa"]
    if ib.get("data_mercado_br") != HOJE.isoformat():
        bloquear(f"Ibovespa sem pregao hoje (ultimo dado {ib.get('data_mercado_br')}) - feriado ou mercado fechado")
    ab = d["campos"]["altas_baixas"]
    if len(ab.get("maiores_altas_ibov", [])) < 3 or len(ab.get("maiores_baixas_ibov", [])) < 3:
        bloquear("menos de 3 maiores altas/baixas do Ibovespa")
    for w in d.get("warnings", []):
        if w.startswith("[T3]"):
            bloquear("trava T3 (composicao do Ibovespa): " + w[:300])
        if w.startswith("[T2]") and "PTAX" not in w:
            bloquear("trava T2 (data do dado): " + w[:300])


def checar_focus(d):
    for ind in d.get("indicadores", []):
        for col in ("ano_atual", "ano_seguinte"):
            if ind.get(col, {}).get("valor") in (None, "", "—"):
                bloquear(f"{ind.get('nome')} {col} sem valor")
    if len(d.get("indicadores", [])) != 4:
        bloquear("numero de indicadores diferente de 4")


def main():
    tipo = sys.argv[1] if len(sys.argv) > 1 else ""
    token = os.environ.get("BRAPI_TOKEN", "")
    if token:
        (BASE / "config.json").write_text(json.dumps({"BRAPI_TOKEN": token}), encoding="utf-8")
    out_dir = BASE / "saida"
    out_dir.mkdir(exist_ok=True)
    stamp = HOJE.strftime("%d-%m-%Y")

    if tipo == "fechamento":
        if not token:
            bloquear("BRAPI_TOKEN ausente")
        if HOJE.weekday() >= 5:
            bloquear("fim de semana")
        run(["fetch_fechamento_completo.py"])
        d = json.loads((BASE / "fechamento_completo_resultado.json").read_text(encoding="utf-8"))
        checar_fechamento(d)
        png = out_dir / f"fechamento_{stamp}.png"
        run(["render_fechamento_final.py", "fechamento_completo_resultado.json", str(png)])
    elif tipo == "focus":
        run(["fetch_focus.py"])
        d = json.loads((BASE / "focus_resultado.json").read_text(encoding="utf-8"))
        checar_focus(d)
        png = out_dir / f"focus_{stamp}.png"
        run(["render_focus_final.py", "focus_resultado.json", str(png)])
    elif tipo == "selic":
        run(["fetch_focus.py"])
        png = out_dir / f"selic_{stamp}.png"
        args = [sys.executable, "render_selic_story.py", str(png)] + sys.argv[2:3]
        p = subprocess.run(args, cwd=BASE, capture_output=True, text=True)
        print(p.stdout[-3000:])
        if "SELIC_OK" not in p.stdout:
            linha = [l for l in p.stdout.splitlines() if l.startswith("SELIC_BLOQUEADO")]
            bloquear(linha[-1].replace("SELIC_BLOQUEADO ", "") if linha else "erro no render da Selic: " + p.stderr[-500:])
    elif tipo == "fed":
        png = out_dir / f"fed_{stamp}.png"
        args = [sys.executable, "render_fed_story.py", str(png)] + sys.argv[2:3]
        p = subprocess.run(args, cwd=BASE, capture_output=True, text=True)
        print(p.stdout[-3000:])
        if "FED_OK" not in p.stdout:
            linha = [l for l in p.stdout.splitlines() if l.startswith("FED_BLOQUEADO")]
            bloquear(linha[-1].replace("FED_BLOQUEADO ", "") if linha else "erro no render do Fed: " + p.stderr[-500:])
    else:
        bloquear("tipo invalido (use focus, fechamento, selic ou fed)")

    if not png.exists():
        bloquear("PNG nao foi gerado")
    print(f"RESULTADO=OK PNG={png}")


if __name__ == "__main__":
    main()
