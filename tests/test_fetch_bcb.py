"""Virada do ano: o pedaco do ano novo ainda sem dado nao pode custar o do ano velho.

Em 01/01/2027 o SGS respondeu 404 ao intervalo de 2027, e as quatro series (CDI,
Selic, PTAX e IPCA) deixaram de ser atualizadas, com o dado de 2026 ja baixado.
"""

import datetime as dt
import os
import sys

import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "scripts"))

import fetch_bcb  # noqa: E402


class Resposta:
    def __init__(self, status, corpo=None):
        self.status_code = status
        self._corpo = corpo

    def raise_for_status(self):
        if self.status_code >= 400:
            raise RuntimeError(f"HTTP {self.status_code}")

    def json(self):
        return self._corpo


def _sgs(monkeypatch, respostas: dict):
    """`respostas`: ano do pedaco pedido -> Resposta."""
    pedidos = []

    def get(url, params, timeout):
        pedidos.append(params["dataInicial"])
        return respostas[int(params["dataInicial"][-4:])]

    monkeypatch.setattr(fetch_bcb.requests, "get", get)
    monkeypatch.setattr(fetch_bcb.time, "sleep", lambda s: None)
    return pedidos


def test_ano_novo_sem_dado_mantem_o_ano_velho(monkeypatch):
    ipca = [{"data": "01/12/2026", "valor": "0.33"}]
    pedidos = _sgs(monkeypatch, {2026: Resposta(200, ipca), 2027: Resposta(404)})
    df = fetch_bcb.fetch_series(433, dt.date(2026, 10, 22), dt.date(2027, 1, 12))
    assert df.to_dict("records") == [{"date": "2026-12-01", "value": 0.33}]
    assert len(pedidos) == 2  # 404 nao e repetido


def test_serie_toda_sem_dado_continua_sendo_falha(monkeypatch):
    _sgs(monkeypatch, {2026: Resposta(404)})
    with pytest.raises(RuntimeError, match="sem nenhum dado"):
        fetch_bcb.fetch_series(7, dt.date(2026, 1, 1), dt.date(2026, 2, 1))


def test_erro_do_servidor_continua_sendo_falha(monkeypatch):
    _sgs(monkeypatch, {2026: Resposta(200, []), 2027: Resposta(503)})
    with pytest.raises(RuntimeError, match="503"):
        fetch_bcb.fetch_series(12, dt.date(2026, 12, 21), dt.date(2027, 1, 4))
