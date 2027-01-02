"""Vigia dos paineis: o que esta no ar e o que esta no repositorio?

Existe porque a mesma falha aconteceu tres vezes sem ninguem ser avisado:

  07/11 a 18/12/2026  este painel ficou 41 dias servindo o pregao de 06/11
  22 e 23/12/2026     de novo, porque o gatilho do deploy nao casava com o nome
                      do workflow (o "+" do nome e caractere de padrao)
  23/12/2026          o HTML do oil-gas foi regenerado depois do deploy

Nas tres, todos os workflows estavam verdes. A pergunta que faltava nao era "o
job passou?", e sim "a pagina que a pessoa abre tem o dado novo?". E a unica que
este script faz, para todos os paineis, de fora -- como a pessoa faria.

Duas checagens por arquivo:

  site x repositorio  conteudo identico. Diferenca so e tolerada enquanto o
                      primeiro commit que o site nao tem esta dentro da CARENCIA
                      (o deploy ainda pode estar a caminho).
  idade do dado       a data que o proprio dado declara, contra um limite por
                      fonte. Pega o caso em que site e repositorio estao
                      iguais e parados juntos.

Problema encontrado: codigo 1, o job fica vermelho e o GitHub manda o e-mail de
"Run failed" que ja chega para os outros. Sem problema: silencio.

Nao precisa de segredo: tudo o que le e publico. GITHUB_TOKEN, se houver, so
aumenta o limite de consultas da API.

Repositorio PRIVADO nao entra em ALVOS: este arquivo e o log deste workflow sao
publicos. Ele roda este mesmo script dentro de si, com

    python scripts/vigia.py --local vigia.json

e o vigia.json dele diz que arquivos ler (ver `conferir_local`). Assim nenhum
token de acesso precisa existir, e nada do privado aparece aqui.

Quem vigia o vigia? O agendador do GitHub descarta execucoes: de 04 a 24/12/2026
o daily.yml rodou 50 vezes onde o cron pedia cerca de 100, e o primeiro horario
deste vigia (24/12) nao saiu. Por isso ele tem dois gatilhos (o horario e o fim
do deploy), e um vigia.json pode ter um item {"nome", "vigia_de", "limite_dias"}
que confere, de outro repositorio, ha quantos dias o daqui rodou.
"""

import argparse
import calendar
import csv
import io
import json
import os
import re
import sys
import time
import urllib.error
import urllib.request
from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, date, datetime, timedelta
from datetime import time as hora
from zoneinfo import ZoneInfo

DONO = "jmagomez"
SITE = f"https://{DONO}.github.io"
CRU = f"https://raw.githubusercontent.com/{DONO}"
API = f"https://api.github.com/repos/{DONO}"

# Prefixo do "name:" de vigia.yml e de vigia-apos-deploy.yml.
NOME_DO_VIGIA = "Vigia dos paineis"

CARENCIA = timedelta(hours=3)
TENTATIVAS = 3
ESPERA_S = 20

# A rotina diaria do Mag 7 roda no agente, por volta das 7h30, e manda um e-mail
# por dia util, inclusive em feriado. Se ela falta, o rotina-reserva.yml de la manda
# uma edicao automatica, com horarios das 9h40 as 15h40 que o GitHub costuma atrasar.
# Antes das 20h, a falta de hoje ainda pode se resolver sozinha.
ROTINA_MAG7 = f"{CRU}/mag7-financial-dashboard/main/history/email_log.json"
ROTINA_MAG7_ATE = hora(20, 0)
BRASILIA = ZoneInfo("America/Sao_Paulo")

MESES = (
    "janeiro fevereiro março abril maio junho julho agosto setembro outubro novembro dezembro"
).split()


def _campo(nome: str) -> Callable[[str], date]:
    """Data ISO logo depois de "nome": serve a JSON e a data.js."""

    def ler(texto: str) -> date:
        m = re.search(rf'"{nome}"\s*:\s*"(\d{{4}}-\d{{2}}-\d{{2}})', texto)
        if not m:
            raise ValueError(f'campo "{nome}" ausente')
        return date.fromisoformat(m[1])

    return ler


