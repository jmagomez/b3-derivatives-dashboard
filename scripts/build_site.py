"""Gera os JSONs consumidos pelo dashboard (docs/data/) a partir dos CSVs."""

import datetime as dt
import glob
import json
import os
import sys

import analytics
import cobertura
import numpy as np
import pandas as pd
from fontes import FONTES, LIMITE_PADRAO
from unidades import unidade_variacao, variacao

ROOT = os.path.join(os.path.dirname(__file__), "..")
AJUSTES_DIR = os.path.join(ROOT, "data", "ajustes")
BCB_DIR = os.path.join(ROOT, "data", "bcb")
OPCOES = os.path.join(ROOT, "data", "opcoes.csv")
EIA_CSV = os.path.join(ROOT, "data", "eia.csv")
MARKETS_CSV = os.path.join(ROOT, "data", "markets.csv")
OUT = os.path.join(ROOT, "docs", "data")

MONTH = {
    "F": 1,
    "G": 2,
    "H": 3,
    "J": 4,
    "K": 5,
    "M": 6,
    "N": 7,
    "Q": 8,
    "U": 9,
    "V": 10,
    "X": 11,
    "Z": 12,
}

TRACKED = {
    "DI1": "DI Futuro",
    "DOL": "Dólar Futuro",
    "IND": "Ibovespa Futuro",
    "DDI": "Cupom Cambial (DDI)",
    "FRC": "FRA de Cupom (FRC)",
    "BGI": "Boi Gordo",
    "CCM": "Milho",
    "ICF": "Café Arábica",
    "SJC": "Soja",
}

# Unidade de cada indicador, usada nos cards de resumo e nos tooltips dos graficos.
UNITS = {
    "DI1": "% a.a.",
    "DOL": "R$/US$ mil",
    "IND": "pontos",
    "DDI": "PU",
    # FRC e cotado em TAXA (% a.a.), nao em PU: o arquivo da B3 traz AdjstdQt
    # vazio e o valor em AdjstdQtTax. Antes o rotulo dizia "PU" e a serie saia
    # vazia porque serie_referencia() exigia ajuste_atual.
    "FRC": "% a.a.",
    "BGI": "R$/@",
    "CCM": "R$/saca",
    "ICF": "US$/saca",
    "SJC": "US$/saca",
    "BRENT": "US$/barril",
    "WTI": "US$/barril",
    "SP500": "pontos",
    "NASDAQ": "pontos",
    "BTC": "US$",
    "IBOV": "pontos",
}

# De qual coluna do CSV sai o valor da serie. Nao confundir com a classificacao
# taxa x preco de unidades.py: DI1 tambem e cotado em taxa, mas nao entra aqui
# porque tem funcao propria (di_front_rate_series), que escolhe o vencimento de
# ~1 ano em vez do de referencia. A unidade da VARIACAO vem de unidades.py.
VALOR_NA_COLUNA_TAXA = {"FRC"}

# Coluna de markets.csv -> (codigo do card, rotulo)
MARKETS = {
    "sp500": ("SP500", "S&P 500"),
    "nasdaq": ("NASDAQ", "Nasdaq Composite"),
    "btc": ("BTC", "Bitcoin"),
    "ibov": ("IBOV", "Ibovespa à vista"),
}


def maturity(venc: str) -> dt.date:
    m = MONTH[venc[0]]
    y = 2000 + int(venc[1:])
    return dt.date(y, m, 1)


def load_ajustes() -> pd.DataFrame:
    files = sorted(glob.glob(os.path.join(AJUSTES_DIR, "*.csv")))
    if not files:
        return pd.DataFrame()
    df = pd.concat([pd.read_csv(f, dtype={"vencimento": str}) for f in files], ignore_index=True)
    # Pregao parcial (sem DI1/DOL) fica de fora de TUDO: serie, card, curva, titulo
    # do e-mail e gate de publicacao. Antes, um dia so com ICF virava "ultimo
    # pregao" e os outros contratos apareciam dias atras -- ver cobertura.py.
    parciais = sorted(cobertura.datas_parciais(df))
    if parciais:
        print(
            f"[build_site] AVISO: {len(parciais)} pregao(oes) parcial(is) ignorado(s) "
            f"ate a B3 ser rebuscada: {', '.join(parciais)}",
            file=sys.stderr,
        )
    df = cobertura.pregoes_completos(df)
    df = df[df["codigo"].isin(TRACKED)]
    df["mat"] = df["vencimento"].map(maturity)
    df["date_d"] = pd.to_datetime(df["date"]).dt.date
    return df


