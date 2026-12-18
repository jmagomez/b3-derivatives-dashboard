"""Quando um pregao da B3 pode ser considerado COMPLETO nos dados coletados.

POR QUE ESTE MODULO EXISTE

Em 12/2026 o painel e o e-mail passaram a exibir commodities (boi, milho, soja)
com data de referencia varios dias atras do "fechamento" do titulo. A causa estava
em data/ajustes/2026.csv: sete pregoes (03/11, 10/11, 11/11, 12/11, 11/12, 14/12
e 15/12) tinham SO linhas de ICF (cafe) -- nenhuma de DI1, DOL, IND, DDI, FRC,
BGI, CCM ou SJC. Tres defeitos se encadeavam:

  1. fetch_b3.existing_dates() tratava "tem alguma linha na data" como "data
     coletada" e nunca mais rebuscava o dia (o arquivo da B3 de 11/12 existe e
     esta disponivel hoje; o que ficou gravado foi o parcial).
  2. build_site usava df["date"].max() como ultimo pregao. Em 14/12 isso apontava
     para o dia parcial, e o titulo dizia "fechamento 14/12" com DI, dolar e
     agricolas ainda em 10/12.
  3. update.py usava o mesmo max() para o gate de publicacao.

Aqui mora a definicao unica de "pregao completo". fetch_b3 (o que rebuscar),
build_site (o que publicar) e update (o gate) leem daqui.

POR QUE SO DI1 E DOL

O criterio nao pode exigir os nove codigos: nos dados reais ha pregoes legitimos
sem IND (16/11 e 27/11) ou sem IND e SJC (17 a 19/11, 01 e 02/12) -- contrato sem ajuste publicado
naquele dia, nao falha de coleta. Exigir todos descartaria dia bom. DI1 e DOL sao
os contratos mais liquidos da bolsa e tem ajuste em todo pregao; se faltam, o
arquivo veio truncado. Se um dia a B3 publicar um pregao sem eles, o dia fica de
fora do dashboard em vez de entrar com a metade dos numeros -- falha segura.
"""

import pandas as pd

# Codigos que TODO pregao completo tem. Ver "POR QUE SO DI1 E DOL" acima.
NUCLEO = frozenset({"DI1", "DOL"})


def _codigos_por_data(df: pd.DataFrame) -> dict:
    if df is None or len(df) == 0:
        return {}
    return df.groupby("date")["codigo"].agg(set).to_dict()


def datas_completas(df: pd.DataFrame) -> set:
    """Datas (ISO) em que o nucleo esta presente."""
    return {d for d, cods in _codigos_por_data(df).items() if NUCLEO <= cods}


def datas_parciais(df: pd.DataFrame) -> set:
    """Datas (ISO) com alguma linha mas sem o nucleo: coleta truncada."""
    return {d for d, cods in _codigos_por_data(df).items() if not NUCLEO <= cods}


def pregoes_completos(df: pd.DataFrame) -> pd.DataFrame:
    """So as linhas de pregoes completos. Nao interpola nem preenche nada."""
    if df is None or len(df) == 0:
        return df
    return df[df["date"].isin(datas_completas(df))].copy()
