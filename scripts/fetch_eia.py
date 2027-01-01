"""Precos EIA (gratuito, requer EIA_API_KEY): Brent Dated, WTI Spot e produtos
(gasolina, diesel/heating oil, jet fuel) usados para os crack spreads.

Fonte: https://api.eia.gov/v2/petroleum/pri/spt/data/
Nao ha fonte gratuita para a curva de futuros ICE Brent/CME WTI (paginas de
settlement sao protegidas por anti-bot e exigem assinatura) - por isso
usamos apenas os precos a vista (spot).
"""

import datetime as dt
import os
import sys
import time

import pandas as pd
import requests

API_KEY = os.environ.get("EIA_API_KEY", "")
BASE = "https://api.eia.gov/v2/petroleum/pri/spt/data/"

# codigo da serie EIA -> nome da coluna no CSV
SERIES = {
    "RBRTE": "brent",  # Europe Brent Spot Price FOB ($/bbl)
    "RWTC": "wti",  # Cushing OK WTI Spot Price FOB ($/bbl)
    "EER_EPMRU_PF4_Y35NY_DPG": "gasoline",  # NY Harbor Conventional Gasoline Regular ($/gal)
    "EER_EPD2F_PF4_Y35NY_DPG": "diesel",  # NY Harbor No. 2 Heating Oil ($/gal) - proxy diesel
    "EER_EPJK_PF4_RGC_DPG": "jet_fuel",  # US Gulf Coast Kerosene-Type Jet Fuel ($/gal)
}

CSV_PATH = os.path.join(os.path.dirname(__file__), "..", "data", "eia.csv")


def fetch_range(start: dt.date, end: dt.date, session=None, retries: int = 3) -> list:
    session = session or requests.Session()
    rows = []
    offset = 0
    length = 5000
    while True:
        params = {
            "api_key": API_KEY,
            "frequency": "daily",
            "data[0]": "value",
            "start": start.isoformat(),
            "end": end.isoformat(),
            "sort[0][column]": "period",
            "sort[0][direction]": "asc",
            "offset": offset,
            "length": length,
        }
        for i, code in enumerate(SERIES):
            params[f"facets[series][{i}]"] = code
        last_err = None
        data = None
        for attempt in range(retries):
            try:
                r = session.get(BASE, params=params, timeout=60)
                r.raise_for_status()
                data = r.json().get("response", {}).get("data", [])
                break
            except Exception as e:  # noqa: BLE001
                # So o tipo e o status: o texto da excecao traz a URL, com a chave.
                status = getattr(getattr(e, "response", None), "status_code", None)
                last_err = f"{type(e).__name__}{f' HTTP {status}' if status else ''}"
                time.sleep(3 * (attempt + 1))
        else:
            raise RuntimeError(f"Falha ao baixar EIA offset={offset}: {last_err}")
        rows.extend(data)
        if len(data) < length:
            break
        offset += length
        time.sleep(0.3)
    return rows


def mescla(antigo: pd.DataFrame, novo: pd.DataFrame) -> pd.DataFrame:
    """Junta por CELULA: o valor novo prevalece, e o vazio nunca apaga o gravado.

    Trocar a linha inteira da data apagava o Brent ja gravado quando a EIA devolvia
    so o WTI daquele dia. E a mesma regra de `fetch_markets.mescla`.
    """
    junto = novo.set_index("date").combine_first(antigo.set_index("date"))
    colunas = [c for c in SERIES.values() if c in junto.columns]
    return junto[colunas].sort_index().rename_axis("date").reset_index()


def update(start=dt.date(2020, 1, 1), end=None):
    if not API_KEY:
        print("[fetch_eia] EIA_API_KEY nao configurada, pulando.", file=sys.stderr)
        return
    end = end or dt.date.today()

    old = pd.DataFrame()
    fetch_start = start
    if os.path.exists(CSV_PATH):
        old = pd.read_csv(CSV_PATH, parse_dates=["date"])
        if len(old):
            last = old["date"].max().date()
            # max, nao min: com min o inicio voltava a 2020-01-01 em toda execucao
            # diaria e rebaixava ~6 anos de historico sem necessidade.
            fetch_start = max(start, last - dt.timedelta(days=10))  # sobreposicao p/ revisoes

    try:
        rows = fetch_range(fetch_start, end)
    except Exception as e:  # noqa: BLE001
        print(f"[fetch_eia] ERRO: {e}", file=sys.stderr)
        return

    if not rows:
        print("[fetch_eia] Nenhum dado retornado.")
        return

    df = pd.DataFrame(rows)
    df["date"] = pd.to_datetime(df["period"])
    df["serie"] = df["series"].map(SERIES)
    df["value"] = pd.to_numeric(df["value"], errors="coerce")
    df = df.dropna(subset=["serie", "value"])
    pivot = df.pivot_table(
        index="date", columns="serie", values="value", aggfunc="last"
    ).reset_index()

    combined = pivot.sort_values("date") if old.empty else mescla(old, pivot)

    os.makedirs(os.path.dirname(CSV_PATH), exist_ok=True)
    combined.to_csv(CSV_PATH, index=False)
    print(f"[fetch_eia] {len(combined)} dias salvos em {CSV_PATH}")


if __name__ == "__main__":
    if len(sys.argv) >= 3:
        update(dt.date.fromisoformat(sys.argv[1]), dt.date.fromisoformat(sys.argv[2]))
    else:
        update()