def _fim_do_mes(nome: str) -> Callable[[str], date]:
    def ler(texto: str) -> date:
        ano, mes = map(int, json.loads(texto)[nome].split("-"))
        return date(ano, mes, calendar.monthrange(ano, mes)[1])

    return ler


def _anp(texto: str) -> date:
    produtos = json.loads(texto)["products"].values()
    return max(date.fromisoformat(p["weeks"][-1]["end"]) for p in produtos)


def _focus(texto: str) -> date:
    m = re.search(r"Dados de (\d{1,2}) de (\w+) de (\d{4})", texto)
    if not m:
        raise ValueError('"Dados de ..." ausente')
    return date(int(m[3]), MESES.index(m[2]) + 1, int(m[1]))


def _ibov(texto: str) -> date:
    m = re.search(r"Dados até <b[^>]*>(\d{2})/(\d{2})/(\d{4})", texto)
    if not m:
        raise ValueError('"Dados até" ausente')
    return date(int(m[3]), int(m[2]), int(m[1]))


def _boletim(texto: str) -> date:
    m = re.search(r"Data de refer[eê]ncia: (\d{4}-\d{2}-\d{2}|\d{2}/\d{2}/\d{4})", texto)
    if not m:
        raise ValueError('"Data de referência" ausente')
    return _data(m[1])


def _data(texto: str) -> date:
    """AAAA-MM-DD ou DD/MM/AAAA."""
    if "/" in texto:
        dia, mes, ano = map(int, texto.split("/"))
        return date(ano, mes, dia)
    return date.fromisoformat(texto[:10])


def _trimestre_das_petroleiras(texto: str) -> date:
    """Fim do trimestre da empresa mais atrasada, nao da mais adiantada."""
    m = re.search(r'"mais_antigo"\s*:\s*"Q([1-4]) (\d{4})"', texto)
    if not m:
        raise ValueError('"mais_antigo" ausente')
    mes = int(m[1]) * 3
    return date(int(m[2]), mes, calendar.monthrange(int(m[2]), mes)[1])


def prazo_do_seguinte(fim: date) -> date:
    """Ate quando o trimestre seguinte a `fim` tem de ter entrado.

    75 dias depois de ele acabar; 100 para o 4T, que sai com o balanco anual
    (a Petrobras divulga no inicio de marco).
    """
    mes = fim.month % 12 + 3
    ano = fim.year + (fim.month == 12)
    seguinte = date(ano, mes, calendar.monthrange(ano, mes)[1])
    return seguinte + timedelta(days=100 if mes == 12 else 75)


@dataclass(frozen=True)
class Alvo:
    repo: str
    no_site: str
    no_repo: str
    data: Callable[[str], date] | None = None
    # Dias corridos entre a data do dado e hoje. Folga sobre o ritmo normal da
    # fonte: diario cobre feriado emendado; ANP e Focus cobrem o atraso deles.
    limite_dias: int = 0
    # Dado de balanco: vale o prazo de divulgacao, nao uma contagem de dias.
    trimestral: bool = False


ALVOS = (
    Alvo(
        "b3-derivatives-dashboard",
        "data/summary.json",
        "docs/data/summary.json",
        _campo("last_date"),
        6,
    ),
    Alvo("ibov-spx-pe-dashboard", "", "docs/index.html", _ibov, 6),
    Alvo("projeto_bloomberg", "data.js", "data.js", _campo("last_date"), 6),
    Alvo("mag7-financial-dashboard", "data.json", "data.json", _campo("marketSnapshot"), 9),
    Alvo("resumo-focus-public", "", "docs/index.html", _focus, 14),
    Alvo("anp-ppi-dashboard", "data/defasagem.json", "docs/data/defasagem.json", _anp, 28),
    Alvo("vendas-liquidos", "data/meta.json", "data/meta.json", _fim_do_mes("ultimo_completo"), 70),
    Alvo(
        "oil-gas-financial-dashboard",
        "app/data/dashboard_data.json",
        "dashboard_data.json",
        _campo("pregao_mercado"),
        6,
    ),
    Alvo(
        "oil-gas-financial-dashboard",
        "dashboard_oleo_gas.html",
        "dashboard_oleo_gas.html",
        _trimestre_das_petroleiras,
        trimestral=True,
    ),
    # Semanal, de segunda, e a conferencia chega antes dele: 7 dias na propria
    # segunda. Na terca, 8 dias significam que a edicao nao saiu.
    Alvo("relatorio-ipca", "boletim.html", "boletim.html", _boletim, 7),
    Alvo("mcrisk-dashboard", "", "index.html"),
)