def _ponto(r, col: str, venc_anterior: str | None) -> dict:
    """Um ponto da serie, com a liquidez do PROPRIO vencimento em tela.

    `contratos` e `volume` so entram quando existem na linha escolhida: herdar
    a liquidez de outro vencimento produz numero plausivel de contrato errado.
    """
    ponto = {"date": r["date"], "value": round(float(r[col]), 4), "venc": r["vencimento"]}
    if pd.notna(r.get("contratos")):
        ponto["contratos"] = int(r["contratos"])
    if pd.notna(r.get("volume")):
        ponto["volume"] = round(float(r["volume"]), 2)
    if venc_anterior is not None and r["vencimento"] != venc_anterior:
        # Dia de rolagem: o salto de preco contra o dia anterior e troca de
        # contrato, nao retorno. O grafico marca e a variacao d/d e recalculada
        # dentro do mesmo vencimento -- ver `variacao_no_mesmo_venc`.
        ponto["rolagem"] = True
    return ponto


# --- Regra de rolagem ------------------------------------------------------
#
# Qual vencimento o painel exibe, entre a dezena que cada contrato tem em
# aberto. A regra antiga era "o primeiro", e nas agricolas isso exibia contrato
# em fim de vida: em 17/12/2026 o milho aparecia em F27, com 4.011 contratos
# negociados, enquanto a liquidez estava em H27, com 10.601; boi gordo e cafe
# apareciam em Z26, que vencia naquele mes. Ajuste de contrato que nao negociou
# repete o do dia anterior -- dai "Boi Gordo +0,00%" com a data do ultimo
# pregao: a data certa, o preco um eco.
#
# A regra tem tres partes, e cada uma resolve um problema diferente:
#
#   1. FORA O VENCIMENTO DO MES CORRENTE. E a convencao dos indices de
#      commodity (GSCI, BCOM): sai-se do contrato antes do mes de entrega, onde
#      a liquidez evapora e o preco passa a refletir logistica de entrega
#      fisica, nao o mercado. Deterministico: nao depende de haver dado de
#      liquidez.
#   2. ENTRE OS QUE SOBRAM, O MAIS NEGOCIADO NA MEDIA das ultimas
#      JANELA_LIQUIDEZ sessoes -- nao o do dia. `contratos` e FinInstrmQty, a
#      quantidade NEGOCIADA; o arquivo nao traz posicao em aberto. Um unico
#      pregao oscila demais em contrato fino: medir o dia faria o painel trocar
#      de contrato 32 vezes por ano na soja, e cada troca e um degrau no
#      grafico. Com a media de 10 pregoes sao 7.
#   3. MARGEM. Trocar por diferenca de 1% nao informa nada e custa um degrau; o
#      candidato precisa superar o que esta em tela por MARGEM_ROLAGEM.
#
# Calibragem contra a serie inteira (375 pregoes desde 2025): a media de 10
# pregoes com margem de 20% poe milho e cafe em H27 -- onde a liquidez de fato
# esta -- e mantem entre 5 e 18 rolagens por ano em cada contrato, a ordem de
# grandeza do proprio ciclo de vencimentos.
JANELA_LIQUIDEZ = 10  # pregoes na media de contratos negociados
MARGEM_ROLAGEM = 0.20  # o candidato precisa superar o atual por 20%


def _mes_seguinte(d: dt.date) -> dt.date:
    return dt.date(d.year + (d.month == 12), (d.month % 12) + 1, 1)


