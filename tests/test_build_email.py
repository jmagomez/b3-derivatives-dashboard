"""Testes de build_email.py (funcoes puras, sem rede/disco).

Antes desta bateria de testes, build_email.py nao tinha NENHUMA cobertura --
inclusive a logica de aviso de defasagem (fmt, fmt_date, mensagens_atraso) que
foi alterada nesta mesma sessao para rastrear "btc" separado de "markets"
(ver scripts/build_site.py e tests/test_card_dia_util.py). mensagens_atraso()
foi extraida de main() especificamente para poder ser testada sem tocar em
disco (main() le e escreve arquivo).
"""

import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "scripts"))

import build_email  # noqa: E402


def test_fmt_none_vira_traco():
    assert build_email.fmt(None) == "-"


def test_fmt_usa_separador_decimal_brasileiro():
    assert build_email.fmt(1234.5) == "1.234,50"
    assert build_email.fmt(-7.1) == "-7,10"


def test_fmt_date_converte_iso_para_br():
    assert build_email.fmt_date("2026-08-21") == "21/08/2026"
    assert build_email.fmt_date("2026-08-21T10:00:00") == "21/08/2026"


def test_fmt_date_vazio_vira_traco():
    assert build_email.fmt_date(None) == "-"
    assert build_email.fmt_date("") == "-"


def test_sem_fonte_defasada_nao_gera_aviso():
    frescor = {"b3": {"last_date": "2026-08-21", "dias": 1}}
    assert build_email.mensagens_atraso(frescor) == []


def test_btc_defasado_sozinho_gera_aviso():
    """Caso real desta sessao: markets (SP500) em dia, btc atrasado -- precisa
    acusar mesmo com as outras fontes do Yahoo saudaveis (por isso btc e
    rastreado a parte de markets em scripts/build_site.py)."""
    frescor = {
        "markets": {"last_date": "2026-08-21", "dias": 0},
        "btc": {"last_date": "2026-08-16", "dias": 5},
    }
    msgs = build_email.mensagens_atraso(frescor)
    assert len(msgs) == 1
    assert "Bitcoin (Yahoo)" in msgs[0]
    assert "16/08/2026" in msgs[0]
    assert "5 dias" in msgs[0]


def test_fonte_desconhecida_usa_limite_padrao_de_7_dias():
    acima_do_padrao = {"nova_fonte": {"last_date": "2026-08-10", "dias": 8}}
    assert len(build_email.mensagens_atraso(acima_do_padrao)) == 1

    dentro_do_padrao = {"nova_fonte": {"last_date": "2026-08-15", "dias": 6}}
    assert build_email.mensagens_atraso(dentro_do_padrao) == []


def test_dias_none_nao_gera_aviso_nem_quebra():
    """dias pode vir None (data mal formada); deve ser ignorado, nao contado
    como defasado."""
    frescor = {"b3": {"last_date": None, "dias": None}}
    assert build_email.mensagens_atraso(frescor) == []


def test_ordem_alfabetica_por_chave_da_fonte():
    frescor = {
        "markets": {"last_date": "2026-08-01", "dias": 20},
        "btc": {"last_date": "2026-08-01", "dias": 20},
        "eia": {"last_date": "2026-08-01", "dias": 20},
    }
    msgs = build_email.mensagens_atraso(frescor)
    assert len(msgs) == 3
    assert "Bitcoin" in msgs[0]
    assert "petr" in msgs[1]
    assert "S&P 500" in msgs[2]


def test_frescor_vazio_nao_gera_aviso():
    assert build_email.mensagens_atraso({}) == []


def test_nome_e_limite_do_proprio_frescor_tem_precedencia():
    """build_site grava nome/limite no summary.json; e-mail e dashboard so leem."""
    frescor = {"b3": {"last_date": "2026-08-10", "dias": 6, "nome": "B3 (custom)", "limite": 5}}
    assert build_email.mensagens_atraso(frescor) == ["B3 (custom) parado em 10/08/2026 (6 dias)"]
    frescor["b3"]["limite"] = 6
    assert build_email.mensagens_atraso(frescor) == []


def test_volta_de_feriado_emendado_nao_acusa_a_b3_de_parada():
    """Natal de 2026: pregao em 23/12 e o seguinte em 28/12, publicado depois das
    21h, quando ja e 29/12 em UTC. Um dia a mais sem dado novo, e acusa."""
    ate_o_ultimo_minuto = {
        "b3": {"last_date": "2026-12-23", "dias": 6},
        "bcb": {"last_date": "2026-02-13", "dias": 6},
        "markets": {"last_date": "2026-12-24", "dias": 5},
    }
    assert build_email.mensagens_atraso(ate_o_ultimo_minuto) == []
    um_dia_depois = {k: {**v, "dias": v["dias"] + 1} for k, v in ate_o_ultimo_minuto.items()}
    assert len(build_email.mensagens_atraso(um_dia_depois)) == 3


