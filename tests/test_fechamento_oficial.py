"""Pregoes que o Yahoo deixou em branco, completados pela fonte oficial (22/12/2026)."""

import datetime as dt
import os
import sys

import pandas as pd
import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "scripts"))

import fechamento_oficial as fo  # noqa: E402

NAN = float("nan")
D18, D21, D22 = dt.date(2026, 12, 18), dt.date(2026, 12, 21), dt.date(2026, 12, 22)
HOJE = dt.date(2026, 12, 23)


def _serie(sp22=NAN):
    return pd.DataFrame(
        [
            (D18, 7340.0, 24888.18, 45000.0, 166000.0),
            (D21, 7349.16, 25017.28, 44984.0, 167388.0),
            (D22, sp22, NAN, 47983.0, NAN),
        ],
        columns=["date", "sp500", "nasdaq", "btc", "ibov"],
    )


def _sempre(coluna, data):
    return True


def _fonte(tabelas):
    def buscar(coluna, inicio, fim):
        if coluna not in tabelas:
            raise TimeoutError
        return tabelas[coluna]

    return buscar


def test_b3_preenche_o_ibovespa_e_a_queda_do_fred_nao_atrapalha():
    b3 = {D18: 166000.0, D21: 167387.99, D22: 165944.87}
    r = fo.completa_buracos(_serie(), _sempre, HOJE, _fonte({"ibov": b3}))
    assert r.loc[2, "ibov"] == 165944.87
    assert r.loc[1, "ibov"] == 167388.0, "valor gravado nunca e trocado"
    assert pd.isna(r.loc[2, "sp500"]) and pd.isna(r.loc[2, "nasdaq"])


@pytest.mark.parametrize(
    "fonte",
    [
        {D18: 150000.0, D21: 151000.0, D22: 149000.0},  # outra serie
        {D21: 167388.0, D22: 165944.87},  # so um dia para conferir
        {D18: 166000.0, D21: 167388.0},  # sem o dia: feriado na praca
    ],
)
def test_fonte_que_nao_confere_ou_nao_tem_o_dia_nao_preenche(fonte):
    r = fo.completa_buracos(_serie(), _sempre, HOJE, _fonte({"ibov": fonte}))
    assert pd.isna(r.loc[2, "ibov"])


def test_pregao_aberto_e_serie_completa_nao_consultam_a_fonte():
    def proibido(*_):
        raise AssertionError("nao deveria consultar")

    fo.completa_buracos(_serie(), lambda c, d: d < D22, HOJE, proibido)


def test_le_grade_da_b3():
    grade = {
        "results": [
            {"day": 21, "rateValue11": "160.000,10", "rateValue12": "167.388,25"},
            {"day": 22, "rateValue11": None, "rateValue12": "165.944,87"},
            {"day": 31, "rateValue11": None, "rateValue12": None},
        ]
    }
    r = fo.le_grade_b3(grade, 2026)
    assert r == {
        dt.date(2026, 11, 21): 160000.10,
        D21: 167388.25,
        D22: 165944.87,
    }
    with pytest.raises(ValueError):
        fo.le_grade_b3({"results": None}, 2026)


def test_le_csv_do_fred_ignora_ausente():
    r = fo.le_csv_fred("observation_date,NASDAQCOM\n2026-12-18,24888.180\n2026-12-25,.\n")
    assert r == {D18: 24888.18}


def test_b3_tenta_o_segundo_codigo_quando_o_primeiro_volta_vazio(monkeypatch):
    class Resposta:
        def __init__(self, corpo):
            self.corpo = corpo

        def raise_for_status(self):
            pass

        def json(self):
            return self.corpo

    respostas = [
        Resposta({"results": None}),
        Resposta({"results": [{"day": 22, "rateValue12": "165.944,87"}]}),
    ]
    monkeypatch.setattr(fo.requests, "get", lambda *a, **k: respostas.pop(0))
    assert fo.busca_b3(D18, HOJE) == {D22: 165944.87}
