# CLAUDE.md — guia operacional do repositório

Dashboard diário de derivativos B3 + mercados globais (GitHub Pages). Contexto, fontes e
justificativas de projeto: **README.md** (não repetir aqui). Este arquivo só traz o que um
agente/dev precisa para mexer sem quebrar nada.

## Fluxo (uma linha por etapa)
`daily.yml` → `scripts/update.py`: `fetch_b3` → `fetch_bcb` → `fetch_eia` → `fetch_markets`
(grava `data/`) → **gate** `publicacao.decidir()` (sobre o último pregão **completo**, ver invariante 10) → `build_site` (grava `docs/data/*.json`,
inclui `analytics.json` via `analytics.py`) → `build_email` → workflow commita `data/` + `docs/`
e envia o e-mail só se `novo=true`. O front (`web/`, React+Vite) só lê os JSONs.
`backfill.yml` é manual (histórico).

**A cadeia não termina no commit.** `deploy.yml` escuta o `workflow_run` do `daily.yml`,
reconstrói o bundle, copia `docs/data/` para dentro dele e publica no Pages; o último passo
confere que o `summary.json` servido pelo site é o que aquele build empacotou. Sem esse elo o
pipeline fica verde e o site, velho — foi o que houve por 41 dias (ver armadilhas).

## Invariantes (não negociáveis)
1. **Só fechamentos consolidados.** Nunca gravar/publicar barra intradiária. A publicação espera
   a barra do BTC do último pregão da B3 (`scripts/publicacao.py`); sem ela, `data/` é gravado e
   `docs/`/e-mail ficam como estavam.
2. **Não inventar número.** Sem histórico → `None`/`n/d`. Nada de preencher, extrapolar ou assumir
   CDI/taxa zero. Datas sem cotação são descartadas, não interpoladas.
3. **Cálculo no Python, apresentação no front.** Métricas financeiras vivem em `analytics.py`
   (puras, testadas); o HTML não calcula retorno/risco.
4. **Uma definição por coisa.** Fontes monitoradas e limites de defasagem: só `scripts/fontes.py`.
   Unidade da variação diária (taxa→bps, preço→%): só `scripts/unidades.py`. Nos dois casos
   `build_site` grava o resultado no `summary.json` (`frescor`, `var_unit`) e e-mail e dashboard
   **leem** — nenhum dos dois conhece código de contrato. Não recriar dicionários nem listas de
   códigos: a regra da unidade já esteve em 3 arquivos e os 3 divergiram.
5. **Falha isolada.** Erro em `analytics` não derruba a atualização (`analytics_status` no summary).
6. BTC negocia 7 dias; cards e métricas usam só dia útil. O gráfico da aba Global mantém fim de
   semana de propósito. **Nenhum card passa do último pregão da B3** (`card(ate=...)`, a mesma
   âncora do `as_of` de `analytics`): em feriado só da B3, o fechamento de NY fica no gráfico.
   `dashboard.schema.ts` cobra isso no deploy; não afrouxe lá, corrija no Python.

## Frontend (`web/`) — React + Vite + TypeScript

Substitui o `docs/index.html` monolítico. **Só a apresentação muda**: a coleta, a validação e o
cálculo continuam no pipeline Python, que é a parte auditada.

- **Vite, não Next.js.** O destino é Pages (estático) e não há fetch em runtime — o pipeline
  commita os JSON prontos. RSC/ISR/Server Actions exigem servidor Node; com `output: 'export'`
  desligam. O ganho seria zero e o custo (build mais lento, `basePath`+`assetPrefix`) real.
- **Recharts, não Chart.js.** `<canvas>` é opaco para leitor de tela; dar a11y a ele exige montar
  tabela equivalente à mão em cada gráfico. Recharts é SVG: cada nó aceita `aria-*` e foco.
- **`base` do Vite.** O site vive num subdiretório. Sem `base: '/b3-derivatives-dashboard/'` os
  assets são pedidos na raiz do domínio e a página sobe em branco.
