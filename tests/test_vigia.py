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


def _rede(site, repo, commit="2026-12-24T00:20:00Z", antigos=()):
    """`antigos`: (data do commit, conteudo) antes do ultimo, do mais novo ao mais velho."""

    def baixar(url):
        if url.startswith(vigia.API):
            datas = [commit, *(d for d, _ in antigos)]
            return json.dumps(
                [
                    {"sha": f"c{i}", "commit": {"committer": {"date": d}}}
                    for i, d in enumerate(datas)
                ]
            )
        for i, (_, texto) in enumerate(antigos, 1):
            if f"/c{i}/" in url:
                return texto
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


def test_commit_novo_nao_esconde_deploy_que_vem_falhando():
    """25/12/2026: deploys das 05h13 e das 10h01 falharam, e o vigia deu verde."""
    agora = datetime(2026, 12, 25, 10, 6, tzinfo=UTC)
    antigos = [("2026-12-25T05:13:37Z", "b"), ("2026-12-24T18:29:39Z", "a")]
    rede = _rede("a", "c", commit="2026-12-25T10:01:04Z", antigos=antigos)
    estado, texto = vigia.conferir(B3, agora, rede)
    assert estado == "problema" and "há 4 h" in texto
    # O site ja tem a versao anterior: so o ultimo commit esta a caminho.
    rede = _rede("b", "c", commit="2026-12-25T10:01:04Z", antigos=antigos)
    assert vigia.conferir(B3, agora, rede)[0] == "publicando"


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
        ("relatorio-ipca", "<p>Data de referência: 2026-12-21</p>", date(2026, 12, 21)),
        ("relatorio-ipca", "<p>Data de referência: 21/12/2026</p>", date(2026, 12, 21)),
        ("oil-gas-financial-dashboard", '{"pregao_mercado": "2026-12-22"}', date(2026, 12, 22)),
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
    monkeypatch.setattr(vigia, "rotina_do_mag7", lambda agora: ("ok", "x"))
    monkeypatch.setattr(vigia, "conferir", lambda alvo, agora: ("problema", "parado"))
    assert vigia.main([]) == 1
    assert "problema(s)" in resumo.read_text(encoding="utf-8")
    monkeypatch.setattr(vigia, "conferir", lambda alvo, agora: ("ok", "x"))
    assert vigia.main([]) == 0
    monkeypatch.setattr(vigia, "rotina_do_mag7", lambda agora: ("problema", "não saiu"))
    assert vigia.main([]) == 1


@pytest.mark.parametrize(
    "agora, ultimo, estado",
    [
        # Terca 15/12/2026: a rotina nao publicou e ninguem foi avisado.
        ("2026-12-15T22:59", "2026-12-14", "ok"),  # 19h59: a reserva ainda pode sair
        ("2026-12-15T23:00", "2026-12-14", "problema"),
        ("2026-12-16T02:30", "2026-12-14", "problema"),  # 23h30 de terca em Brasilia
        ("2026-12-16T10:29", "2026-12-14", "problema"),  # quarta cedo: a de terca faltou
        ("2026-12-16T12:47", "2026-12-16", "ok"),
        ("2026-12-19T20:00", "2026-12-18", "ok"),  # sabado
        ("2026-12-21T10:00", "2026-12-18", "ok"),  # segunda cedo
        ("2026-12-22T10:29", "2026-12-18", "problema"),  # terca cedo: a de segunda faltou
    ],
)
def test_rotina_do_mag7_que_nao_mandou_o_email(agora, ultimo, estado):
    agora = datetime.fromisoformat(agora).replace(tzinfo=UTC)
    r = vigia.rotina_do_mag7(agora, lambda url: json.dumps({"lastSent": ultimo}))
    assert r[0] == estado


def test_rotina_do_mag7_sem_trava_legivel_e_problema():
    assert vigia.rotina_do_mag7(AGORA, lambda url: "{}")[0] == "problema"


def test_boletim_semanal_que_nao_saiu_aparece_na_terca():
    """14/12/2026: a edicao nao saiu, e o e-mail de status disse "success"."""
    alvo = next(a for a in vigia.ALVOS if a.repo == "relatorio-ipca")
    html = "Data de referência: 2026-12-07"
    segunda = datetime(2026, 12, 14, 12, 47, tzinfo=UTC)
    terca = datetime(2026, 12, 15, 12, 47, tzinfo=UTC)
    assert vigia.conferir(alvo, segunda, _rede(html, html))[0] == "ok"
    assert vigia.conferir(alvo, terca, _rede(html, html))[0] == "problema"


def test_trimestre_das_petroleiras_e_o_da_mais_atrasada():
    alvo = next(a for a in vigia.ALVOS if a.trimestral)
    texto = '{"mais_recente": "Q4 2026", "mais_antigo": "Q3 2026"}'
    assert alvo.data(texto) == date(2026, 9, 30)


@pytest.mark.parametrize(
    "fim, prazo",
    [
        (date(2026, 6, 30), date(2026, 12, 14)),
        (date(2026, 9, 30), date(2027, 4, 10)),  # o 4T sai com o balanco anual
        (date(2026, 12, 31), date(2027, 6, 14)),
        (date(2027, 3, 31), date(2027, 9, 13)),
    ],
)
def test_prazo_do_trimestre_seguinte(fim, prazo):
    assert vigia.prazo_do_seguinte(fim) == prazo