def serie_referencia(df: pd.DataFrame, code: str) -> list:
    """Serie do vencimento de REFERENCIA, pela regra de rolagem acima.

    Onde a liquidez ja se concentra na frente (dolar, Ibovespa), devolve o
    mesmo vencimento de sempre: a regra so se faz notar onde havia defeito.

    Usa `taxa` para FRC e `ajuste_atual` (PU) para os demais -- ver
    VALOR_NA_COLUNA_TAXA.
    """
    sub = df[df["codigo"] == code].copy()
    if sub.empty:
        return []
    col = "taxa" if code in VALOR_NA_COLUNA_TAXA else "ajuste_atual"
    sub = sub.dropna(subset=[col])
    if sub.empty:
        return []
    # Sem informacao de liquidez a linha entra com zero na media: perde para
    # qualquer vencimento que tenha, e o desempate por `mat` devolve o mais
    # proximo -- que e a regra antiga, aplicada so onde nao ha base para
    # escolher melhor.
    sub["_neg"] = pd.to_numeric(sub.get("contratos"), errors="coerce").fillna(0.0)
    sub = sub.sort_values(["vencimento", "date"])
    sub["_negm"] = sub.groupby("vencimento")["_neg"].transform(
        lambda s: s.rolling(JANELA_LIQUIDEZ, min_periods=1).mean()
    )
    vivos = sub["mat"] >= sub["date_d"].map(lambda d: dt.date(d.year, d.month, 1))
    fora_do_mes = sub["mat"] >= sub["date_d"].map(_mes_seguinte)

    out, atual = [], None
    for _, dia in sub[vivos].groupby("date"):
        # O filtro (1) so vale enquanto sobra alguem: em serie antiga ha pregao
        # com um unico vencimento publicado, e ficar sem ponto seria pior do
        # que exibir o do mes.
        g = dia[fora_do_mes.loc[dia.index]]
        if g.empty:
            g = dia
        g = g.sort_values(["_negm", "mat"], ascending=[False, True])
        topo = g.iloc[0]
        em_tela = g[g["vencimento"] == atual]
        if atual is None or em_tela.empty:
            # Primeiro ponto, ou o contrato em tela saiu da lista (venceu).
            escolhida = topo
        elif topo["_negm"] > em_tela.iloc[0]["_negm"] * (1 + MARGEM_ROLAGEM):
            escolhida = topo
        else:
            escolhida = em_tela.iloc[0]
        out.append(_ponto(escolhida, col, atual))
        atual = escolhida["vencimento"]
    return out


def variacao_no_mesmo_venc(df: pd.DataFrame, code: str, atual: dict, anterior: dict):
    """(valor anterior, variacao) comparando o MESMO vencimento, nao a serie.

    No dia da rolagem, `atual` e `anterior` sao contratos diferentes: a
    diferenca entre eles mistura o movimento do dia com o spread entre
    vencimentos (carrego, base, sazonalidade agricola). Publicar isso como
    "variacao d/d" seria inventar um retorno que ninguem teve.

    Devolve (None, None) quando o vencimento de hoje nao tem preco no pregao
    anterior -- contrato que acabou de ser listado. None e "sem comparacao",
    nunca zero.

    O DI sai em taxa, mas `ajuste_atual` dele e PU: em 30/12/2026, na rolagem de
    Z27 para F28, a taxa de 13,357% foi subtraida de um PU de 88.080,58 e o
    painel e o e-mail publicaram -8.806.722,3 bps. Aqui ele passa por
    `row_rate`, a mesma conta que monta a serie.
    """
    if atual["venc"] == anterior["venc"]:
        return anterior["value"], variacao(code, atual["value"], anterior["value"])
    col = "taxa" if code in VALOR_NA_COLUNA_TAXA else "ajuste_atual"
    linha = df[
        (df["codigo"] == code)
        & (df["date"] == anterior["date"])
        & (df["vencimento"] == atual["venc"])
    ]
    if code == "DI1":
        ref = dt.date.fromisoformat(anterior["date"])
        base = None if linha.empty else row_rate(linha.iloc[0], ref)
        return base, variacao(code, atual["value"], base)
    linha = linha.dropna(subset=[col])
    if linha.empty:
        return None, None
    base = round(float(linha.iloc[0][col]), 4)
    return base, variacao(code, atual["value"], base)


