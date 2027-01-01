"""Gera o corpo HTML do e-mail diario a partir de docs/data/summary.json."""

import json
import os
from datetime import UTC, datetime, timedelta, timezone

from fontes import FONTES, LIMITE_PADRAO
from unidades import BPS, PCT, formata

ROOT = os.path.join(os.path.dirname(__file__), "..")
SUMMARY = os.path.join(ROOT, "docs", "data", "summary.json")
OUT = os.path.join(ROOT, "email_body.html")

PAGES_URL = os.environ.get("PAGES_URL", "")


# Brasilia nao tem horario de verao desde 2019; offset fixo evita depender do
# banco de fusos do runner.
BRASILIA = timezone(timedelta(hours=-3))

# Contrato cotado em taxa e ajustado com 3 casas na B3 (DI1, FRC). Com 2, o DI de
# 13,552 saia 13,55 ao lado de uma variacao de "-4,7 bps" que o leitor nao
# conseguia refazer.
CASAS_TAXA = 3


def casas(it: dict) -> int:
    return CASAS_TAXA if it.get("var_unit") == BPS else 2


def fmt_momento(iso) -> str:
    """Instante em UTC -> "23/12/2026, 15h50 (Brasilia)". Sem data valida, "-"."""
    try:
        t = datetime.fromisoformat(str(iso))
    except ValueError:
        return "-"
    if t.tzinfo is None:
        t = t.replace(tzinfo=UTC)
    return t.astimezone(BRASILIA).strftime("%d/%m/%Y, %Hh%M (Brasília)")


def fmt(v, casas=2):
    if v is None:
        return "-"
    return f"{v:,.{casas}f}".replace(",", "X").replace(".", ",").replace("X", ".")


def fmt_date(iso):
    if not iso:
        return "-"
    s = str(iso)
    if len(s) >= 10 and s[4] == "-" and s[7] == "-":
        return f"{s[8:10]}/{s[5:7]}/{s[0:4]}"
    return s


def ref_html(it: dict) -> str:
    """Celula "Ref.": a data do item, o atraso em dias uteis e o que a data nao
    conta.

    `defasagem_du` vem pronto do summary.json (build_site.py) e cobre a fonte
    que publica atrasada. As duas marcas abaixo cobrem o caso oposto -- data em
    dia, numero enganoso:

      sem negocio  nao negociou e repetiu o ajuste do pregao anterior. Foi o que fazia o boi
                   gordo sair com "+0,00%" e a data do ultimo pregao em
                   12/2026: contrato em vencimento, sem negocio, ajuste
                   herdado. Data certa, preco de outro dia.
      rolagem      o vencimento de referencia mudou neste pregao. A variacao ao
                   lado ja compara o MESMO vencimento (build_site.py,
                   `variacao_no_mesmo_venc`); a marca existe para o leitor
                   entender por que o nivel deu um degrau.
    """
    txt = fmt_date(it.get("date"))
    n = it.get("defasagem_du") or 0
    if n > 0:
        rotulo = "dia útil" if n == 1 else "dias úteis"
        txt = f"<span style='color:#c0392b'>{txt}<br>{n} {rotulo} atrás</span>"
    marcas = [
        m
        for m, ligada in (("sem negócio", it.get("sem_negocio")), ("rolagem", it.get("rolagem")))
        if ligada
    ]
    if marcas:
        txt += "<br><span style='color:#8a6410'>" + " · ".join(marcas) + "</span>"
    return txt


def mensagens_atraso(frescor: dict) -> list:
    """Mensagens de aviso para fontes com atraso acima do limite tolerado.

    Funcao pura (testavel sem disco). Nome e limite vem do proprio `frescor`
    (gravado por build_site.py a partir de fontes.py); se faltarem, cai em
    fontes.py. `dias` ausente/None nao gera aviso -- e "sem informacao", nao
    "defasado". Ordem alfabetica pelas chaves.
    """
    msgs = []
    for k, v in sorted(frescor.items()):
        rotulo_pad, limite_pad = FONTES.get(k, (k, LIMITE_PADRAO))
        limite = v.get("limite", limite_pad)
        if v.get("dias") is not None and v["dias"] > limite:
            msgs.append(
                f"{v.get('nome', rotulo_pad)} parado em {fmt_date(v.get('last_date'))} ({v['dias']} dias)"
            )
    return msgs


