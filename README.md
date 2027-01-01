# Dashboard de Derivativos B3

Dashboard diário dos principais contratos de derivativos e indicadores do mercado brasileiro, atualizado automaticamente às **21h (BRT)** com envio de resumo por e-mail.

**Dashboard:** https://jmagomez.github.io/b3-derivatives-dashboard/

## Conteúdo

| Aba | Conteúdo | Fonte | Histórico |
|---|---|---|---|
| Juros (DI) | Curva DI completa + taxa ~1 ano | B3 Up2Data | ~12 meses* |
| Câmbio | Dólar futuro (DOL) + PTAX | B3 / BCB | 12m* / desde 2020 |
| Ibovespa | Futuro (IND) + à vista (^BVSP) | B3 / Yahoo Finance | 12m* / desde 02/01/2020 |
| Global | Bitcoin, S&P 500, Nasdaq Composite + evolução comparada (base 100) | Yahoo Finance | desde 02/01/2020 |
| Risco & Retorno | Retornos, volatilidade, drawdown, Sharpe vs CDI, correlações, juro real, curva DI em prazos fixos, base do IND | derivado das demais fontes | conforme a fonte |
| Commodities | Boi (BGI), milho (CCM), café (ICF), soja (SJC) — vencimento de referência, ver "Qual vencimento o painel mostra" | B3 | ~12 meses* |
| Cupom cambial | DDI e FRC | B3 | ~12 meses* |
| Petróleo | Brent Dated + WTI Spot, crack spreads (gasolina/diesel/jet fuel vs Brent) | EIA | desde 01/01/2020** |
| Opções | Contratos negociados e volume (DI1/IDI, DOL, IND, agro) | B3 | ~12 meses* |
| Indicadores | CDI, Selic, IPCA, PTAX | BCB (SGS) | desde 01/01/2020 |

\* Limite da B3: em dez/2025 a bolsa descontinuou as páginas antigas de ajustes e passou a oferecer gratuitamente apenas ~12 meses retroativos do arquivo público `TradeInformationConsolidatedFile` (Up2Data). O repositório acumula os dados a cada dia — o histórico de contratos cresce daqui em diante e nunca é apagado. Histórico anterior a isso só via Acervo B3 (PDF) ou provedores pagos.

\*\* Não existe fonte gratuita e automatizável para a curva de futuros de petróleo (ICE Brent ou CME WTI) — as páginas de settlement das bolsas são protegidas por anti-bot e exigem assinatura paga (Bloomberg, Refinitiv, Databento, OilPriceAPI etc.). Por isso a aba Petróleo mostra apenas preços à vista (spot). Os crack spreads usam produtos americanos (gasolina e diesel/heating oil de NY Harbor, jet fuel de US Gulf Coast — EIA) contra o Brent, por falta de um benchmark europeu gratuito equivalente.

## Fontes de dados

- **B3 Up2Data público**: `arquivos.b3.com.br/api/download/requestname?fileName=TradeInformationConsolidatedFile&date=YYYY-MM-DD` — ajustes, taxas do DI, volume e negócios de futuros e opções.
- **BCB SGS**: `api.bcb.gov.br` — CDI (12), Selic (11), PTAX (1), IPCA (433), desde 2020.
  A série **7 (Ibovespa à vista) foi descontinuada**: responde HTTP 200 com corpo vazio para qualquer intervalo, inclusive 2020. Nunca gerou dados e o gráfico correspondente nunca renderizou — foi substituída por `^BVSP` no Yahoo.
- **Yahoo Finance** (via `yfinance`): `^GSPC` (S&P 500), `^IXIC` (Nasdaq Composite), `BTC-USD` (Bitcoin) e `^BVSP` (Ibovespa à vista), desde 02/01/2020.
  Não há alternativa gratuita e estável para S&P 500 e Nasdaq Composite com histórico diário longo: os índices são licenciados e a redistribuição é paga; o Stooq bloqueia acesso programático; o FRED publica os dois, mas o S&P só nos últimos ~10 anos, e costuma não responder ao runner do GitHub.
  Quando o Yahoo deixa um pregão em branco, `scripts/fechamento_oficial.py` completa com a B3 (Ibovespa) e o FRED (S&P 500 e Nasdaq).
  **Somente fechamentos consolidados são gravados** — a barra da sessão em curso, que o Yahoo devolve com valor intradiário, é descartada. O corte é **por ativo**, não uma data única, porque cada mercado fecha num horário diferente: NY às 20:00/21:00 UTC, B3 às 21:00 UTC e a barra diária do bitcoin só à meia-noite UTC. Com o agendamento às 00:00 UTC as quatro séries do pregão anterior já estão fechadas, mas a regra por ativo mantém a coleta correta mesmo se o horário mudar.
