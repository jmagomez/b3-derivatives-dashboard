"""Pregao parcial da B3 (so ICF) nao pode virar "ultimo pregao" nem ser dado como coletado.

Incidente real (12/2026): data/ajustes/2026.csv tinha 03/11, 10/11, 11/11, 12/11,
11/12, 14/12 e 15/12 so com linhas de ICF. O titulo do e-mail dizia "fechamento
14/12" com boi, milho e soja em 10/12, e os dias nunca eram rebuscados porque
existing_dates() contava qualquer linha como "dia coletado". Os dados abaixo
reproduzem esse formato (valores de 10 e 11/12 do proprio CSV).
"""

import datetime as dt
import os
import sys

import pandas as pd
import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "scripts"))

import build_email  # noqa: E402
import build_site  # noqa: E402
import cobertura  # noqa: E402
import fetch_b3  # noqa: E402

COLS = ["date", "codigo", "vencimento", "ajuste_anterior", "ajuste_atual", "variacao", "taxa"]


def lin(date, codigo, venc, ajuste=None, taxa=None):
    return [date, codigo, venc, None, ajuste, None, taxa]


def df_incidente():
    return pd.DataFrame(
        [
            # 10/12: pregao completo
            lin("2026-12-10", "DI1", "F27", taxa=14.0),
            lin("2026-12-10", "DOL", "F27", ajuste=5700.0),
            lin("2026-12-10", "BGI", "Z26", ajuste=391.8),
            lin("2026-12-10", "ICF", "Z26", ajuste=334.85),
            # 11/12: so ICF (arquivo parcial gravado)
            lin("2026-12-11", "ICF", "Z26", ajuste=330.35),
            # 16/12: completo de novo
            lin("2026-12-16", "DI1", "F27", taxa=13.9),
            lin("2026-12-16", "DOL", "F27", ajuste=5690.0),
            lin("2026-12-16", "BGI", "Z26", ajuste=393.5),
            lin("2026-12-16", "ICF", "Z26", ajuste=331.55),
        ],
        columns=COLS,
    )


def test_datas_completas_e_parciais():
    df = df_incidente()
    assert cobertura.datas_completas(df) == {"2026-12-10", "2026-12-16"}
    assert cobertura.datas_parciais(df) == {"2026-12-11"}


def test_pregao_sem_ind_ou_sjc_continua_completo():
    """Real: 01/12/2026 nao tem IND nem SJC e e pregao valido. Exigir os nove
    codigos descartaria dia bom."""
    df = pd.DataFrame(
        [
            lin("2026-12-01", "DI1", "F27", taxa=14.1),
            lin("2026-12-01", "DOL", "F27", ajuste=5700.0),
        ],
        columns=COLS,
    )
    assert cobertura.datas_completas(df) == {"2026-12-01"}


def test_dia_so_com_dol_e_parcial():
    df = pd.DataFrame([lin("2026-12-01", "DOL", "F27", ajuste=5700.0)], columns=COLS)
    assert cobertura.datas_parciais(df) == {"2026-12-01"}


def test_pregoes_completos_nao_inventa_linha():
    out = cobertura.pregoes_completos(df_incidente())
    assert sorted(out["date"].unique()) == ["2026-12-10", "2026-12-16"]
    assert len(out) == 8  # 9 linhas menos a do dia parcial
    assert "2026-12-11" not in set(out["date"])


def test_frame_vazio_nao_quebra():
    vazio = pd.DataFrame(columns=COLS)
    assert cobertura.datas_completas(vazio) == set()
    assert cobertura.datas_parciais(vazio) == set()
    assert len(cobertura.pregoes_completos(vazio)) == 0


# ---- build_site: ultimo pregao e series ----------------------------------


@pytest.fixture
def ajustes_tmp(tmp_path, monkeypatch):
    """CSV de ajustes no formato real, com o dia parcial no fim (14/12), que e
    o estado em que o e-mail saiu errado."""
    df = pd.DataFrame(
        df_incidente().values.tolist() + [lin("2026-12-17", "ICF", "Z26", ajuste=336.9)],
        columns=COLS,
    )
    df["contratos"] = None
    df["volume"] = None
    df.to_csv(tmp_path / "2026.csv", index=False)
    monkeypatch.setattr(build_site, "AJUSTES_DIR", str(tmp_path))
    return tmp_path


def test_load_ajustes_ignora_pregao_parcial(ajustes_tmp):
    df = build_site.load_ajustes()
    assert df["date"].max() == "2026-12-16"  # nao 12-17, que so tem ICF
    assert "2026-12-11" not in set(df["date"])