def main():
    with open(SUMMARY, encoding="utf-8") as f:
        s = json.load(f)
    last = s.get("last_date", "-")
    rows = []
    for it in s.get("items", []):
        var = it.get("variation")
        color = "#666" if var is None else ("#0a7a2f" if var >= 0 else "#c0392b")
        # A unidade vem do proprio payload (build_site.py -> unidades.py). O
        # e-mail nao sabe quais contratos sao cotados em taxa, e nao precisa.
        var_txt = formata(var, it.get("var_unit", PCT))
        # Contrato sem vencimento (indice, spot) nao mostra "()" vazio.
        venc = (
            f" <span style='color:#777;font-size:12px'>({it['venc']})</span>"
            if it.get("venc")
            else ""
        )
        unidade = (
            f"<br><span style='color:#777;font-size:11px'>{it['unit']}</span>"
            if it.get("unit")
            else ""
        )
        rows.append(
            f"<tr><td style='padding:6px 10px;border-bottom:1px solid #eee'>{it['label']}{venc}</td>"
            f"<td style='padding:6px 10px;border-bottom:1px solid #eee;text-align:right'>{fmt(it['value'], casas(it))}{unidade}</td>"
            f"<td style='padding:6px 10px;border-bottom:1px solid #eee;text-align:right;color:{color}'>{var_txt}</td>"
            f"<td style='padding:6px 10px;border-bottom:1px solid #eee;text-align:right;color:#777;font-size:12px'>{ref_html(it)}</td></tr>"
        )
    link = (
        f"<p><a href='{PAGES_URL}' style='color:#1a56db'>Abrir dashboard completo</a></p>"
        if PAGES_URL
        else ""
    )

    # Aviso de defasagem: sem isso o e-mail diario apresenta o ultimo fechamento
    # bom como se fosse o de hoje, e uma quebra na coleta passa semanas sem ser
    # notada.
    atrasadas = mensagens_atraso(s.get("frescor", {}))
    aviso = ""
    if atrasadas:
        aviso = (
            "<div style='background:#fdecea;border:1px solid #f5c6cb;color:#8a1c1c;"
            "padding:10px 12px;border-radius:6px;margin:0 0 14px;font-size:13px;line-height:1.5'>"
            "<b>Atenção: dados possivelmente defasados.</b><br>"
            + "<br>".join(atrasadas)
            + "<br>Os valores abaixo são o último fechamento disponível de cada fonte, "
            "não necessariamente o de hoje.</div>"
        )
    html = f"""
<div style="font-family:Arial,Helvetica,sans-serif;max-width:640px">
  <h2 style="margin-bottom:4px">Derivativos B3 — fechamento de {fmt_date(last)}</h2>
  {aviso}
  <p style="color:#666;margin-top:0">Preços de ajuste dos principais contratos futuros (fonte: B3), mais índices globais e bitcoin (Yahoo). Cada linha mostra sua própria data de referência, pois as fontes (B3, BCB, EIA, Yahoo) publicam com atrasos diferentes.</p>
  <p style="color:#666;margin-top:0;font-size:12px">O vencimento exibido é o mais negociado, na média das últimas 10 sessões, fora o que vence no mês corrente; "rolagem" marca o pregão em que ele mudou, e a variação compara sempre o MESMO vencimento. "Sem negócio" marca contrato sem negociação no dia, com o ajuste do pregão anterior. O DI mostrado é o de prazo mais próximo de um ano.</p>
  <table style="border-collapse:collapse;width:100%;font-size:14px">
    <tr style="background:#f5f5f5">
      <th style="padding:6px 10px;text-align:left">Contrato</th>
      <th style="padding:6px 10px;text-align:right">Ajuste</th>
      <th style="padding:6px 10px;text-align:right">Var. d/d</th>
      <th style="padding:6px 10px;text-align:right">Ref.</th>
    </tr>
    {"".join(rows)}
  </table>
  {link}
  <p style="color:#777;font-size:12px">Gerado automaticamente em {fmt_momento(s.get("generated_at_utc") or s.get("generated_at"))}. Dados desde 01/01/2020.</p>
</div>
"""
    with open(OUT, "w", encoding="utf-8") as f:
        f.write(html)
    print(f"[build_email] {OUT} gerado ({len(rows)} linhas)")


if __name__ == "__main__":
    main()
