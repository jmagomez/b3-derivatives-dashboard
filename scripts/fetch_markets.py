"""Indices globais, bitcoin e Ibovespa a vista (Yahoo Finance via yfinance).

Series coletadas
----------------
    ^GSPC    S&P 500              (pontos, fechamento da sessao de NY)
    ^IXIC    Nasdaq Composite     (pontos, fechamento da sessao de NY)
    BTC-USD  Bitcoin              (US$, fechamento da barra diaria UTC)
    ^BVSP    Ibovespa a vista     (pontos, fechamento da sessao da B3)

Por que Yahoo/yfinance
----------------------
Nao ha fonte gratuita e estavel para S&P 500 e Nasdaq Composite com historico
diario longo: os indices sao licenciados e a redistribuicao e paga; o Stooq
bloqueia acesso programatico ("Access denied"); o FRED publica os dois, mas o S&P
so nos ultimos ~10 anos, e costuma nao responder ao runner (fica de reserva, em
scripts/fechamento_oficial.py). O endpoint `chart` do Yahoo entrega os quatro desde
02/01/2020 e o yfinance cuida do handshake de cookie/crumb -- mesma dependencia
ja usada em producao no repositorio oil-gas-financial-dashboard.

^BVSP substitui a serie 7 do SGS/BCB (Ibovespa a vista), descontinuada: a API
responde HTTP 200 com corpo vazio para qualquer intervalo, inclusive 2020.

Barra da sessao em curso
------------------------
O Yahoo devolve a barra do dia corrente ainda em formacao (valor intradiario).
Grava-la misturaria intradia com fechamento no mesmo grafico.

O corte NAO pode ser um simples "data < hoje (UTC)", porque cada ativo fecha num
horario diferente. A rotina diaria roda as 00:00 UTC (21h BRT do dia anterior;
ver daily.yml e README):

    ^GSPC / ^IXIC   NY fecha 16:00 ET = 20:00 UTC (verao) ou 21:00 UTC (inverno)
    ^BVSP           B3 fecha 18:00 BRT = 21:00 UTC (BRT e UTC-3 fixo desde 2019)
    BTC-USD         negocia 24/7: a barra diaria so fecha a 00:00 UTC do dia SEGUINTE

Uma execucao antes de 00:00 UTC (por exemplo as 23:00) pegaria os indices do dia
ja fechados, mas o bitcoin ainda teria uma hora pela frente; com a regra ingenua
o fechamento dos indices seria descartado a toa e as series ficariam um dia
atrasadas. Por isso o corte e por ativo (FECHAMENTO_MIN_UTC), e continua correto
se o horario do agendamento mudar.

Mesmo as 00:00 UTC o Yahoo pode demorar a consolidar a barra do BTC: nesse caso a
barra simplesmente ainda nao existe aqui e a publicacao do dashboard e adiada
ate ela aparecer (scripts/publicacao.py) -- nunca se grava valor intradiario.
"""

import datetime as dt
import os
import sys

import fechamento_oficial
import pandas as pd

# ticker do Yahoo -> nome da coluna no CSV
SERIES = {
    "^GSPC": "sp500",
    "^IXIC": "nasdaq",
    "BTC-USD": "btc",
    "^BVSP": "ibov",
}

# Minutos apos 00:00 UTC do dia D a partir dos quais a barra de D e considerada
# FECHADA. 1440 = so no dia seguinte. Margem de 30 min sobre o fechamento real
# para o Yahoo consolidar o preco oficial.
FECHAMENTO_MIN_UTC = {
    "^GSPC": 21 * 60 + 30,
    "^IXIC": 21 * 60 + 30,
    "^BVSP": 21 * 60 + 30,
    "BTC-USD": 24 * 60,
}
PADRAO_FECHAMENTO_MIN = 24 * 60

INICIO = dt.date(2020, 1, 1)
CSV_PATH = os.path.join(os.path.dirname(__file__), "..", "data", "markets.csv")
COLS = ["date"] + list(SERIES.values())