def di_rate(pu: float, ref: dt.date, mat: dt.date):
    if not pu or pu <= 0 or mat <= ref:
        return None
    bu = int(np.busday_count(ref.isoformat(), mat.isoformat()))
    if bu <= 0:
        return None
    return round(((100000.0 / pu) ** (252.0 / bu) - 1) * 100, 3)


def row_rate(r, ref):
    if "taxa" in r and pd.notna(r.get("taxa")):
        return round(float(r["taxa"]), 3)
    return di_rate(r["ajuste_atual"], ref, r["mat"])


def di_curve(df: pd.DataFrame, ref_date: str) -> list:
    sub = df[(df["codigo"] == "DI1") & (df["date"] == ref_date)].copy()
    ref = dt.date.fromisoformat(ref_date)
    out = []
    for _, r in sub.sort_values("mat").iterrows():
        rate = row_rate(r, ref)
        if rate is not None and 0 < rate < 60:
            out.append({"venc": r["vencimento"], "mat": r["mat"].isoformat(), "rate": rate})
    return out


def di_front_rate_series(df: pd.DataFrame) -> list:
    """Taxa do DI com prazo mais proximo de 252 dias uteis (~1 ano)."""
    sub = df[df["codigo"] == "DI1"].copy()
    out = []
    for date, g in sub.groupby("date"):
        ref = dt.date.fromisoformat(date)
        g = g.copy()
        # `ref=ref` amarra a data desta iteracao. O .map() consome a lambda aqui
        # mesmo, entao nao havia bug; o default deixa a garantia escrita em vez
        # de depender de quem le saber que o map e imediato.
        g["du"] = g["mat"].map(
            lambda m, ref=ref: (
                int(np.busday_count(ref.isoformat(), m.isoformat())) if m > ref else -1
            )
        )
        g = g[g["du"] > 20]
        if g.empty:
            continue
        g["dist"] = (g["du"] - 252).abs()
        r = g.sort_values("dist").iloc[0]
        rate = row_rate(r, ref)
        if rate is not None and 0 < rate < 60:
            ponto = {"date": date, "value": rate, "venc": r["vencimento"]}
            if pd.notna(r.get("contratos")):
                ponto["contratos"] = int(r["contratos"])
            if pd.notna(r.get("volume")):
                ponto["volume"] = round(float(r["volume"]), 2)
            if out and out[-1]["venc"] != ponto["venc"]:
                ponto["rolagem"] = True
            out.append(ponto)
    return sorted(out, key=lambda x: x["date"])


def series_points(df: pd.DataFrame, col: str) -> list:
    sub = df[["date", col]].dropna()
    return [
        {"date": d.strftime("%Y-%m-%d"), "value": round(float(v), 3)}
        for d, v in zip(sub["date"], sub[col], strict=True)
    ]


def eia_payload() -> dict:
    """Brent Dated + WTI Spot (EIA) e crack spreads dos produtos vs Brent.

    Nao ha fonte gratuita para a curva de futuros (ICE Brent / CME WTI) -
    usamos apenas precos a vista. Crack spread = produto($/gal)*42 - Brent($/bbl).
    """
    if not os.path.exists(EIA_CSV):
        return {}
    df = pd.read_csv(EIA_CSV, parse_dates=["date"]).sort_values("date")
    out = {}
    for col in ("brent", "wti"):
        if col in df.columns:
            out[col] = series_points(df, col)
    if "brent" in df.columns:
        for prod, key in (
            ("gasoline", "crack_gasoline"),
            ("diesel", "crack_diesel"),
            ("jet_fuel", "crack_jet"),
        ):
            if prod in df.columns:
                sub = df[["date", "brent", prod]].dropna()
                if sub.empty:
                    continue
                vals = sub[prod] * 42 - sub["brent"]
                out[key] = [
                    {"date": d.strftime("%Y-%m-%d"), "value": round(float(v), 3)}
                    for d, v in zip(sub["date"], vals, strict=True)
                ]
    return out