def test_fontes_py_e_a_unica_definicao_de_limites():
    import fontes

    assert set(fontes.FONTES) >= {"b3", "bcb", "eia", "markets", "btc"}
    assert not hasattr(build_email, "LIMITES") and not hasattr(build_email, "NOMES")


# --------------------------------------------------------------------------- #
# marcas da coluna "Ref.": o que a data sozinha nao conta
# --------------------------------------------------------------------------- #
class TestRefHtml:
    def test_data_em_dia_sai_limpa(self):
        assert build_email.ref_html({"date": "2026-12-17"}) == "17/12/2026"

    def test_fonte_atrasada_traz_a_idade_em_dias_uteis(self):
        html = build_email.ref_html({"date": "2026-12-15", "defasagem_du": 2})
        assert "2 dias úteis atrás" in html

    def test_ajuste_repetido_e_marcado(self):
        """O caso do boi gordo em 12/2026: contrato em vencimento, sem negocio,
        ajuste herdado do pregao anterior e variacao +0,00% com a data de
        ontem. A data estava certa; o preco era eco."""
        html = build_email.ref_html({"date": "2026-12-17", "sem_negocio": True})
        assert "sem negócio" in html

    def test_rolagem_e_marcada(self):
        html = build_email.ref_html({"date": "2026-12-17", "rolagem": True})
        assert "rolagem" in html

    def test_as_marcas_se_acumulam_com_o_atraso(self):
        html = build_email.ref_html(
            {"date": "2026-12-15", "defasagem_du": 2, "sem_negocio": True, "rolagem": True}
        )
        assert "2 dias úteis atrás" in html
        assert "sem negócio · rolagem" in html

    def test_item_sem_data_nao_quebra(self):
        assert build_email.ref_html({}) == "-"


class TestCorpoDoEmail:
    """O corpo inteiro, e nao so as funcoes: os defeitos estavam na montagem."""

    def _corpo(self, tmp_path, monkeypatch):
        import json

        resumo = {
            "generated_at": "2026-12-24T00:12:00",
            "generated_at_utc": "2026-12-24T00:12:05+00:00",
            "last_date": "2026-12-23",
            "items": [
                {"label": "DI Futuro", "unit": "% a.a.", "date": "2026-12-23", "value": 13.552,
                 "variation": -4.7, "var_unit": "bps", "venc": "Z27"},
                {"label": "S&P 500", "unit": "pontos", "date": "2026-12-23", "value": 7318.07,
                 "variation": -0.42, "var_unit": "pct", "venc": None},
            ],
        }  # fmt: skip
        entrada, saida = tmp_path / "s.json", tmp_path / "e.html"
        entrada.write_text(json.dumps(resumo), encoding="utf-8")
        monkeypatch.setattr(build_email, "SUMMARY", str(entrada))
        monkeypatch.setattr(build_email, "OUT", str(saida))
        build_email.main()
        return saida.read_text(encoding="utf-8")

    def test_taxa_sai_com_tres_casas_e_preco_com_duas(self, tmp_path, monkeypatch):
        corpo = self._corpo(tmp_path, monkeypatch)
        assert "13,552" in corpo
        assert "7.318,07<" in corpo

    def test_cada_valor_traz_a_unidade(self, tmp_path, monkeypatch):
        corpo = self._corpo(tmp_path, monkeypatch)
        assert "% a.a.</span>" in corpo and "pontos</span>" in corpo

    def test_datas_em_formato_brasileiro_e_hora_de_brasilia(self, tmp_path, monkeypatch):
        corpo = self._corpo(tmp_path, monkeypatch)
        assert "fechamento de 23/12/2026" in corpo
        # 00h12 UTC de 24/12 ainda e 23/12 em Brasilia.
        assert "23/12/2026, 21h12 (Brasília)" in corpo
        assert "2026-12" not in corpo

    def test_item_sem_vencimento_nao_mostra_parenteses_vazio(self, tmp_path, monkeypatch):
        assert "()" not in self._corpo(tmp_path, monkeypatch)

    def test_texto_acentuado(self, tmp_path, monkeypatch):
        corpo = self._corpo(tmp_path, monkeypatch)
        for sem_acento in ("Precos", " posicao ", "pregao", "variacao", "negocio", "sessoes"):
            assert sem_acento not in corpo