def _agora_utc() -> dt.datetime:
    return dt.datetime.now(dt.UTC)


def _hoje_utc() -> dt.date:
    return _agora_utc().date()


def barra_fechada(ticker: str, data: dt.date, agora: dt.datetime) -> bool:
    """A barra diaria de `data` para `ticker` ja e um fechamento consolidado?"""
    minutos = FECHAMENTO_MIN_UTC.get(ticker, PADRAO_FECHAMENTO_MIN)
    corte = dt.datetime.combine(data, dt.time(0, 0), tzinfo=dt.UTC) + dt.timedelta(minutes=minutos)
    return agora >= corte


def normaliza(bruto: dict, agora=None) -> pd.DataFrame:
    """Converte {ticker: serie de fechamentos} num DataFrame date x serie.

    Funcao pura (sem rede): recebe o que a camada de rede devolveu e aplica o
    corte da sessao em curso, por ativo. Testada em tests/test_markets.py.
    """
    agora = agora or _agora_utc()
    if agora.tzinfo is None:
        agora = agora.replace(tzinfo=dt.UTC)
    quadros = []
    for ticker, coluna in SERIES.items():
        s = bruto.get(ticker)
        if s is None or len(s) == 0:
            continue
        df = pd.DataFrame(
            {
                "date": pd.to_datetime(pd.Series(list(s.index))).dt.date,
                coluna: pd.to_numeric(pd.Series(list(s.values)), errors="coerce"),
            }
        )
        df = df.dropna(subset=[coluna])
        # descarta a barra ainda em formacao (ver docstring do modulo)
        # `ticker=ticker` pelo mesmo motivo do build_site: o .map() e imediato,
        # mas a garantia fica escrita.
        df = df[df["date"].map(lambda d, ticker=ticker: barra_fechada(ticker, d, agora))]
        df = df.drop_duplicates(subset=["date"], keep="last")
        if len(df):
            quadros.append(df)

    if not quadros:
        return pd.DataFrame(columns=COLS)

    out = quadros[0]
    for df in quadros[1:]:
        out = out.merge(df, on="date", how="outer")
    out = out.sort_values("date").reset_index(drop=True)
    for coluna in SERIES.values():
        if coluna not in out.columns:
            out[coluna] = float("nan")
    return out[COLS]


def completa_ponta(fechamentos: pd.Series, meta: dict | None) -> pd.Series:
    """Acrescenta o ultimo negocio quando a barra diaria do pregao nao veio.

    O Yahoo as vezes devolve nula a barra do ultimo pregao dos indices (22/12/2026:
    S&P 500, Nasdaq e Ibovespa), mas informa o ultimo negocio, com data e hora, em
    `regularMarketPrice`. Encerrado o pregao, ele e o fechamento. Se o pregao ainda
    estiver aberto, quem descarta o dia e `normaliza`, pela regra de `barra_fechada`.
    Nada e estimado: sem preco ou sem horario, a serie volta como veio.
    """
    meta = meta or {}
    preco, quando = meta.get("regularMarketPrice"), meta.get("regularMarketTime")
    fuso = meta.get("exchangeTimezoneName")
    if not preco or quando is None or not fuso or fechamentos.empty:
        return fechamentos
    # yfinance 0.2 entrega segundos desde 1970; a 1.x, um Timestamp.
    if not isinstance(quando, pd.Timestamp):
        quando = pd.Timestamp(quando, unit="s", tz="UTC")
    dia = quando.tz_convert(fuso).normalize()
    if dia.date() <= max(fechamentos.index).date():
        return fechamentos
    if fechamentos.index.tz is None:
        dia = dia.tz_localize(None)
    else:
        dia = pd.Timestamp(dia.date()).tz_localize(fechamentos.index.tz)
    return pd.concat([fechamentos, pd.Series([float(preco)], index=[dia])])


