"""Regra de rolagem: qual vencimento o painel exibe, e contra o que compara.

Substitui test_front_month.py. A regra antiga -- primeiro vencimento -- exibia
contrato em fim de vida nas agricolas, e a variacao d/d atravessava a rolagem,
publicando a troca de contrato como se fosse retorno. Os dois defeitos sao
silenciosos: produzem numero plausivel, com a data certa.

Cada teste trava uma das tres partes da regra (fora o mes corrente, mais
negociado na media da janela, margem) ou a comparacao dentro do mesmo
vencimento.
"""

import os
import sys

import pandas as pd

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "scripts"))

import build_site  # noqa: E402


def linha(date, venc, ajuste, contratos=None, volume=None, codigo="DOL"):
    return {
        "date": date,
        "codigo": codigo,
        "vencimento": venc,
        "ajuste_atual": ajuste,
        "taxa": None,
        "contratos": contratos,
        "volume": volume,
    }


def frame(*linhas):
    df = pd.DataFrame(list(linhas))
    df["mat"] = df["vencimento"].map(build_site.maturity)
    df["date_d"] = pd.to_datetime(df["date"]).dt.date
    return df


def vencs(serie):
    return [p["venc"] for p in serie]


# --------------------------------------------------------------------------- #
# 1. fora o vencimento do mes corrente
# --------------------------------------------------------------------------- #
class TestVencimentoDoMes:
    def test_o_contrato_que_vence_no_mes_nao_e_exibido(self):
        """O caso do boi gordo em 17/12/2026: Z26 vencia naquele mes, nao
        negociava, e o ajuste repetido virava '+0,00%' com a data de ontem."""
        df = frame(
            linha("2026-12-17", "Z26", 393.5, 1230, codigo="BGI"),
            linha("2026-12-17", "F27", 404.5, 1628, codigo="BGI"),
        )
        (p,) = build_site.serie_referencia(df, "BGI")
        assert p["venc"] == "F27"
        assert p["value"] == 404.5

    def test_vence_no_mes_e_o_unico_publicado_entao_vale(self):
        """Serie antiga tem pregao com um vencimento so. Ficar sem ponto seria
        pior do que exibir o do mes, e por isso o filtro cede."""
        df = frame(linha("2026-12-17", "Z26", 393.5, 1230, codigo="BGI"))
        (p,) = build_site.serie_referencia(df, "BGI")
        assert p["venc"] == "Z26"

    def test_vencimento_ja_vencido_fica_de_fora(self):
        df = frame(
            linha("2026-07-30", "F26", 4900.0, 99999),
            linha("2026-07-30", "U26", 5100.0, 20),
        )
        (p,) = build_site.serie_referencia(df, "DOL")
        assert p["venc"] == "U26"


# --------------------------------------------------------------------------- #
# 2. o mais negociado
# --------------------------------------------------------------------------- #
class TestLiquidez:
    def test_escolhe_onde_esta_o_giro(self):
        """O caso do milho: a liquidez pula o vencimento seguinte e vai para o
        da safra (H27), duas vezes e meia maior que o F27 exibido antes."""
        df = frame(
            linha("2026-12-17", "F27", 67.16, 4011, codigo="CCM"),
            linha("2026-12-17", "H27", 71.21, 10601, codigo="CCM"),
        )
        (p,) = build_site.serie_referencia(df, "CCM")
        assert p["venc"] == "H27"
        assert p["contratos"] == 10601

    def test_sem_liquidez_registrada_perde_para_quem_tem(self):
        """`contratos` ausente entra como zero na media: nao pode ganhar de um
        vencimento com liquidez conhecida."""
        df = frame(
            linha("2026-12-17", "F27", 67.16, None, codigo="CCM"),
            linha("2026-12-17", "H27", 71.21, 5, codigo="CCM"),
        )
        (p,) = build_site.serie_referencia(df, "CCM")
        assert p["venc"] == "H27"

    def test_empate_fica_com_o_vencimento_mais_proximo(self):
        df = frame(
            linha("2026-12-17", "H27", 71.0, 100, codigo="CCM"),
            linha("2026-12-17", "F27", 67.0, 100, codigo="CCM"),
        )
        (p,) = build_site.serie_referencia(df, "CCM")
        assert p["venc"] == "F27"

    def test_liquidez_nao_vaza_de_outro_vencimento(self):
        """Regressao de 2026-07-30: o vencimento em tela sem liquidez
        registrada exibia os contratos de OUTRO vencimento -- numero
        plausivel, contrato errado."""
        df = frame(
            linha("2026-07-30", "Q26", 5000.0, None, None),
            linha("2026-07-30", "U26", 5100.0, None, 3255726.4),
        )
        (p,) = build_site.serie_referencia(df, "DOL")
        assert p["venc"] == "Q26"
        assert "contratos" not in p