- **Origem do Pages mudou** de "branch main /docs" para "GitHub Actions" (`deploy.yml`). Bundle com
  hash no nome não pode ser commitado — encheria o histórico a cada build.
- **Dados em dev**: o Vite faz proxy de `/data/*` para `../docs/data/`, então o app roda contra o
  dado real sem o pipeline. Em produção o `deploy.yml` copia `docs/data/` para `dist/data/` — o
  caminho relativo é o mesmo nos dois ambientes.

### Invariantes do front
7. **A UI não decide unidade nem calcula indicador.** Lê `variation` + `var_unit` e formata. Se
   precisar de um número novo, ele nasce no Python.
8. **Paridade de formatação Python↔TS.** `scripts/unidades.py:formata()` e
   `web/src/lib/variation.ts:formataVariacao()` produzem a MESMA string para o mesmo par
   (valor, unidade) — o número aparece no e-mail (Python) e no dashboard (TS). Há teste de
   paridade; foi ele que pegou o separador de milhar divergindo (`+1234,5` vs `+1.234,5`).
9. **O contrato é validado na fronteira** (Zod, `src/services/schemas/`). Payload fora do contrato
   falha explícito e localizado, em vez de virar `undefined` num gráfico vazio.

### Cobertura do pregão (B3)
10. **Pregão completo = tem DI1 e DOL** (`scripts/cobertura.py:NUCLEO`, única definição).
    Dia só com parte dos contratos nunca é "último pregão", nunca entra em série/card/curva e
    nunca conta como "já coletado". Incidente de 12/2026: sete datas (03, 10, 11 e 12/11; 11, 14 e
    15/12) ficaram só com linhas de ICF; `existing_dates()` achava que estavam coletadas, o título
    do e-mail dizia "fechamento 14/12" e boi, milho e soja apareciam em 10/12. Por isso:
    - `fetch_b3.fetch_day` **não grava** arquivo sem o núcleo (`FalhaFonte`, retentável);
    - `fetch_b3.update_range` rebusca todo pregão parcial já gravado, **mesmo fora da janela**
      de 10 dias — o buraco se cura sozinho na próxima rodada, sem backfill manual;
    - `build_site.load_ajustes` descarta o parcial (aviso em stderr) até a cura;
    - não exigir os nove códigos: IND e SJC faltam em pregões legítimos (16–19/11, 27/11, 01–02/12).
    Cada item do `summary.json` traz `defasagem_du` (dias úteis até o último pregão da B3); o
    e-mail lê e marca a linha em vermelho. Dado de fonte mais lenta (EIA) aparece com a **própria**
    data e o atraso explícito, nunca com a data do título.
11. **O vencimento exibido é o de referência, e a variação não atravessa rolagem.**
    `build_site.serie_referencia` escolhe, a cada pregão, o vencimento mais negociado na
    **média das últimas `JANELA_LIQUIDEZ` sessões** (`contratos` é quantidade negociada, não posição em aberto), excluindo o que vence no mês
    corrente, e só troca quando o candidato supera o atual por `MARGEM_ROLAGEM`. No dia da
    troca, `variacao_no_mesmo_venc` compara o contrato de hoje com o fechamento **dele** no
    pregão anterior (o DI em **taxa**, via `row_rate`; o `ajuste_atual` dele é PU): a diferença entre dois vencimentos é spread, não retorno. Sem
    contrapartida, a variação é `None` — nunca zero.

## Workflows

