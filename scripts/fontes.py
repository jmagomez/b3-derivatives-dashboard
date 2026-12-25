"""Fonte unica de verdade das fontes de dados monitoradas: rotulo e defasagem tolerada.

Antes, esses limites e nomes eram redefinidos em build_email.py E em docs/index.html
(duas copias que podiam divergir). Agora build_site.py grava `nome` e `limite` em cada
entrada de `summary.json["frescor"]`, e e-mail e dashboard apenas leem.

Chaves: b3, bcb, eia, markets (S&P 500/Nasdaq/Ibovespa) e btc (rastreado a parte
porque negocia fim de semana -- ver README, "Bitcoin: card de resumo vs. grafico").
Limite = dias corridos tolerados antes de acusar atraso.

De onde vem o numero: maior intervalo normal entre dois dados seguidos da fonte, mais
um dia, porque o pregao so e publicado depois das 21h (no relogio UTC, ja e o dia
seguinte). Medido em data/ de 2020 a 2026: B3 e BCB chegam a 5 dias sem dado no
carnaval; a B3, tambem no Natal e no Ano-Novo que emendam. S&P 500 e Nasdaq nunca
passaram de 4. Com limite 4, o painel acusava a B3 de parada na volta de cada feriado.
"""

FONTES = {
    "b3": ("contratos da B3", 6),
    "bcb": ("indicadores do BCB", 6),
    "eia": ("petróleo (EIA)", 12),
    "markets": ("S&P 500/Nasdaq/Ibovespa (Yahoo)", 5),
    "btc": ("Bitcoin (Yahoo)", 4),
}
LIMITE_PADRAO = 7  # fonte desconhecida