def markets_payload() -> dict:
    """Indices globais, bitcoin e Ibovespa a vista (Yahoo via fetch_markets.py)."""
    if not os.path.exists(MARKETS_CSV):
        return {}
    df = pd.read_csv(MARKETS_CSV, parse_dates=["date"]).sort_values("date")
    out = {}
    for col in MARKETS:
        if col in df.columns:
            pts = series_points(df, col)
            if pts:
                out[col] = pts
    return out


def ultimo_dia_util(serie: list) -> list:
    """Filtra uma serie [{date, value}, ...], mantendo so pontos em dia util
    (segunda a sexta).

    O bitcoin negocia 7 dias por semana (ver docstring de fetch_markets.py) e
    de proposito NAO e filtrado na serie completa -- o grafico da aba Global
    ganha com o dado de fim de semana. Mas o CARD de resumo, que fica lado a
    lado com contratos da B3/indices que so tem ponto em dia de pregao, nao
    pode simplesmente pegar o ultimo ponto: no sabado/domingo isso mostra uma
    data que nenhum outro indicador do dashboard tem, e no fim de semana o
    card do bitcoin passa a exibir sabado/domingo em vez da sexta-feira (o
    ultimo dia util antes do sabado, o mesmo dia que B3/SP500/Nasdaq/Ibovespa
    mostram).

    Feriado da B3 com NY aberta nao e resolvido aqui, e sim por `card(ate=...)`.
    """
    return [p for p in serie if dt.date.fromisoformat(str(p["date"])[:10]).weekday() < 5]


def defasagem_du(data_item, ref) -> int:
    """Dias uteis (seg-sex) entre a data do item e o ultimo pregao da B3.

    0 quando o item esta em dia, ou quando nao ha referencia. Calculado aqui, no
    pipeline, para o e-mail ler pronto: sem isso a linha "Brent 15/12" ao lado de
    "fechamento 17/12" so se explica a quem souber que a EIA publica com atraso.
    """
    if not ref or not data_item or str(data_item)[:10] >= str(ref)[:10]:
        return 0
    return int(np.busday_count(str(data_item)[:10], str(ref)[:10]))


def card(code: str, label: str, unit: str, serie: list, ate: str | None = None):
    """Card de resumo a partir de uma serie [{date, value}, ...].

    Usa ultimo_dia_util(): sem isso, series que negociam fim de semana (hoje,
    so o bitcoin) fariam o card mostrar sabado/domingo em vez do ultimo
    pregao -- ver docstring de ultimo_dia_util.

    `ate` e o ultimo pregao da B3: o card nao passa dele. Em 24/12/2026 a B3 nao
    abriu e NY fechou normalmente; o card do S&P saiu com 24/12 ao lado de
    contratos de 23/12, e o contrato de dados (dashboard.schema.ts) barrou o
    deploy. Sao cerca de oito dias assim por ano (Consciencia Negra, Corpus
    Christi, 24 e 31/12...). E a mesma ancora do `as_of` de analytics.py; o
    fechamento mais novo continua no grafico da aba Global.
    """
    uteis = [p for p in ultimo_dia_util(serie) if not ate or str(p["date"])[:10] <= ate]
    if not uteis:
        return None
    cur = uteis[-1]
    prev = uteis[-2] if len(uteis) >= 2 else None
    var = variacao(code, cur["value"], prev["value"]) if prev else None
    return {
        "code": code,
        "label": label,
        "unit": unit,
        "date": cur["date"],
        "value": cur["value"],
        "prev": prev["value"] if prev else None,
        "variation": var,
        "var_unit": unidade_variacao(code),
        "venc": None,
    }