| arquivo | o que faz | quando roda | escreve no repo |
|---|---|---|---|
| `ci.yml` | `ruff check`, `ruff format --check`, `pytest` | push e pull request | não (`contents: read`) |
| `ci-painel.yml` | as travas de `web/` do deploy, antes do merge, mais `web/scripts/confere-largura.js`: navegador em 360px e 768px em todas as abas | pull request que toque `web/**` | não (`contents: read`) |
| `deploy.yml` | typecheck, lint, prettier, testes, build, publicação no Pages e conferência do que ficou no ar | **conclusão** do `daily.yml` ou do `backfill.yml`; push na `main` que toque `web/**` ou ele mesmo; ou manual | não (publica no Pages) |
| `daily.yml` | `scripts/update.py`, commit de `data/` e `docs/`, e-mail | `0 0 * * *` (21h BRT) e retentativas `0 3,6,9,12 * * *`; ou manual | **sim** |
| `backfill.yml` | histórico desde 2020 | só `workflow_dispatch` | **sim** |
| `vigia.yml` | `scripts/vigia.py`: compara o site no ar com o repositório, em **todos** os painéis da conta, e a idade do dado de cada um | `47 12 * * *` (9h47 BRT); ou manual | não (`contents: read`) |
| `vigia-apos-deploy.yml` | o mesmo `scripts/vigia.py` | **conclusão** do `deploy.yml` | não (`contents: read`) |

O `vigia.yml` mora aqui, e não no `convencoes-claude`, porque o GitHub desliga agendamento
de repositório público parado há 60 dias, e este recebe commit todo dia. Ficou vermelho?
O resumo da execução diz qual painel e por quê. Painel novo na conta: acrescente a `ALVOS`.

Ele também cobra o **e-mail diário do Mag 7** (`rotina_do_mag7`): a rotina roda no agente, sem
workflow que falhe quando ela não roda. Se ela falta, o `rotina-reserva.yml` de lá manda uma edição
automática até o fim da tarde. Depois das 20h de Brasília de um dia útil, a trava
`history/email_log.json` tem de ter a data do dia; na prática, quem acusa a falta é a execução da
manhã seguinte. Mudaram os horários? Mude `ROTINA_MAG7_ATE`.

**Repositório privado não entra em `ALVOS`**: este arquivo e o log do workflow são públicos.
Ele roda este mesmo `scripts/vigia.py` dentro de si (`--local vigia.json`), o que dispensa
token de acesso. Mudar o formato do `vigia.json` ou a opção `--local` quebra o vigia deles.

**O agendador do GitHub descarta execuções, não só atrasa.** De 04 a 24/12/2026 o `daily.yml`
rodou 50 vezes onde o cron pedia cerca de 100, com atraso de até 9 horas. Um horário por dia não
garante nada: por isso o vigia também roda no fim do deploy, e o `vigia.json` do benchmarking
confere se ele rodou nos últimos dias (`vigia_de`). Os nomes dos dois workflows têm de começar
com "Vigia dos paineis": é por ele que a conferência os encontra.

Os quatro horários extras do `daily.yml` não são redundância: a publicação espera o
fechamento consolidado do bitcoin, e o run das 21h grava `data/` e adia `docs/` + e-mail
quando a barra ainda não está no Yahoo. O e-mail sai uma vez por pregão
(`steps.upd.outputs.novo`), não uma vez por execução.

O pregão é marcado como publicado no commit, **antes** do envio. O envio tem duas tentativas,
com 60 s entre elas, porque um 4.x.x do Gmail é transitório; se a segunda também falhar, o job
fica vermelho. Os horários seguintes do cron não reenviam: rode o `daily.yml` à mão (*Run workflow*), que envia o e-mail do
último pregão publicado mesmo com `novo=false`. Foi assim que o e-mail de 22/12/2026 se perdeu:
a `action-send-mail` v24 não completa mais o remetente e recusa `from` sem `<endereço>`, o que
a v6 fazia sozinha. `tests/test_remetente_email.py` barra a volta desse formato.

`daily.yml` e `backfill.yml` dividem o `concurrency: atualizacao-dados`. Dois jobs
commitando em `data/` ao mesmo tempo é a forma mais rápida de perder histórico.

## Armadilhas (todas já custaram tempo)

