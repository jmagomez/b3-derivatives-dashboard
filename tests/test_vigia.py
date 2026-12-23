"""Vigia dos paineis. Offline: a rede entra como funcao falsa."""

import json
import os
import sys
from datetime import UTC, date, datetime

import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "scripts"))

import vigia  # noqa: E402

AGORA = datetime(2026, 12, 24, 12, 47, tzinfo=UTC)
B3 = vigia.ALVOS[0]


def _rede(site, repo, commit="2026-12-24T00:20:00Z"):
    def baixar(url):
        if url.startswith(vigia.API):
            return json.dumps([{"commit": {"committer": {"date": commit}}}])
        conteudo = site if url.startswith(vigia.SITE) else repo
        if isinstance(conteudo, Exception):
            raise conteudo
        return conteudo

    return baixar


def _dado(dia):
    return json.dumps({"last_date": dia})


def test_site_igual_e_dado_recente_passa():
    d = _dado("2026-12-23")
    assert vigia.conferir(B3, AGORA, _rede(d, d)) == ("ok", "dado de 23/12/2026")


def test_site_atras_do_repositorio_e_o_caso_que_motivou_o_vigia():
    estado, texto = vigia.conferir(B3, AGORA, _rede(_dado("2026-12-22"), _dado("2026-12-23")))
    assert estado == "problema"
    assert "12 h" in texto


def test_commit_recente_ainda_pode_estar_publicando():
    rede = _rede("velho", _dado("2026-12-23"), commit="2026-12-24T11:00:00Z")
    assert vigia.conferir(B3, AGORA, rede)[0] == "publicando"


def test_site_e_repositorio_parados_juntos():
    d = _dado("2026-11-06")
    estado, texto = vigia.conferir(B3, AGORA, _rede(d, d))
    assert estado == "problema"
    assert "06/11/2026" in texto and "48 dias" in texto


def test_feriado_emendado_nao_alarma():
    d = _dado("2026-12-23")
    segunda = datetime(2026, 12, 28, 12, 47, tzinfo=UTC)
    assert vigia.conferir(B3, segunda, _rede(d, d))[0] == "ok"


def test_site_fora_do_ar():
    estado, texto = vigia.conferir(B3, AGORA, _rede(OSError("sem rota"), "x"))
    assert estado == "problema" and "não respondeu" in texto


def test_formato_que_mudou_nao_passa_por_ok():
    estado, texto = vigia.conferir(B3, AGORA, _rede("{}", "{}"))
    assert estado == "problema" and "formato mudou" in texto


@pytest.mark.parametrize(
    "repo, texto, esperado",
    [
        ("resumo-focus-public", "Dados de 18 de dezembro de 2026", date(2026, 12, 18)),
        ("resumo-focus-public", "Dados de 5 de março de 2027", date(2027, 3, 5)),
        ("ibov-spx-pe-dashboard", 'Dados até <b style="x">22/12/2026</b>', date(2026, 12, 22)),
        ("vendas-liquidos", '{"ultimo_completo": "2026-11"}', date(2026, 11, 30)),
        ("projeto_bloomberg", 'window.P = {"last_date": "2026-12-22"}', date(2026, 12, 22)),
        (
            "anp-ppi-dashboard",
            '{"products": {"a": {"weeks": [{"end": "2026-12-04"}, {"end": "2026-12-11"}]}}}',
            date(2026, 12, 11),
        ),
    ],
)
def test_cada_fonte_le_a_propria_data(repo, texto, esperado):
    alvo = next(a for a in vigia.ALVOS if a.repo == repo)
    assert alvo.data(texto) == esperado


def test_so_alerta_de_nivel_erro_da_anp_interessa():
    corpo = json.dumps(
        {"alertas": [{"nivel": "aviso", "texto": "a"}, {"nivel": "erro", "texto": "b"}]}
    )
    assert vigia.alertas_da_anp(lambda _: corpo) == ["b"]


def test_problema_devolve_codigo_1_e_escreve_o_resumo(tmp_path, monkeypatch):
    resumo = tmp_path / "r.md"
    monkeypatch.setenv("GITHUB_STEP_SUMMARY", str(resumo))
    monkeypatch.setattr(vigia, "alertas_da_anp", list)
    monkeypatch.setattr(vigia, "conferir", lambda alvo, agora: ("problema", "parado"))
    assert vigia.main() == 1
    assert "problema(s)" in resumo.read_text(encoding="utf-8")
    monkeypatch.setattr(vigia, "conferir", lambda alvo, agora: ("ok", "x"))
    assert vigia.main() == 0