def test_icf_nao_adianta_a_data_dos_demais(ajustes_tmp):
    """Antes: ICF em 17/12 e BGI em 16/12 no mesmo painel."""
    df = build_site.load_ajustes()
    icf = build_site.serie_referencia(df, "ICF")
    bgi = build_site.serie_referencia(df, "BGI")
    assert icf[-1]["date"] == bgi[-1]["date"] == "2026-12-16"


# ---- defasagem em dias uteis ---------------------------------------------


def test_defasagem_du():
    # 15/12/2026 e terca; 17/12 e quinta -> 2 dias uteis
    assert build_site.defasagem_du("2026-12-15", "2026-12-17") == 2
    assert build_site.defasagem_du("2026-12-17", "2026-12-17") == 0
    assert build_site.defasagem_du("2026-12-17", None) == 0
    # sexta -> segunda: 1 dia util, nao 3
    assert build_site.defasagem_du("2026-12-11", "2026-12-14") == 1


# ---- fetch_b3 -------------------------------------------------------------


def test_existing_dates_nao_conta_dia_parcial(tmp_path, monkeypatch):
    df_incidente().to_csv(tmp_path / "2026.csv", index=False)
    monkeypatch.setattr(fetch_b3, "DATA_DIR", str(tmp_path))
    assert fetch_b3.existing_dates() == {"2026-12-10", "2026-12-16"}
    assert fetch_b3.partial_dates() == {"2026-12-11"}


def test_update_range_rebusca_parcial_fora_da_janela(tmp_path, monkeypatch):
    """Janela da rotina diaria = 10 dias. O parcial de 11/12, consultado de
    01/01/2027 em diante, estaria fora dela e ficaria para sempre."""
    df_incidente().to_csv(tmp_path / "2026.csv", index=False)
    monkeypatch.setattr(fetch_b3, "DATA_DIR", str(tmp_path))
    monkeypatch.setattr(fetch_b3, "OPCOES", str(tmp_path / "opcoes.csv"))
    monkeypatch.setattr(fetch_b3, "nova_sessao", lambda: None)
    monkeypatch.setattr(fetch_b3.time, "sleep", lambda s: None)
    pedidos = []

    def fake_fetch_day(day, session=None):
        pedidos.append(day)
        raise fetch_b3.ArquivoIndisponivel("teste")

    monkeypatch.setattr(fetch_b3, "fetch_day", fake_fetch_day)
    fetch_b3.update_range(dt.date(2026, 12, 28), dt.date(2026, 12, 30))
    assert dt.date(2026, 12, 11) in pedidos
    assert dt.date(2026, 12, 10) not in pedidos  # completo: nao rebusca
    assert dt.date(2026, 12, 28) in pedidos


def test_fetch_day_nao_grava_arquivo_parcial():
    """Arquivo da B3 so com ICF: falha (retentavel), nao vira dia 'coletado'."""
    csv = (
        b"Status do Arquivo: Final\n"
        b"RptDt;TckrSymb;ISIN;SgmtNm;MinPric;MaxPric;TradAvrgPric;LastPric;OscnPctg;"
        b"AdjstdQt;AdjstdQtTax;RefPric;TradQty;FinInstrmQty;NtlFinVol\n"
        b"2026-12-11;ICFZ26;X;FUT;0;0;0;0;0;330,35;;0;0;0;0\n"
    )

    class R:
        status_code = 200

        def __init__(self, content=b"", payload=None, ctype="application/json"):
            self.content, self._p = content, payload
            self.headers = {"Content-Type": ctype}

        def raise_for_status(self):
            pass

        def json(self):
            return self._p

    class S:
        def get(self, url, **kw):
            if url.endswith("/requestname"):
                return R(payload={"redirectUrl": "~/download?token=abc"})
            return R(content=csv, ctype="text/csv")

    with pytest.raises(fetch_b3.FalhaFonte, match="parcial"):
        fetch_b3.fetch_day(dt.date(2026, 12, 11), session=S(), retries=1)


# ---- e-mail: celula "Ref." -------------------------------------------------


def test_ref_html_em_dia_nao_tem_selo():
    assert build_email.ref_html({"date": "2026-12-17", "defasagem_du": 0}) == "17/12/2026"
    assert build_email.ref_html({"date": "2026-12-17"}) == "17/12/2026"  # summary antigo


def test_ref_html_atrasado_mostra_dias_uteis():
    """Real: Brent/WTI da EIA em 15/12 com o ultimo pregao da B3 em 17/12."""
    h = build_email.ref_html({"date": "2026-12-15", "defasagem_du": 2})
    assert "15/12/2026" in h and "2 dias úteis atrás" in h
    assert "1 dia útil atrás" in build_email.ref_html({"date": "2026-12-16", "defasagem_du": 1})