- **Push feito com o `GITHUB_TOKEN` não dispara workflow nenhum.** É regra do GitHub, contra
  recursão. O `deploy.yml` escutava `push: paths: docs/data/**`, e o commit diário vem do robô:
  o gatilho **nunca** disparava, e o Pages só era republicado quando um humano empurrava código.
  Entre 07/11 e 18/12/2026 ninguém empurrou, e o painel no ar passou 41 dias servindo o
  fechamento de 06/11 — com o repositório já em 17/12. Para encadear workflow aqui, `workflow_run`,
  que observa a conclusão e não o push.
- **`github.event.workflow_run.head_sha` é o commit de ONDE o pipeline partiu**, não o que ele
  empurrou. Checkout dele no deploy publicaria os dados de ontem. O `deploy.yml` faz checkout sem
  `ref`, isto é, do HEAD do default branch.
- **Carimbo de frescor envelhece junto com a página que deveria denunciar.** `frescor[].dias` é
  calculado em `build_site.py` e congela no bundle: durante os 41 dias o painel exibia "contratos
  da B3: 1 dia". O front recalcula a idade no navegador (`web/src/lib/frescor.ts`) e separa os dois
  diagnósticos — fonte parada (problema na origem) e publicação travada (problema na entrega).
- **Primeiro vencimento não é o vencimento de referência.** Em 17/12/2026 o milho aparecia em F27,
  com 4.011 contratos negociados, enquanto a liquidez estava em H27, com 10.601; boi gordo e café
  apareciam no vencimento de dezembro, que não negociava — ajuste repetido do dia anterior, e o
  painel publicando "+0,00%" com a data do último pregão.
- **Liquidez do dia oscila demais para decidir rolagem.** Medir pelo pregão fazia a soja trocar de
  contrato 32 vezes por ano; pela média de 10 pregões, 7. A média amortece o pico, não imuniza:
  um dia com giro várias vezes maior ainda vira a janela.
- **Comparar fechamentos de vencimentos diferentes publica spread como retorno.** O Ibovespa
  futuro de 17/12/2026 saiu com **+2,91%** porque a série saltou de Z26 para G27; o contrato subiu
  **0,88%**.
- **Piso de dependência velho não protege: só faz o arquivo mentir.** Todas as linhas de
  `requirements.txt` usam `>=` sem teto, então cada execução diária instala a versão mais nova do
  PyPI. O arquivo declarava `pandas>=2.0` e `numpy>=1.24` enquanto a produção rodava pandas 3.x e
  numpy 2.5.x — e oito PRs do Dependabot ficaram abertos desde julho dizendo exatamente isso. Os
  pisos agora acompanham o que a CI instala (run 19/12 verde com pandas 3.1.x). Exceções
  deliberadas, cada uma com a razão escrita no próprio arquivo: `ruff` fica **pinado**, porque
  regra nova reprova commit alheio; `yfinance` tem teto por versão menor (`<1.10`), porque
  segue um endpoint sem contrato e cada subida pede medição.
- **O teto do `yfinance` sobe com medição.** Era `<0.3` e passou a `>=1.9.0,<1.10` em 23/12/2026.
  O que foi medido: os 3.488 fechamentos de S&P 500 e Ibovespa em comum com o
  `ibov-spx-pe-dashboard` (que coleta com a 1.9.0) são iguais aos gravados aqui com a 0.2.x, e a
  mesma resposta simulada do Yahoo sai com as mesmas colunas, índice e valores nas duas versões.
  Nasdaq e bitcoin não entraram na comparação de valores, mas usam a mesma chamada. Diferença
  encontrada: `regularMarketTime` vem como inteiro na 0.2 e como `Timestamp` na 1.x.
- **Vazio não apaga fechamento gravado.** `fetch_markets.mescla` junta por célula. Antes a linha
  inteira da data era trocada, e um ticker que falhasse zerava os próprios valores na janela
  rebuscada: em 22/10/2026 sumiram oito pregões do S&P 500 (recompostos depois).