- **EIA (U.S. Energy Information Administration)**: `api.eia.gov/v2/petroleum/pri/spt` — Brent Dated (RBRTE), WTI Spot (RWTC) e produtos (gasolina, diesel/heating oil, jet fuel), desde 2020. Requer uma chave de API gratuita.

## Configuração (uma única vez)

1. **Backfill**: aba *Actions* → *Backfill historico (desde 2020)* → *Run workflow* (datas anteriores à cobertura da B3 são puladas automaticamente; indicadores BCB, EIA e Yahoo voltam até 2020).
2. **GitHub Pages**: já ativado (*Settings* → *Pages* → *Source*: GitHub Actions; quem publica é o `deploy.yml`).
3. **E-mail diário** (Gmail):
   - Crie uma [senha de app do Google](https://myaccount.google.com/apppasswords) (requer verificação em 2 etapas);
   - *Settings* → *Secrets and variables* → *Actions* → *New repository secret*:
     - `MAIL_USERNAME` = seu Gmail
     - `MAIL_PASSWORD_B3` = a senha de app.
   - Sem os secrets, o workflow roda normalmente e apenas pula o envio.
4. **Dados de petróleo (EIA)**:
   - Registre uma chave gratuita em [eia.gov/opendata/register](https://www.eia.gov/opendata/register.php) (só pede nome e e-mail; confirme o link de verificação enviado por e-mail);
   - *Settings* → *Secrets and variables* → *Actions* → *New repository secret*: `EIA_API_KEY` = a chave recebida.
   - Sem o secret, a aba Petróleo fica vazia e o resto do dashboard continua normal.
5. **Índices globais e bitcoin**: não precisam de chave. Na primeira execução `fetch_markets.py` baixa o histórico completo desde 02/01/2020 automaticamente.

## Funcionamento

- `daily.yml`: todo dia às 00:00 UTC (21h BRT do dia anterior) — busca o pregão (janela de recuperação de 10 dias; se o arquivo do dia ainda não estiver publicado, entra no dia seguinte), atualiza `data/`, regenera `docs/data/` e envia o e-mail. Pregões gravados de forma parcial (ver abaixo) também são rebuscados, em qualquer data.
- `backfill.yml`: preenche intervalos de datas (acionamento manual).

### Sobre o horário

`00:00 UTC` equivale a **21h BRT do dia anterior** — é o primeiro instante em que todas as fontes daquele pregão estão fechadas ao mesmo tempo:

| Fonte | Fechamento | Situação às 00:00 UTC |
|---|---|---|
| B3 (contratos, ^BVSP) | 18h BRT = 21:00 UTC | fechado há 3h |
| NY (S&P 500, Nasdaq) | 20:00 UTC (verão) / 21:00 UTC (inverno) | fechado |
| BTC-USD | barra diária fecha 00:00 UTC | acabou de fechar |

Rodar antes disso (por exemplo às 23:00 UTC) pegaria os índices já fechados mas a barra do bitcoin ainda aberta. A contrapartida é que a B3 publica o `TradeInformationConsolidatedFile` com atraso variável: se o arquivo ainda não estiver disponível, a janela de recuperação de 10 dias o pega na execução seguinte. Por isso o campo `frescor` e o aviso de defasagem importam — eles distinguem "atraso normal de publicação" de "coleta quebrada".

### Pregão parcial da B3

Um pregão só é considerado **completo** quando o arquivo da B3 traz DI1 e DOL (`scripts/cobertura.py`). Em 12/2026 sete datas foram gravadas só com ICF (café): como o coletor tratava "tem alguma linha" como "dia coletado", elas nunca eram rebuscadas, e o último pregão passava a ser o dia parcial — o e-mail anunciava o fechamento de 14/12 com boi, milho e soja ainda em 10/12. Agora:

- arquivo sem DI1/DOL **não é gravado** e o dia segue pendente;
- datas parciais já gravadas são rebuscadas a cada execução do `daily.yml`, mesmo fora da janela de 10 dias;
- enquanto não curadas, ficam fora de séries, cards, curva DI, título do e-mail e gate de publicação (aviso no log de `build_site`);
- cada cotação do e-mail mostra a própria data de referência e, se estiver atrás do último pregão da B3, o atraso em dias úteis (caso normal do Brent/WTI da EIA, que publica com alguns dias de defasagem).

Não se exige os nove contratos: há pregões reais sem IND ou SJC (contrato sem ajuste publicado naquele dia).

### Qual vencimento o painel mostra

Um futuro tem uma dezena de vencimentos em aberto, e exibir "o primeiro" não é neutro: em 17/12/2026 o milho aparecia em F27, com 4.011 contratos negociados, enquanto a liquidez já estava em H27, com 10.601; boi gordo e café apareciam no vencimento de dezembro, que não negociava — o ajuste repetia o do dia anterior e o painel publicava "+0,00%" com a data do último pregão. Data certa, preço de outro dia.

A regra atual (`scripts/build_site.py:serie_referencia`) tem três partes:

1. **fora o vencimento do mês corrente** — é a convenção dos índices de commodity (GSCI, BCOM): sai-se do contrato antes do mês de entrega, onde a liquidez evapora e o preço passa a refletir logística de entrega física;
2. **entre os que sobram, o mais negociado na média das últimas 10 sessões** (o arquivo da B3 traz contratos negociados, não posição em aberto) — e não o do dia: em contrato fino o giro de dois vencimentos troca de lugar quase todo pregão, e medir o dia faria a soja trocar de contrato 32 vezes por ano em vez de 7;
3. **margem de 20%** para o candidato tomar o lugar do que está em tela.

O código do vencimento aparece ao lado do preço, e o pregão da rolagem vem marcado no card e no e-mail. A média amortece o ruído, não imuniza: um único dia com giro várias vezes maior ainda é capaz de virar a janela.

**A variação d/d nunca atravessa uma rolagem.** No dia em que o vencimento muda, o fechamento de hoje é comparado com o fechamento **do mesmo vencimento** no pregão anterior. A diferença entre dois vencimentos é spread — carrego, base, sazonalidade agrícola —, não retorno de ninguém. Sem contrapartida no pregão anterior (contrato recém-listado), a variação sai vazia, nunca zero. Na regra antiga, o Ibovespa futuro de 17/12/2026 foi publicado com **+2,91%** porque a série saltou de Z26 para G27; o contrato subiu **0,88%**.

### Quando o painel avisa que está velho

O bloco `frescor` do `summary.json` traz a defasagem de cada fonte **calculada quando o JSON é gerado** — e ela congela junto com o bundle se a publicação travar. Entre 07/11 e 18/12/2026 o site no ar serviu o fechamento de 06/11 enquanto o repositório já tinha o de 17/12, e o painel continuou afirmando "contratos da B3: 1 dia". A causa: o commit diário é feito pelo robô com o `GITHUB_TOKEN`, e push com esse token não dispara workflow nenhum — o deploy do Pages nunca era acionado pelos dados.

Hoje o `deploy.yml` escuta a **conclusão** do pipeline diário, confere ao final que o `summary.json` publicado é o que aquele build empacotou, e o front recalcula as idades contra o relógio de quem lê. O aviso distingue duas causas que levam a lugares diferentes: **fonte parada** (problema na origem ou na coleta) e **página não republicada** (pipeline em dia, entrega travada).

Por fora, o vigia faz todo dia, às 9h47 (`vigia.yml`) e sempre que um deploy termina (`vigia-apos-deploy.yml`), a mesma pergunta para todos os painéis da conta: o que está no ar é o que está no repositório, e o dado está em dia? Se a resposta for não, a execução falha e o GitHub manda o e-mail de aviso.

### Bitcoin: card de resumo vs. gráfico

O bitcoin negocia 7 dias por semana; B3, BCB, EIA e os índices do Yahoo (S&P 500, Nasdaq, Ibovespa à vista) só em dia útil. Isso cria duas necessidades diferentes:

- **Gráfico da aba Global**: mantém sábado e domingo de propósito — é dado real, e descartá-lo jogaria fora informação (ver `test_btc_tem_fim_de_semana_e_indices_nao` em `tests/test_markets.py`).
- **Card de resumo**: fica ao lado de indicadores que só têm ponto em dia de pregão, então precisa da mesma referência de data. Sem tratamento, no fim de semana o card pegaria o último ponto da série (sábado ou domingo) — uma data que nenhum outro indicador do dashboard tem, e diferente do que a maioria mostra (o último pregão, sexta-feira). `card()` em `scripts/build_site.py` filtra para o último **dia útil** (`ultimo_dia_util()`) antes de pegar o mais recente, então o card do bitcoin sempre mostra "o último dia útil antes do sábado" quando é fim de semana — a mesma data que B3/S&P 500/Nasdaq/Ibovespa já mostram.

O mesmo vale para **feriado só da B3** (24 e 31/12, Consciência Negra, Corpus Christi: 23 dias entre 2024 e 2026). Nova York fecha normalmente, mas nenhum card passa do último pregão da B3 (`card(ate=...)`); o fechamento mais novo aparece no gráfico da aba Global e serve de base para a variação do pregão seguinte. Sem essa trava, o deploy de 25/12/2026 foi barrado: o S&P de 24/12 estava num painel cujo pregão era 23/12.

### Aba "Risco & Retorno"

Calculada em `scripts/analytics.py` (funções puras, testadas em `tests/test_analytics.py` com dados reais do repositório conferidos por aritmética direta) e gravada em `docs/data/analytics.json` a cada execução de `build_site.py`. O front só apresenta — nenhum número é calculado no navegador.

Conteúdo: retornos 1M/3M/6M/12M/no ano (Ibovespa, S&P 500, Nasdaq, Bitcoin e dólar, em R$ e em US$ pela PTAX), volatilidade anualizada, drawdown máximo e atual, Sharpe ex-post contra o CDI (só ativos em R$), excesso sobre o CDI, correlações (63 e 252 pregões), juro real ex-post em 12 meses, curva DI em prazos fixos (1/2/3/5/10a) com inclinação vs 12 meses atrás e base do IND sobre o Ibovespa à vista. A metodologia completa e seus limites estão no rodapé da própria aba.

Convenções que importam para quem audita:

- **Sem preenchimento.** Onde a história não cobre a janela, o campo é `n/d` — nunca extrapolado nem interpolado.
- **Data de referência única** = último pregão da B3 (`as_of`). Cada ativo usa a sua última cotação até essa data e mostra a data própria quando difere (o bitcoin costuma estar 1 dia útil atrás).
- **PTAX não é síncrona com NY**: a conversão cambial é aproximada. Retorno em R$ de ativo em US$ é sem hedge.
- **Falha isolada.** Se `analytics.build` levantar exceção, a atualização diária segue; `summary.json` traz `analytics_status: {ok, erro}`, o `analytics.json` anterior é **removido** (para não exibir número velho como atual) e a aba mostra o erro.
- **Selo de defasagem nos cards**: quando a data de um card é anterior ao último pregão da B3, o card mostra "⏱ N d.ú. de defasagem" (dias úteis seg–sex, sem feriados).

## Observações

- Taxas do DI vêm diretamente do campo `AdjstdQtTax` da B3 (quando ausente, são implícitas do PU com dias úteis aproximados).
- Crack spread = preço do produto (US$/gal) × 42 − Brent Dated (US$/bbl).
- `scripts/fetch_options.py` foi removido: era um coletor legado do antigo Sistema Pregão da BM&FBOVESPA (`www2.bmf.com.br`), fonte descontinuada e sem uso desde a migração para o arquivo público Up2Data da B3. Além de morto, escrevia em `data/opcoes.csv` com um esquema de colunas diferente do que `fetch_b3.py`/`build_site.py` esperam (`contratos_abertos` vs. `contratos_negociados`) — se alguém o rodasse por engano, corromperia silenciosamente os dados da aba Opções. Os dados de opções atuais vêm de `fetch_b3.py` (agregados do próprio arquivo Up2Data).
- **FRC é cotado em taxa (% a.a.), não em PU.** O arquivo da B3 traz `AdjstdQt` vazio e o valor em `AdjstdQtTax` para esse contrato; a série era montada a partir do PU e por isso saía vazia, apesar dos 11.841 registros já coletados.
- **Detecção de defasagem**: `summary.json` traz um bloco `frescor` com a data mais recente e o atraso em dias de cada fonte (B3, BCB, EIA, Yahoo, Bitcoin). O dashboard e o e-mail exibem um aviso quando alguma fonte passa do limite tolerado. Sem isso uma quebra na coleta passa batida — o dashboard continua publicando o último fechamento bom como se fosse o de hoje. O bitcoin é rastreado à parte dos outros ativos do Yahoo (`btc`, separado de `markets`): como ele negocia fim de semana e os demais (S&P 500, Nasdaq, Ibovespa à vista) não, usar só o S&P 500 como termômetro de frescor nunca acusaria um atraso específico do bitcoin — ver "Bitcoin: card de resumo vs. gráfico" acima.
- **Ausência de arquivo ≠ falha de coleta.** A B3 às vezes responde HTTP 200 com uma página HTML (bloqueio/limite de taxa) em vez do CSV. Antes os dois casos eram tratados igual e o dia entrava na conta de "sem pregão", criando buracos silenciosos no histórico. Agora `fetch_b3` valida a assinatura do arquivo e separa `ArquivoIndisponivel` (definitivo) de `FalhaFonte` (retentável, reportado).
- S&P 500 (^GSPC) e Nasdaq (^IXIC) são índices de **preço**, sem dividendos. O **Ibovespa é de retorno total** (metodologia da B3) e já inclui proventos: compará-los lado a lado favorece o Ibovespa na medida do dividend yield americano. Bitcoin negocia 7 dias por semana e os índices só em dias de pregão — as séries têm contagens de pontos diferentes de propósito.
- Uso informativo. Não constitui recomendação de investimento.