def _gera_analytics(markets, bcb, payload_series, curva_info, as_of):
    """Gera docs/data/analytics.json; devolve {"ok": bool, "erro": str|None}."""
    path = os.path.join(OUT, "analytics.json")
    try:
        if not as_of:
            raise ValueError("sem last_date da B3 para ancorar a data de referencia")
        payload = analytics.build(
            markets,
            bcb.get("ptax_venda", []),
            bcb.get("cdi", []),
            bcb.get("ipca", []),
            payload_series.get("IND", {}).get("serie", []),
            curva_info,
            as_of,
        )
        with open(path, "w", encoding="utf-8") as f:
            json.dump(payload, f, ensure_ascii=False, allow_nan=False)
        return {"ok": True, "erro": None}
    except Exception as e:  # noqa: BLE001
        print(f"[build_site] ERRO em analytics: {type(e).__name__}: {e}", file=sys.stderr)
        if os.path.exists(path):
            # JSON antigo seria exibido como atual: remove, a aba mostra o aviso
            os.remove(path)
        return {"ok": False, "erro": f"{type(e).__name__}: {e}"}


def _grava(nome: str, payload, **kw) -> None:
    with open(os.path.join(OUT, nome), "w", encoding="utf-8") as f:
        json.dump(payload, f, **kw)


# Um dia de 10 p.p. na taxa nao existe; passar disso e comparar coisas diferentes.
LIMITE_BPS = 1000


def _item_b3(df: pd.DataFrame, code: str, label: str, serie: list) -> dict:
    """Card de um contrato da B3, comparado com o MESMO vencimento na vespera."""
    cur, prev = serie[-1], serie[-2]
    # No dia da rolagem, `prev` e outro contrato, e a diferenca entre os dois
    # nao e retorno de ninguem.
    base, var = variacao_no_mesmo_venc(df, code, cur, prev)
    if var is not None and unidade_variacao(code) == "bps" and abs(var) > LIMITE_BPS:
        print(f"::warning::{code}: variacao de {var} bps descartada ({base} -> {cur['value']})")
        base = var = None
    item = {
        "code": code,
        "label": label,
        "unit": UNITS.get(code, ""),
        "date": cur["date"],
        "value": cur["value"],
        "prev": base,
        "variation": var,
        "var_unit": unidade_variacao(code),
        "venc": cur.get("venc"),
    }
    if cur.get("rolagem"):
        item["rolagem"] = True
    # Ajuste repetido SEM volume e contrato que nao negociou: o preco e eco do
    # pregao anterior, ainda que a data de referencia seja a de hoje. So a
    # repeticao nao basta: o FRC e cotado de 0,01 em 0,01 e fechou igual em 41
    # pregoes com negocio, alguns de bilhoes de reais.
    if base is not None and cur["value"] == base and not cur.get("volume"):
        item["sem_negocio"] = True
    return item


def _contratos_b3(df: pd.DataFrame) -> tuple[dict, list]:
    """(series por contrato, cards do resumo)."""
    series, itens = {}, []
    for code, label in TRACKED.items():
        serie = di_front_rate_series(df) if code == "DI1" else serie_referencia(df, code)
        series[code] = {"label": label, "unit": UNITS.get(code, ""), "serie": serie}
        if len(serie) >= 2:
            itens.append(_item_b3(df, code, label, serie))
    return series, itens


def _curva_com_ano_anterior(df: pd.DataFrame, ref: str) -> dict:
    """Curva DI de `ref` e a de ~1 ano antes, para comparacao."""
    corte = (dt.date.fromisoformat(ref) - dt.timedelta(days=365)).isoformat()
    antigas = [d for d in sorted(df["date"].unique()) if d <= corte]
    return {
        "ref": ref,
        "curve": di_curve(df, ref),
        "ref_old": antigas[-1] if antigas else None,
        "curve_old": di_curve(df, antigas[-1]) if antigas else [],
    }