def mescla(antigo: pd.DataFrame, novo: pd.DataFrame) -> pd.DataFrame:
    """Junta por CELULA: o valor novo prevalece, e o vazio nunca apaga o gravado.

    A versao anterior trocava a linha inteira da data. Se um ticker falhasse numa
    rodada, os fechamentos ja gravados dele viravam vazio na janela rebuscada: em
    22/10/2026 sumiram oito pregoes do S&P 500, e em 01/09 e 16/12 o ultimo pregao
    dos tres indices. Rodadas seguintes recompuseram.
    """
    junto = novo.set_index("date").combine_first(antigo.set_index("date"))
    return junto.sort_index().rename_axis("date").reset_index()[COLS]


def busca(start: dt.date, end: dt.date) -> dict:
    """Unico ponto que fala com a internet. Um ticker que falha nao derruba os outros."""
    try:
        import yfinance  # type: ignore
    except ImportError:
        print("[fetch_markets] yfinance nao instalado, pulando.", file=sys.stderr)
        return {}

    bruto = {}
    for ticker in SERIES:
        try:
            papel = yfinance.Ticker(ticker)
            hist = papel.history(
                start=start.isoformat(),
                end=(end + dt.timedelta(days=1)).isoformat(),
                interval="1d",
                auto_adjust=False,
            )
        except Exception as exc:  # noqa: BLE001
            print(f"[fetch_markets] ERRO {ticker}: {exc}", file=sys.stderr)
            continue
        if hist is None or hist.empty or "Close" not in hist:
            print(f"[fetch_markets] {ticker}: resposta vazia", file=sys.stderr)
            continue
        fechamentos = hist["Close"].dropna()
        # O bitcoin negocia 24/7: o ultimo negocio dele nunca e um fechamento.
        if ticker != "BTC-USD":
            try:
                fechamentos = completa_ponta(fechamentos, papel.history_metadata)
            except Exception as exc:  # noqa: BLE001
                print(f"[fetch_markets] {ticker}: ultimo negocio ignorado: {exc}", file=sys.stderr)
        bruto[ticker] = fechamentos
    return bruto


def update(start=INICIO, end=None):
    end = end or _hoje_utc()

    antigo = pd.DataFrame(columns=COLS)
    if os.path.exists(CSV_PATH):
        antigo = pd.read_csv(CSV_PATH)
        antigo["date"] = pd.to_datetime(antigo["date"]).dt.date
        if len(antigo):
            # so rebusca a ponta (sobreposicao p/ revisoes); backfill usa start explicito
            ultimo = max(antigo["date"])
            start = max(start, ultimo - dt.timedelta(days=10))

    bruto = busca(start, end)
    if not bruto:
        print("[fetch_markets] nenhum dado retornado; CSV mantido.", file=sys.stderr)
        return

    novo = normaliza(bruto, agora=_agora_utc())
    if novo.empty:
        print("[fetch_markets] nada novo apos o corte da sessao em curso.")
        return

    combinado = mescla(antigo, novo)
    ticker_de = {coluna: ticker for ticker, coluna in SERIES.items()}
    agora = _agora_utc()
    combinado = fechamento_oficial.completa_buracos(
        combinado,
        encerrado=lambda coluna, data: barra_fechada(ticker_de[coluna], data, agora),
        hoje=agora.date(),
    )
    os.makedirs(os.path.dirname(CSV_PATH), exist_ok=True)
    combinado.to_csv(CSV_PATH, index=False)
    cobertura = {c: int(combinado[c].notna().sum()) for c in SERIES.values()}
    print(f"[fetch_markets] {len(combinado)} datas salvas em {CSV_PATH} | {cobertura}")


if __name__ == "__main__":
    if len(sys.argv) >= 3:
        update(dt.date.fromisoformat(sys.argv[1]), dt.date.fromisoformat(sys.argv[2]))
    else:
        update()
