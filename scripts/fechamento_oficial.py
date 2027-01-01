"""Fechamento oficial dos indices, para os pregoes que o Yahoo deixou em branco.

O Yahoo as vezes devolve nula a barra de um pregao encerrado e so a repoe horas ou
dias depois (28/08, 15/12 e 22/12/2026). `fetch_markets.completa_ponta` resolve
enquanto o ultimo negocio ainda for o daquele pregao; aberto o seguinte, so outra
fonte resolve:

    Ibovespa            B3, grade anual de fechamento do indice
    S&P 500 / Nasdaq    FRED, series SP500 e NASDAQCOM

O FRED costuma nao responder ao runner do GitHub; por isso ha uma tentativa so, com
prazo curto. Falhou, a celula continua vazia ate o Yahoo repor.

Nada e estimado. A fonte so preenche se concordar com a serie gravada em pelo menos
dois pregoes em comum, e nunca substitui valor existente. Se o Yahoo repuser a barra
depois, a mescla do `fetch_markets` volta a usar a dele.
"""

import base64
import datetime as dt
import io
import json
import sys

import pandas as pd
import requests

B3_URL = "https://sistemaswebb3-listados.b3.com.br/indexStatisticsProxy/IndexCall/GetPortfolioDay/"
FRED_URL = "https://fred.stlouisfed.org/graph/fredgraph.csv"
FRED_SERIES = {"sp500": "SP500", "nasdaq": "NASDAQCOM"}

JANELA_DIAS = 10  # a mesma janela que o fetch_markets rebusca
TOLERANCIA = 1e-4  # arredondamento entre fontes
MIN_COMUNS = 2


def numero_br(texto):
    try:
        return float(str(texto).replace(".", "").replace(",", "."))
    except ValueError:
        return None


def le_grade_b3(payload: dict, ano: int) -> dict:
    """Grade dia x mes (`day`, `rateValue1`..`rateValue12`) -> {data: fechamento}."""
    linhas = (payload or {}).get("results")
    if not linhas:
        raise ValueError("grade da B3 vazia")
    out = {}
    for linha in linhas:
        for mes in range(1, 13):
            v = numero_br(linha.get(f"rateValue{mes}"))
            if v:
                out[dt.date(ano, mes, int(linha["day"]))] = v
    return out


def le_csv_fred(texto: str) -> dict:
    """CSV de duas colunas; o FRED marca ausencia com '.' ou vazio."""
    df = pd.read_csv(io.StringIO(texto))
    if df.shape[1] < 2:
        raise ValueError("CSV do FRED em formato inesperado")
    datas = pd.to_datetime(df.iloc[:, 0], errors="coerce")
    valores = pd.to_numeric(df.iloc[:, 1], errors="coerce")
    return {
        d.date(): float(v)
        for d, v in zip(datas, valores, strict=True)
        if pd.notna(d) and pd.notna(v)
    }


def _grade_b3(ano: int) -> dict:
    # Codigo que a B3 nao reconhece volta com HTTP 200 e grade nula, por isso os dois.
    erro = None
    for codigo in ("IBOV", "IBOVESPA"):
        pedido = json.dumps({"index": codigo, "language": "pt-br", "year": str(ano)})
        try:
            r = requests.get(B3_URL + base64.b64encode(pedido.encode()).decode(), timeout=30)
            r.raise_for_status()
            return le_grade_b3(r.json(), ano)
        except (requests.RequestException, ValueError) as exc:
            erro = exc
    raise ValueError(f"B3 sem fechamento do Ibovespa em {ano}: {type(erro).__name__}")


def busca_b3(inicio: dt.date, fim: dt.date) -> dict:
    out = {}
    for ano in range(inicio.year, fim.year + 1):
        try:
            out.update(_grade_b3(ano))
        except ValueError:
            # No primeiro pregao do ano a grade nova ainda esta vazia.
            if ano == inicio.year:
                raise
    return out


def busca_fred(coluna: str, inicio: dt.date) -> dict:
    r = requests.get(
        FRED_URL,
        params={"id": FRED_SERIES[coluna], "cosd": inicio.isoformat()},
        timeout=20,
    )
    r.raise_for_status()
    return le_csv_fred(r.text)


def busca(coluna: str, inicio: dt.date, fim: dt.date) -> dict:
    return busca_b3(inicio, fim) if coluna == "ibov" else busca_fred(coluna, inicio)


def completa_buracos(df: pd.DataFrame, encerrado, hoje: dt.date, buscar=busca) -> pd.DataFrame:
    """Preenche os vazios recentes de sp500, nasdaq e ibov.

    `encerrado(coluna, data)` diz se o pregao daquela data ja fechou. Em feriado a
    fonte oficial tambem nao traz valor, e a celula continua vazia.
    """
    df = df.copy()
    inicio = hoje - dt.timedelta(days=JANELA_DIAS)
    recente = df["date"].map(lambda d: d >= inicio and d.weekday() < 5)
    for coluna in ("sp500", "nasdaq", "ibov"):
        vazios = [
            i for i in df.index[recente & df[coluna].isna()] if encerrado(coluna, df.at[i, "date"])
        ]
        if not vazios:
            continue
        try:
            oficial = buscar(coluna, inicio, hoje)
        except Exception as exc:  # noqa: BLE001
            print(f"[fechamento_oficial] {coluna}: {type(exc).__name__}: {exc}", file=sys.stderr)
            continue
        gravados = df.loc[recente & df[coluna].notna(), ["date", coluna]].itertuples(index=False)
        desvios = [abs(oficial[d] / v - 1) for d, v in gravados if d in oficial]
        if len(desvios) < MIN_COMUNS or max(desvios) > TOLERANCIA:
            print(
                f"[fechamento_oficial] {coluna}: fonte nao confere com a serie gravada "
                f"({len(desvios)} dias em comum); nada preenchido",
                file=sys.stderr,
            )
            continue
        for i in vazios:
            dia = df.at[i, "date"]
            if dia in oficial:
                df.at[i, coluna] = oficial[dia]
                print(f"[fechamento_oficial] {coluna} {dia}: {oficial[dia]}")
    return df