- **Barra do último pregão nula no Yahoo.** `fetch_markets.completa_ponta` usa o último negócio
  informado pelo próprio Yahoo, e só depois do fechamento (`barra_fechada`). Não vale para o
  bitcoin, que negocia 24/7. Se o pregão seguinte já abriu, `fechamento_oficial.completa_buracos`
  busca na B3 (Ibovespa) e no FRED (S&P 500 e Nasdaq). A fonte só preenche vazio, e só se bater
  com dois pregões já gravados. O FRED costuma não responder ao runner; aí o vazio fica até o
  Yahoo repor, o que levou de horas a quatro dias em 28/08 e 15/12/2026.
- **Feriado só da B3 derrubava o deploy.** Em 25/12/2026 dois deploys seguidos falharam em "Valida o
  contrato de dados": S&P, Nasdaq e bitcoin tinham 24/12, e o último pregão era 23/12. A docstring
  chamava o caso de "raro e aceito", mas são cerca de oito dias por ano, e só o deploy o testava.
  Agora `tests/test_build_site_analytics.py` cobra a mesma regra na CI.
- **Limite de defasagem menor que o feriado gera alarme falso.** A B3 fica até 5 dias sem pregão
  (carnaval, Natal emendado). A conta está em `scripts/fontes.py`.
- **Rodar o `deploy.yml` à mão não regrava dados.** Ele publica o `docs/data/` que já está na `main`.
  Depois de corrigir `build_site.py`, o deploy segue vermelho até os JSON serem refeitos: espere o
  `daily.yml` ou rode o `backfill.yml` com a data inicial de poucos dias atrás (não envia e-mail).
- **O vigia conta o atraso do primeiro commit não publicado**, não do último. Contando do último, o
  commit do robô a cada poucas horas zerava a carência e escondia deploy que vinha falhando.
- **Unir duas curvas exige reordenar.** Ate 27/12/2026 o grafico da curva de DI juntava a de hoje
  com a de um ano atras na ordem de chegada: os contratos ja vencidos (F26 a Z26) iam para depois
  de F41, e a linha antiga saia em pedacos. `web/src/lib/curva.ts` ordena pela data do vencimento e
  o eixo e proporcional ao prazo. Nenhum teste via isso: todos contavam linhas, nenhum a ordem.
- **Eixo de grafico: `web/src/lib/eixo.ts`.** Marcas redondas e, em serie longa, mm/aaaa. A nota do
  grafico diz "vencimento de maior liquidez" porque e o que a invariante 11 publica.
- **`raw.githubusercontent.com` serve conteúdo velho por minutos.** A conferência pós-deploy compara
  contra o carimbo que o próprio job de build emitiu (job output), não contra o raw.

## Comandos
- Testes (pipeline): `pip install -r requirements.txt -r requirements-dev.txt && pytest`.
- Dívida de versão do `yfinance`: `python scripts/diagnostico_yfinance.py` (não altera nada;
  imprime assinatura e, se houver rede, a forma do retorno).
- Front: `cd web && npm ci && npm run dev` (5173). `npm run typecheck && npm run lint &&
  npm run format:check && npm run test` antes de qualquer push — são os mesmos gates do
  `deploy.yml`, e todos bloqueantes.
- Rodar o pipeline local: `cd scripts && python update.py` (rede; Yahoo pode bloquear).
- Testes usam fixtures **reais** em `tests/fixtures/`; conferem contra aritmética direta, não
  contra a própria implementação. Ao mudar métrica, adicione caso calculável à mão.

## Convenções
- Código/comentários em português sem acentos (padrão existente); textos da UI com acentos.
- `data/` é histórico acumulado e nunca é apagado. Não editar `data/`/`docs/data/` à mão.
- Mexer em `.github/workflows/` exige permissão de workflow (integração do GitHub app não tem).
- Verificar sempre o conteúdo publicado após push (já houve erro de digitação em tooltip).

## Convenções comuns a todos os pipelines

@CONVENCOES-COMUNS.md

Esse arquivo é uma cópia sincronizada de
https://github.com/jmagomez/convencoes-claude. Não edite a cópia daqui: a
próxima sincronização a sobrescreve sem avisar. Mude a fonte, e o workflow
"Sincronizar convenções" traz a mudança de volta.