def baixar(url: str) -> str:
    """Texto da URL, com novas tentativas. Levanta OSError se nao houver jeito."""
    cab = {"User-Agent": "vigia-dos-paineis (github.com/jmagomez)", "Cache-Control": "no-cache"}
    if url.startswith(API) and os.environ.get("GITHUB_TOKEN"):
        cab["Authorization"] = f"Bearer {os.environ['GITHUB_TOKEN']}"
    for n in range(1, TENTATIVAS + 1):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers=cab), timeout=60) as r:
                return r.read().decode("utf-8")
        except urllib.error.HTTPError as e:
            # 404 e resposta, nao lentidao: insistir nao muda.
            if e.code == 404 or n == TENTATIVAS:
                raise
        except OSError:
            if n == TENTATIVAS:
                raise
        time.sleep(ESPERA_S)
    raise AssertionError("inalcancavel")


def fora_do_ar_desde(alvo: Alvo, no_ar: str, baixar=baixar) -> datetime:
    """Data do commit mais antigo que o site ainda nao publicou.

    Contar do ULTIMO commit escondia deploy quebrado: em 25/12/2026 dois deploys
    seguidos falharam e este vigia disse "publicando", porque o robo commita de
    novo a cada poucas horas e a CARENCIA recomecava do zero.
    """
    commits = json.loads(baixar(f"{API}/{alvo.repo}/commits?path={alvo.no_repo}&per_page=10"))
    desde = commits[0]
    for c in commits[1:]:
        try:
            if baixar(f"{CRU}/{alvo.repo}/{c['sha']}/{alvo.no_repo}") == no_ar:
                break
        except OSError:
            break  # sem a versao antiga, vale o que ja foi provado
        desde = c
    return datetime.fromisoformat(desde["commit"]["committer"]["date"].replace("Z", "+00:00"))


def idade_do_dado(
    dado: date, agora: datetime, limite_dias: int, trimestral: bool = False
) -> tuple[str, str]:
    hoje = agora.astimezone(UTC).date()
    if trimestral:
        prazo = prazo_do_seguinte(dado)
        if hoje > prazo:
            return "problema", (
                f"o último trimestre é o encerrado em {dado:%d/%m/%Y}; "
                f"o seguinte deveria ter entrado até {prazo:%d/%m/%Y}"
            )
        return "ok", f"trimestre encerrado em {dado:%d/%m/%Y}"
    dias = (hoje - dado).days
    if dias > limite_dias:
        return "problema", (
            f"dado parado em {dado:%d/%m/%Y}, há {dias} dias (o limite é {limite_dias})"
        )
    return "ok", f"dado de {dado:%d/%m/%Y}"