def _le_bcb() -> dict:
    # sorted(): sem isso a ordem das chaves variava com o filesystem e o
    # bcb.json aparecia como modificado em toda execucao.
    return {
        os.path.splitext(os.path.basename(path))[0]: pd.read_csv(path).to_dict(orient="records")
        for path in sorted(glob.glob(os.path.join(BCB_DIR, "*.csv")))
    }


def _frescor(ref: str | None, eia: dict, markets: dict, bcb: dict) -> dict:
    """Defasagem do dado mais recente de cada fonte.

    Sem isso uma quebra na coleta passa batida: o dashboard e o e-mail seguem
    exibindo o ultimo numero bom como se fosse o fechamento de hoje.

    "markets" usa o SP500 como representante dos indices (S&P/Nasdaq/Ibovespa),
    que so tem ponto em dia de pregao -- por isso nunca acusa atraso do bitcoin,
    rastreado a parte por negociar fim de semana.
    """
    btc_util = ultimo_dia_util(markets.get("btc", []))
    fontes = [
        ("b3", ref),
        ("eia", eia["brent"][-1]["date"] if eia.get("brent") else None),
        ("markets", markets["sp500"][-1]["date"] if markets.get("sp500") else None),
        ("btc", btc_util[-1]["date"] if btc_util else None),
        ("bcb", max((r["date"] for r in bcb.get("selic", [])), default=None)),
    ]
    hoje = dt.date.today()
    frescor = {}
    for nome, ultima in fontes:
        if ultima:
            rotulo, limite = FONTES.get(nome, (nome, LIMITE_PADRAO))
            frescor[nome] = {
                "last_date": str(ultima)[:10],
                "dias": (hoje - dt.date.fromisoformat(str(ultima)[:10])).days,
                "nome": rotulo,
                "limite": limite,
            }
    return frescor


def main():
    os.makedirs(OUT, exist_ok=True)
    df = load_ajustes()
    payload_series, curva_info, ref = {}, None, None
    summary = {"generated_at": dt.datetime.now().isoformat(timespec="seconds"), "items": []}

    if len(df):
        ref = summary["last_date"] = df["date"].max()
        payload_series, summary["items"] = _contratos_b3(df)
        curva_info = _curva_com_ano_anterior(df, ref)
        _grava("di_curve.json", curva_info)
    _grava("series.json", payload_series)

    bcb = _le_bcb()
    _grava("bcb.json", bcb)
    _grava(
        "opcoes.json",
        pd.read_csv(OPCOES).to_dict(orient="records") if os.path.exists(OPCOES) else [],
    )
    eia = eia_payload()
    _grava("eia.json", eia)
    markets = markets_payload()
    _grava("markets.json", markets, ensure_ascii=False)

    vista = [
        ("BRENT", "Brent Dated (EIA)", eia.get("brent", [])),
        ("WTI", "WTI Spot (EIA)", eia.get("wti", [])),
        *((code, label, markets.get(col, [])) for col, (code, label) in MARKETS.items()),
    ]
    for code, label, serie in vista:
        it = card(code, label, UNITS[code], serie, ate=ref)
        if it:
            summary["items"].append(it)
    for it in summary["items"]:
        it["defasagem_du"] = defasagem_du(it["date"], ref)
    summary["frescor"] = _frescor(ref, eia, markets, bcb)

    # Analise de risco/retorno (aba "Risco & Retorno"). Falha aqui NAO pode
    # derrubar a atualizacao diaria: registra o erro no summary (o dashboard
    # avisa) e REMOVE o analytics.json anterior em vez de deixar numero velho
    # aparecendo como atual -- ver `analytics_status` no summary.json.
    summary["analytics_status"] = _gera_analytics(markets, bcb, payload_series, curva_info, ref)
    summary["generated_at_utc"] = dt.datetime.now(dt.UTC).isoformat(timespec="seconds")
    _grava("summary.json", summary, ensure_ascii=False)
    atraso = ", ".join(f"{k}={v['dias']}d" for k, v in sorted(summary["frescor"].items()))
    print(f"[build_site] JSONs gerados em {OUT} | defasagem: {atraso}")


if __name__ == "__main__":
    main()
