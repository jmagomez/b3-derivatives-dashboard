"""Gera o corpo HTML do e-mail diario a partir de docs/data/summary.json."""

import json
import os

from fontes import FONTES, LIMITE_PADRAO
from unidades import PCT, formata

ROOT = os.path.join(os.path.dirname(__file__), "..")
SUMMARY = os.path.join(ROOT, "docs", "data", "summary.json")
OUT = os.path.join(ROOT, "email_body.html")

PAGES_URL = os.environ.get("PAGES_URL", "")


def fmt(v):
    if v is None:
        return "-"
    return f"{v:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")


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

      sem negocio  o ajuste repetiu o do pregao anterior. Foi o que fazia o boi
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
    with open(SUMMARY) as f:
        s = json.load(f)
    last = s.get("last_date", "-")
    rows = []
    for it in s.get("items", []):
        var = it.get("variation")
        color = "#666" if var is None else ("#0a7a2f" if var >= 0 else "#c0392b")
        # A unidade vem do proprio payload (build_site.py -> unidades.py). O
        # e-mail nao sabe quais contratos sao cotados em taxa, e nao precisa.
        var_txt = formata(var, it.get("var_unit", PCT))
        rows.append(
            f"<tr><td style='padding:6px 10px;border-bottom:1px solid #eee'>{it['label']}"
            f" <span style='color:#999;font-size:12px'>({it.get('venc') or ''})</span></td>"
            f"<td style='padding:6px 10px;border-bottom:1px solid #eee;text-align:right'>{fmt(it['value'])}</td>"
            f"<td style='padding:6px 10px;border-bottom:1px solid #eee;text-align:right;color:{color}'>{var_txt}</td>"
            f"<td style='padding:6px 10px;border-bottom:1px solid #eee;text-align:right;color:#999;font-size:12px'>{ref_html(it)}</td></tr>"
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
            "<b>Atencao: dados possivelmente defasados.</b><br>"
            + "<br>".join(atrasadas)
            + "<br>Os valores abaixo sao o ultimo fechamento disponivel de cada fonte, "
            "nao necessariamente o de hoje.</div>"
        )
    html = f"""
<div style="font-family:Arial,Helvetica,sans-serif;max-width:640px">
  <h2 style="margin-bottom:4px">Derivativos B3 — fechamento {last}</h2>
  {aviso}
  <p style="color:#666;margin-top:0">Precos de ajuste dos principais contratos futuros (fonte: B3), mais indices globais e bitcoin (Yahoo). Cada linha mostra sua propria data de referencia, pois as fontes (B3, BCB, EIA, Yahoo) publicam com atrasos diferentes.</p>
  <p style="color:#666;margin-top:0;font-size:12px">O vencimento exibido e o de maior posicao em aberto media das ultimas 10 sessoes, fora o que vence no mes corrente; "rolagem" marca o pregao em que ele mudou, e a variacao compara sempre o MESMO vencimento. "Sem negocio" marca ajuste repetido do pregao anterior.</p>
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
  <p style="color:#999;font-size:12px">Gerado automaticamente em {s.get("generated_at", "")}. Dados desde 01/01/2020.</p>
</div>
"""
    with open(OUT, "w") as f:
        f.write(html)
    print(f"[build_email] {OUT} gerado ({len(rows)} linhas)")


if __name__ == "__main__":
    main()