# --------------------------------------------------------------------------- #
# 3. media movel da liquidez e margem
# --------------------------------------------------------------------------- #
class TestFreios:
    def _dias(self, pares, codigo="SJC"):
        """Um pregao por dia, com dois vencimentos e os contratos negociados dados."""
        linhas = []
        for i, (oi_f, oi_k) in enumerate(pares, start=1):
            d = f"2026-12-{i:02d}"
            linhas.append(linha(d, "F27", 27.0, oi_f, codigo=codigo))
            linhas.append(linha(d, "K27", 28.0, oi_k, codigo=codigo))
        return frame(*linhas)

    def test_vantagem_pequena_nao_rola(self):
        """Em contrato fino os dois vencimentos trocam de lugar quase todo dia.
        Sem a margem, o painel trocaria de contrato dezenas de vezes por ano, e
        cada troca e um degrau no grafico.

        O primeiro pregao define a escolha pelo criterio puro: a margem protege
        uma escolha existente, e no primeiro dia nao ha o que proteger.
        """
        df = self._dias([(100, 90)] + [(100, 110)] * 5)
        assert set(vencs(build_site.serie_referencia(df, "SJC"))) == {"F27"}

    def test_vantagem_grande_e_sustentada_rola(self):
        df = self._dias([(100, 90)] + [(100, 500)] * 6)
        serie = vencs(build_site.serie_referencia(df, "SJC"))
        assert serie[0] == "F27"
        assert serie[-1] == "K27"

    def test_um_pico_de_um_dia_e_absorvido(self):
        """E a razao de a liquidez entrar pela MEDIA, e nao pelo dia.

        Limite honesto: a media AMORTECE o pico, nao imuniza contra ele. Um
        unico pregao com giro varias vezes maior ainda e capaz de
        virar a media da janela -- o que a janela compra e que oscilacao
        ordinaria de contrato fino nao vire rolagem.
        """
        df = self._dias([(100, 90)] * 10 + [(100, 200)])
        assert set(vencs(build_site.serie_referencia(df, "SJC"))) == {"F27"}

    def test_a_media_usa_a_janela_declarada(self):
        assert build_site.JANELA_LIQUIDEZ >= 5
        assert 0 < build_site.MARGEM_ROLAGEM < 1

    def test_contrato_em_tela_que_some_rola_na_hora(self):
        """Vencimento que deixou de ser publicado nao espera media nenhuma."""
        df = frame(
            linha("2026-12-01", "F27", 27.0, 100, codigo="SJC"),
            linha("2026-12-01", "K27", 28.0, 10, codigo="SJC"),
            linha("2026-12-02", "K27", 28.5, 10, codigo="SJC"),
        )
        assert vencs(build_site.serie_referencia(df, "SJC")) == ["F27", "K27"]

    def test_o_dia_da_rolagem_vem_marcado(self):
        df = frame(
            linha("2026-12-01", "F27", 27.0, 100, codigo="SJC"),
            linha("2026-12-02", "K27", 28.5, 10, codigo="SJC"),
        )
        serie = build_site.serie_referencia(df, "SJC")
        assert "rolagem" not in serie[0]
        assert serie[1]["rolagem"] is True