def _local(tmp_path, monkeypatch, arquivo, conteudo, **item):
    monkeypatch.chdir(tmp_path)
    (tmp_path / arquivo).write_text(conteudo, encoding="utf-8")
    return vigia.conferir_local({"nome": "x", "arquivo": arquivo, **item}, AGORA)


YAML = "procedencia:\n  coletado_em: '2026-12-23'\njanela:\n  inicio: '2023-11-08'\n  fim: '2026-12-10'\n"


def test_local_le_yaml(tmp_path, monkeypatch):
    r = _local(tmp_path, monkeypatch, "c.yaml", YAML, campo="coletado_em", limite_dias=4)
    assert r == ("ok", "dado de 23/12/2026")
    r = _local(tmp_path, monkeypatch, "c.yaml", YAML, campo="fim", limite_dias=9)
    assert r[0] == "problema" and "14 dias" in r[1]


def test_local_le_json_de_uma_linha(tmp_path, monkeypatch):
    r = _local(tmp_path, monkeypatch, "c.json", '{"dia": "2026-12-23"}', campo="dia", limite_dias=4)
    assert r[0] == "ok"


def test_local_trimestre_vencido_no_csv(tmp_path, monkeypatch):
    conteudo = "\ufeffperiodo,data_fim\r\n2026-Q2,2026-06-30\r\n2026-Q1,2026-03-31\r\n"
    r = _local(tmp_path, monkeypatch, "p.csv", conteudo, campo="data_fim", trimestral=True)
    assert r[0] == "problema"
    assert "30/06/2026" in r[1] and "14/12/2026" in r[1]


@pytest.mark.parametrize("arquivo, conteudo", [("c.yaml", "outro: 1\n"), ("p.csv", "a,b\n1,2\n")])
def test_local_sem_a_data_e_problema(tmp_path, monkeypatch, arquivo, conteudo):
    r = _local(tmp_path, monkeypatch, arquivo, conteudo, campo="fim", limite_dias=9)
    assert r[0] == "problema"


def test_local_devolve_codigo_e_nao_usa_rede(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    monkeypatch.delenv("GITHUB_STEP_SUMMARY", raising=False)
    monkeypatch.setattr(vigia, "baixar", lambda url: pytest.fail("usou a rede"))
    (tmp_path / "c.yaml").write_text("fim: '2020-01-01'\n", encoding="utf-8")
    item = {"nome": "x", "arquivo": "c.yaml", "campo": "fim", "limite_dias": 9}
    (tmp_path / "vigia.json").write_text(json.dumps([item]), encoding="utf-8")
    assert vigia.main(["--local", "vigia.json"]) == 1
    (tmp_path / "vigia.json").write_text("[]", encoding="utf-8")
    with pytest.raises(SystemExit):
        vigia.main(["--local", "vigia.json"])


def _execucoes(*pares):
    corpo = json.dumps({"workflow_runs": [{"name": n, "created_at": d} for n, d in pares]})
    return lambda url: corpo


def test_vigia_do_vigia_aceita_qualquer_gatilho():
    rede = _execucoes(
        ("CI", "2026-12-24T11:00:00Z"),
        ("Vigia dos paineis (apos o deploy)", "2026-12-24T10:00:00Z"),
        ("Vigia dos paineis", "2026-12-20T13:00:00Z"),
    )
    r = vigia.conferir_vigia("b3-derivatives-dashboard", AGORA, 2, rede)
    assert r == ("ok", "o vigia rodou em 24/12/2026")


def test_vigia_parado_e_problema_e_outro_workflow_nao_conta():
    rede = _execucoes(("CI", "2026-12-24T11:00:00Z"), ("Vigia dos paineis", "2026-12-20T12:00:00Z"))
    estado, texto = vigia.conferir_vigia("b3-derivatives-dashboard", AGORA, 2, rede)
    assert estado == "problema" and "20/12/2026" in texto and "4 dias" in texto
    rede = _execucoes(("CI", "2026-12-24T11:00:00Z"))
    assert vigia.conferir_vigia("b3-derivatives-dashboard", AGORA, 2, rede)[0] == "problema"


def test_api_fora_do_ar_aparece_mas_nao_reprova(tmp_path, monkeypatch):
    def cai(url):
        raise OSError("403")

    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(vigia, "baixar", cai)
    resumo = tmp_path / "r.md"
    monkeypatch.setenv("GITHUB_STEP_SUMMARY", str(resumo))
    item = {"nome": "Vigia", "vigia_de": "b3-derivatives-dashboard", "limite_dias": 2}
    (tmp_path / "vigia.json").write_text(json.dumps([item]), encoding="utf-8")
    assert vigia.main(["--local", "vigia.json"]) == 0
    assert "não lido" in resumo.read_text(encoding="utf-8")


def test_nome_dos_workflows_do_vigia():
    """O prefixo e a unica ligacao entre conferir_vigia e os workflows."""
    pasta = os.path.join(os.path.dirname(__file__), "..", ".github", "workflows")
    achados = 0
    for arquivo in ("vigia.yml", "vigia-apos-deploy.yml"):
        caminho = os.path.join(pasta, arquivo)
        if os.path.exists(caminho):
            with open(caminho, encoding="utf-8") as f:
                assert f.readline().startswith(f"name: {vigia.NOME_DO_VIGIA}")
            achados += 1
    assert achados
