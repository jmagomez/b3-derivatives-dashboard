"""Ensaio temporario: resposta do portal de indices da B3 ao coletor identificado. Nao grava nada."""
import base64
import json
import re
import subprocess
import sys

subprocess.run([sys.executable, "-m", "pip", "install", "-q", "requests", "pandas"], check=True)
import requests  # noqa: E402

UA = "ibov-spx-pe-dashboard/1.0 (+https://github.com/jmagomez/ibov-spx-pe-dashboard)"
L = "https://sistemaswebb3-listados.b3.com.br/"
J = {"Accept": "application/json"}


def b(**d):
    return base64.b64encode(json.dumps(d).encode()).decode()


for nome, rota, extra in [
    ("robots", "robots.txt", {}),
    ("carteira", "indexProxy/indexCall/GetPortfolioDay/" + b(language="pt-br", pageNumber=1, pageSize=200, index="IBOV", segment="1"), J),
    ("fechamento", "indexStatisticsProxy/IndexCall/GetPortfolioDay/" + b(index="IBOV", language="pt-br", year="2026"), J),
    ("cadastro", "listedCompaniesProxy/CompanyCall/GetInitialCompanies/" + b(language="pt-br", pageNumber=1, pageSize=100), J),
]:
    r = requests.get(L + rota, headers={"User-Agent": UA, **extra}, timeout=(12, 60))
    texto = re.sub(r"\s+", " ", re.sub(r"<(script|style).*?</\1>|<[^>]+>", " ", r.text, flags=re.S))
    print(nome, r.status_code, len(r.content), r.headers.get("Server"), texto[:900], flush=True)

# O codigo de producao deste repositorio, sem mudanca.
import fechamento_oficial  # noqa: E402

try:
    print("producao b3", len(fechamento_oficial._grade_b3(2026)))
except ValueError as e:
    print("producao b3", e)
