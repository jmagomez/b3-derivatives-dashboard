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
                      ultimo commit do arquivo tem menos de CARENCIA (o deploy
                      ainda pode estar a caminho).
  idade do dado       a data que o proprio dado declara, contra um limite por
                      fonte. Pega o caso em que site e repositorio estao
                      iguais e parados juntos.

Problema encontrado: codigo 1, o job fica vermelho e o GitHub manda o e-mail de
"Run failed" que ja chega para os outros. Sem problema: silencio.

Nao precisa de segredo: tudo o que le e publico. GITHUB_TOKEN, se houver, so
aumenta o limite de consultas da API.
"""

import calendar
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

DONO = "jmagomez"
SITE = f"https://{DONO}.github.io"
CRU = f"https://raw.githubusercontent.com/{DONO}"
API = f"https://api.github.com/repos/{DONO}"

CARENCIA = timedelta(hours=3)
TENTATIVAS = 3
ESPERA_S = 20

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


@dataclass(frozen=True)
class Alvo:
    repo: str
    no_site: str
    no_repo: str
    data: Callable[[str], date] | None = None
    # Dias corridos entre a data do dado e hoje. Folga sobre o ritmo normal da
    # fonte: diario cobre feriado emendado; ANP e Focus cobrem o atraso deles.
    limite_dias: int = 0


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
    Alvo("oil-gas-financial-dashboard", "app/data/dashboard_data.json", "dashboard_data.json"),
    Alvo("oil-gas-financial-dashboard", "dashboard_oleo_gas.html", "dashboard_oleo_gas.html"),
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


def ultimo_commit(alvo: Alvo, baixar=baixar) -> datetime:
    r = json.loads(baixar(f"{API}/{alvo.repo}/commits?path={alvo.no_repo}&per_page=1"))
    return datetime.fromisoformat(r[0]["commit"]["committer"]["date"].replace("Z", "+00:00"))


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
        idade = agora - ultimo_commit(alvo, baixar)
        horas = int(idade.total_seconds() // 3600)
        if idade < CARENCIA:
            return "publicando", "o repositório mudou há pouco; o deploy ainda pode estar a caminho"
        return "problema", (
            f"o site está atrás do repositório há {horas} h: o deploy não publicou o último commit"
        )

    if alvo.data is None:
        return "ok", "site igual ao repositório"
    try:
        dado = alvo.data(na_main)
    except (ValueError, KeyError, IndexError) as e:
        return "problema", f"não achei a data do dado: o formato mudou ({e})"
    dias = (agora.astimezone(UTC).date() - dado).days
    if dias > alvo.limite_dias:
        return "problema", (
            f"dado parado em {dado:%d/%m/%Y}, há {dias} dias (o limite é {alvo.limite_dias})"
        )
    return "ok", f"dado de {dado:%d/%m/%Y}"


def alertas_da_anp(baixar=baixar) -> list[str]:
    """Alertas de nivel "erro" que o pipeline da ANP publica e nao derrubam o job."""
    try:
        r = json.loads(baixar(f"{CRU}/anp-ppi-dashboard/main/docs/data/qualidade.json"))
    except (OSError, ValueError) as e:
        return [f"não consegui ler os alertas ({e})"]
    return [a["texto"] for a in r.get("alertas", []) if a.get("nivel") == "erro"]


def main() -> int:
    agora = datetime.now(UTC)
    linhas, problemas = [], []
    for alvo in ALVOS:
        estado, texto = conferir(alvo, agora)
        nome = f"{alvo.repo}/{alvo.no_site}".rstrip("/")
        linhas.append(f"| {estado} | [{nome}]({SITE}/{nome}) | {texto} |")
        print(f"[vigia] {estado:<10} {nome}: {texto}")
        if estado == "problema":
            problemas.append(f"{nome}: {texto}")
    for texto in alertas_da_anp():
        linhas.append(f"| problema | anp-ppi-dashboard, alertas | {texto} |")
        problemas.append(f"anp-ppi-dashboard: {texto}")

    for p in problemas:
        print(f"::error title=Painel com problema::{p}")
    resumo = os.environ.get("GITHUB_STEP_SUMMARY")
    if resumo:
        titulo = f"{len(problemas)} problema(s)" if problemas else "Todos os painéis em dia"
        with open(resumo, "a", encoding="utf-8") as f:
            f.write(f"## {titulo}\n\n| estado | painel | detalhe |\n|---|---|---|\n")
            f.write("\n".join(linhas) + "\n")
    return 1 if problemas else 0


if __name__ == "__main__":
    sys.exit(main())