# --------------------------------------------------------------------------- #
# 4. a variacao d/d nao atravessa a rolagem
# --------------------------------------------------------------------------- #
class TestVariacao:
    def test_compara_o_mesmo_vencimento_no_dia_da_rolagem(self):
        """O caso do Ibovespa futuro em 17/12/2026: a regra antiga comparou o
        G27 de hoje com o Z26 de ontem e publicou +2,91%. O contrato subiu
        0,88%; o resto era o spread entre vencimentos."""
        df = frame(
            linha("2026-12-16", "Z26", 163401.0, 10, codigo="IND"),
            linha("2026-12-16", "G27", 166686.0, 61700, codigo="IND"),
            linha("2026-12-17", "G27", 168156.0, 37425, codigo="IND"),
        )
        atual = {"date": "2026-12-17", "venc": "G27", "value": 168156.0}
        anterior = {"date": "2026-12-16", "venc": "Z26", "value": 163401.0}
        base, var = build_site.variacao_no_mesmo_venc(df, "IND", atual, anterior)
        assert base == 166686.0
        assert var == 0.88

    def test_sem_rolagem_compara_direto(self):
        df = frame(linha("2026-12-16", "G27", 166686.0, 100, codigo="IND"))
        atual = {"date": "2026-12-17", "venc": "G27", "value": 168156.0}
        anterior = {"date": "2026-12-16", "venc": "G27", "value": 166686.0}
        base, var = build_site.variacao_no_mesmo_venc(df, "IND", atual, anterior)
        assert base == 166686.0
        assert var == 0.88

    def test_contrato_recem_listado_nao_tem_comparacao(self):
        """Sem preco do mesmo vencimento no pregao anterior, a variacao e None.
        Zero diria 'nao mudou', que e uma afirmacao, e falsa."""
        df = frame(linha("2026-12-16", "Z26", 163401.0, 10, codigo="IND"))
        atual = {"date": "2026-12-17", "venc": "G27", "value": 168156.0}
        anterior = {"date": "2026-12-16", "venc": "Z26", "value": 163401.0}
        assert build_site.variacao_no_mesmo_venc(df, "IND", atual, anterior) == (None, None)

    def test_rolagem_do_di_compara_taxa_com_taxa(self):
        """30/12/2026: a taxa do F28 foi subtraida do PU dele na vespera, e o
        painel publicou -8.806.722,3 bps."""
        ontem = linha("2026-12-29", "F28", 88080.58, 490000, codigo="DI1")
        ontem["taxa"] = 13.45
        atual = {"date": "2026-12-30", "venc": "F28", "value": 13.357}
        anterior = {"date": "2026-12-29", "venc": "Z27", "value": 13.455}
        base, var = build_site.variacao_no_mesmo_venc(frame(ontem), "DI1", atual, anterior)
        assert base == 13.45
        assert var == -9.3

    def test_rolagem_do_di_sem_o_vencimento_na_vespera(self):
        df = frame(linha("2026-12-29", "Z27", 88900.0, 10, codigo="DI1"))
        atual = {"date": "2026-12-30", "venc": "F28", "value": 13.357}
        anterior = {"date": "2026-12-29", "venc": "Z27", "value": 13.455}
        assert build_site.variacao_no_mesmo_venc(df, "DI1", atual, anterior) == (None, None)

    def test_variacao_impossivel_de_taxa_nao_e_publicada(self, capsys):
        serie = [
            {"date": "2026-12-29", "venc": "J27", "value": 88080.58},
            {"date": "2026-12-30", "venc": "J27", "value": 5.56},
        ]
        item = build_site._item_b3(None, "FRC", "FRA de Cupom (FRC)", serie)
        assert item["prev"] is None and item["variation"] is None
        assert "::warning::FRC" in capsys.readouterr().out

    def test_ajuste_repetido_so_e_sem_negocio_sem_volume(self):
        """O FRC repete a taxa em dias de bilhoes negociados: passo de 0,01."""
        ontem = {"date": "2026-11-10", "venc": "J27", "value": 5.88}
        hoje = {"date": "2026-11-11", "venc": "J27", "value": 5.88}
        com = build_site._item_b3(None, "FRC", "FRC", [ontem, {**hoje, "volume": 4.6e9}])
        sem = build_site._item_b3(None, "FRC", "FRC", [ontem, hoje])
        assert "sem_negocio" not in com
        assert sem["sem_negocio"] is True

    def test_rolagem_do_di_vem_marcada(self):
        """O vencimento mais perto de 252 dias uteis muda de Z27 para F28."""
        linhas = []
        for dia in ("2026-12-01", "2026-12-30"):
            for venc in ("Z27", "F28"):
                linhas.append({**linha(dia, venc, 88000.0, 10, codigo="DI1"), "taxa": 13.4})
        serie = build_site.di_front_rate_series(frame(*linhas))
        assert vencs(serie) == ["Z27", "F28"]
        assert "rolagem" not in serie[0]
        assert serie[1]["rolagem"] is True


# --------------------------------------------------------------------------- #
# 5. o que nao mudou
# --------------------------------------------------------------------------- #
def test_uma_linha_por_data():
    df = frame(
        linha("2026-07-29", "Q26", 4990.0, 5, 500.0),
        linha("2026-07-29", "U26", 5090.0, 6, 600.0),
        linha("2026-07-30", "Q26", 5000.0, 7, 700.0),
    )
    serie = build_site.serie_referencia(df, "DOL")
    assert [p["date"] for p in serie] == ["2026-07-29", "2026-07-30"]


def test_sem_preco_a_serie_fica_vazia():
    df = frame(linha("2026-07-30", "Q26", None, 20, 2000.0))
    assert build_site.serie_referencia(df, "DOL") == []