def conferir(alvo: Alvo, agora: datetime, baixar=baixar) -> tuple[str, str]:
    """("ok" | "publicando" | "problema", explicacao em portugues)."""
    # O "?v=" fura o cache do Pages, que segura a versao antiga por 10 minutos.
    url = f"{SITE}/{alvo.repo}/{alvo.no_site}"
    try:
        no_ar = baixar(f"{url}?v={int(agora.timestamp())}")
    except OSError as e:
        return "problema", f"o site não respondeu ({e})"
    try:
        na_main = baixar(f"{CRU}/{alvo.repo}/main/{alvo.no_repo}")
    except OSError as e:
        return "problema", f"não consegui ler {alvo.no_repo} no repositório ({e})"

    if no_ar != na_main:
        idade = agora - fora_do_ar_desde(alvo, no_ar, baixar)
        horas = int(idade.total_seconds() // 3600)
        if idade < CARENCIA:
            return "publicando", "o repositório mudou há pouco; o deploy ainda pode estar a caminho"
        return "problema", (
            f"o site está atrás do repositório há {horas} h: o deploy não está publicando"
        )

    if alvo.data is None:
        return "ok", "site igual ao repositório"
    try:
        dado = alvo.data(na_main)
    except (ValueError, KeyError, IndexError) as e:
        return "problema", f"não achei a data do dado: o formato mudou ({e})"
    return idade_do_dado(dado, agora, alvo.limite_dias, alvo.trimestral)


def _ler_local(item: dict, texto: str) -> date:
    nome = item["campo"]
    if item["arquivo"].endswith(".csv"):
        # utf-8-sig e a coluna inteira: a ultima linha nem sempre e a mais nova.
        linhas = csv.DictReader(io.StringIO(texto))
        datas = [_data(x[nome]) for x in linhas if x[nome]]
        if not datas:
            raise ValueError(f'coluna "{nome}" vazia')
        return max(datas)
    # YAML e JSON: "nome: data", com ou sem aspas nos dois lados.
    m = re.search(rf"^[\s{{\"']*{re.escape(nome)}[\"']?\s*:\s*[\"']?([\d/-]{{10}})", texto, re.M)
    if not m:
        raise ValueError(f'campo "{nome}" ausente')
    return _data(m[1])


def conferir_vigia(
    repo: str, agora: datetime, limite_dias: int, baixar: Callable[[str], str]
) -> tuple[str, str]:
    """Ha quantos dias o vigia de `repo` (publico) rodou, por qualquer gatilho.

    API fora do ar ou no limite de consultas nao e defeito do vigia: sai como
    "nao lido", visivel no resumo, sem reprovar.
    """
    try:
        r = json.loads(baixar(f"{API}/{repo}/actions/runs?status=completed&per_page=100"))
        dias = [x["created_at"] for x in r["workflow_runs"] if x["name"].startswith(NOME_DO_VIGIA)]
    except (OSError, ValueError, KeyError) as e:
        return "não lido", f"não consegui consultar as execuções ({e})"
    if not dias:
        return "problema", "nenhuma execução do vigia entre as 100 mais recentes do repositório"
    ultima = datetime.fromisoformat(max(dias).replace("Z", "+00:00"))
    if agora - ultima > timedelta(days=limite_dias):
        return "problema", (
            f"a última execução do vigia foi em {ultima:%d/%m/%Y}, "
            f"há {(agora - ultima).days} dias (o limite é {limite_dias})"
        )
    return "ok", f"o vigia rodou em {ultima:%d/%m/%Y}"


def conferir_local(item: dict, agora: datetime) -> tuple[str, str]:
    """Idade do dado de um arquivo do proprio repositorio, sem rede.

    item: {"nome", "arquivo", "campo", e "limite_dias": N ou "trimestral": true}
    ou, unico que usa a rede: {"nome", "vigia_de": repositorio, "limite_dias": N}
    """
    if "vigia_de" in item:
        return conferir_vigia(item["vigia_de"], agora, item["limite_dias"], baixar)
    try:
        with open(item["arquivo"], encoding="utf-8-sig") as f:
            dado = _ler_local(item, f.read())
    except (OSError, ValueError, KeyError) as e:
        return "problema", f"não achei a data do dado em {item['arquivo']} ({e})"
    if item.get("trimestral"):
        return idade_do_dado(dado, agora, 0, trimestral=True)
    return idade_do_dado(dado, agora, item["limite_dias"])


def alertas_da_anp(baixar=baixar) -> list[str]:
    """Alertas de nivel "erro" que o pipeline da ANP publica e nao derrubam o job."""
    try:
        r = json.loads(baixar(f"{CRU}/anp-ppi-dashboard/main/docs/data/qualidade.json"))
    except (OSError, ValueError) as e:
        return [f"não consegui ler os alertas ({e})"]
    return [a["texto"] for a in r.get("alertas", []) if a.get("nivel") == "erro"]


def rotina_do_mag7(agora: datetime, baixar=baixar) -> tuple[str, str]:
    """O e-mail do dia saiu? A trava e gravada pela Action depois do envio.

    De 26/10 a 31/12/2026 a rotina deixou de publicar em 9 de 49 dias uteis, e
    ninguem soube: sem commit nao ha workflow que falhe, e o limite de dias do
    preco (9) so pega parada longa.
    """
    local = agora.astimezone(BRASILIA)
    esperado = local.date()
    if local.time() < ROTINA_MAG7_ATE:
        esperado -= timedelta(days=1)
    while esperado.weekday() > 4:
        esperado -= timedelta(days=1)
    try:
        ultimo = _campo("lastSent")(baixar(ROTINA_MAG7))
    except (OSError, ValueError) as e:
        return "problema", f"não consegui ler a trava do e-mail ({e})"
    if ultimo < esperado:
        return "problema", (
            f"o e-mail de {esperado:%d/%m/%Y} não saiu (o último foi em {ultimo:%d/%m/%Y}): "
            "nem a rotina do Claude nem a reserva do GitHub publicaram. "
            "Veja a execução de 'Rotina de reserva' no repositório do Mag 7"
        )
    return "ok", f"e-mail de {ultimo:%d/%m/%Y} enviado"


def relatar(linhas: list[str], problemas: list[str]) -> int:
    for p in problemas:
        print(f"::error title=Painel com problema::{p}")
    resumo = os.environ.get("GITHUB_STEP_SUMMARY")
    if resumo:
        titulo = f"{len(problemas)} problema(s)" if problemas else "Tudo em dia"
        with open(resumo, "a", encoding="utf-8") as f:
            f.write(f"## {titulo}\n\n| estado | painel | detalhe |\n|---|---|---|\n")
            f.write("\n".join(linhas) + "\n")
    return 1 if problemas else 0


def vigiar_local(config: str, agora: datetime) -> int:
    with open(config, encoding="utf-8") as f:
        itens = json.load(f)
    if not itens:
        raise SystemExit(f"{config} está vazio: não há o que vigiar")
    linhas, problemas = [], []
    for item in itens:
        estado, texto = conferir_local(item, agora)
        linhas.append(f"| {estado} | {item['nome']} | {texto} |")
        print(f"[vigia] {estado:<10} {item['nome']}: {texto}")
        if estado == "problema":
            problemas.append(f"{item['nome']}: {texto}")
    return relatar(linhas, problemas)


def main(args: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description="Vigia dos paineis")
    p.add_argument("--local", metavar="JSON", help="confere arquivos deste repositorio, sem rede")
    config = p.parse_args(args).local
    agora = datetime.now(UTC)
    if config:
        return vigiar_local(config, agora)

    linhas, problemas = [], []
    for alvo in ALVOS:
        estado, texto = conferir(alvo, agora)
        nome = f"{alvo.repo}/{alvo.no_site}".rstrip("/")
        linhas.append(f"| {estado} | [{nome}]({SITE}/{nome}) | {texto} |")
        print(f"[vigia] {estado:<10} {nome}: {texto}")
        if estado == "problema":
            problemas.append(f"{nome}: {texto}")
    estado, texto = rotina_do_mag7(agora)
    linhas.append(f"| {estado} | mag7-financial-dashboard, rotina diária | {texto} |")
    print(f"[vigia] {estado:<10} mag7-financial-dashboard, rotina diária: {texto}")
    if estado == "problema":
        problemas.append(f"mag7-financial-dashboard, rotina diária: {texto}")
    for texto in alertas_da_anp():
        linhas.append(f"| problema | anp-ppi-dashboard, alertas | {texto} |")
        problemas.append(f"anp-ppi-dashboard: {texto}")
    return relatar(linhas, problemas)


if __name__ == "__main__":
    sys.exit(main())
