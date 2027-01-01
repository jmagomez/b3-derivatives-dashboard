"""EIA: o que ja foi gravado nao some, e a chave nao aparece no log."""

import datetime as dt
import os
import sys

import pandas as pd
import pytest
import requests

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "scripts"))

import fetch_eia  # noqa: E402


def _quadro(**colunas):
    return pd.DataFrame({"date": pd.to_datetime(["2026-12-28", "2026-12-29"]), **colunas})


def test_serie_que_faltou_na_resposta_nao_apaga_o_valor_gravado():
    antigo = _quadro(brent=[90.11, 88.09], wti=[82.42, 80.90])
    novo = _quadro(brent=[90.11, None], wti=[82.42, 81.00])
    junto = fetch_eia.mescla(antigo, novo)
    assert junto["brent"].tolist() == [90.11, 88.09]
    assert junto["wti"].tolist() == [82.42, 81.00]  # revisao da fonte prevalece


def test_ordem_das_colunas_do_csv_e_estavel():
    junto = fetch_eia.mescla(_quadro(brent=[1, 2], wti=[3, 4]), _quadro(wti=[3, 4]))
    assert list(junto.columns) == ["date", "brent", "wti"]


def test_falha_nao_imprime_a_url_com_a_chave(monkeypatch):
    class Sessao:
        def get(self, url, params, timeout):
            resposta = requests.Response()
            resposta.status_code = 503
            resposta.url = f"{url}?api_key=valor-de-teste"
            return resposta

    monkeypatch.setattr(fetch_eia.time, "sleep", lambda s: None)
    with pytest.raises(RuntimeError) as erro:
        fetch_eia.fetch_range(dt.date(2026, 12, 1), dt.date(2026, 12, 2), session=Sessao())
    assert "HTTP 503" in str(erro.value)
    assert "valor-de-teste" not in str(erro.value)
