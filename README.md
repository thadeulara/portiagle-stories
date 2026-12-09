# portiagle-stories

Scripts dos Stories automáticos da Portiagle (Fechamento de Mercado, Boletim Focus, Decisão do Copom, Decisão do Fed), versão visual clara.

Uso: `python3 rodar_story.py <fechamento|focus|selic|fed> [AAAA-MM-DD]`
O token da brapi vem da variável de ambiente `BRAPI_TOKEN` (nunca versionado).
Última linha: `RESULTADO=OK PNG=<caminho>` ou `RESULTADO=BLOQUEADO MOTIVO=<motivo>`.

Feed (4:5, 1080x1350) das decisões: `python3 feed_decisao.py <fed|selic> <saida.png> [AAAA-MM-DD]` (Copom: rodar `fetch_focus.py` antes).
