"""Ensaio temporario: as fontes respondem a um coletor que se identifica? Nao grava nada."""
import base64, datetime as dt, json, subprocess, sys, time
subprocess.run([sys.executable, "-m", "pip", "install", "-q", "requests", "pandas"], check=True)
import requests
import fetch_b3
fetch_b3.HEADERS = {"User-Agent": "b3-derivatives-dashboard/1.0 (+https://github.com/jmagomez/b3-derivatives-dashboard)", "Accept": "application/json, text/plain, */*"}
G = "https://github.com/jmagomez/"
IB = {"User-Agent": f"ibov-spx-pe-dashboard/1.0 (+{G}ibov-spx-pe-dashboard)", "Accept": "*/*"}
BF = {"User-Agent": f"boletim_focus/1.0 (+{G}boletim_focus)"}
L = "https://sistemaswebb3-listados.b3.com.br/"
b = lambda d: base64.b64encode(json.dumps(d).encode()).decode()
T = "https://home.treasury.gov/resource-center/data-chart-center/interest-rates/daily-treasury-rates.csv/2026/all?type=%s&field_tdr_date_value=2026&page&_format=csv"
Y = "https://query1.finance.yahoo.com/v8/finance/chart/%s?range=5d&interval=1d"
ALVOS = [
 ("B3 carteira", L + "indexProxy/indexCall/GetPortfolioDay/" + b({"language":"pt-br","pageNumber":1,"pageSize":200,"index":"IBOV","segment":"1"}), IB),
 ("B3 fechamento", L + "indexStatisticsProxy/IndexCall/GetPortfolioDay/" + b({"index":"IBOV","language":"pt-br","year":"2026"}), IB),
 ("B3 cadastro", L + "listedCompaniesProxy/CompanyCall/GetInitialCompanies/" + b({"language":"pt-br","pageNumber":1,"pageSize":100}), IB),
 ("Tesouro nominal", T % "daily_treasury_yield_curve", IB), ("Tesouro real", T % "daily_treasury_real_yield_curve", IB),
 ("FRED", "https://fred.stlouisfed.org/graph/fredgraph.csv?id=DFII10&cosd=2026-12-01", IB),
 ("Shiller pagina", "https://shillerdata.com/", IB),
 ("CVM DFP", "https://dados.cvm.gov.br/dados/CIA_ABERTA/DOC/DFP/DADOS/dfp_cia_aberta_2025.zip", IB),
 ("CVM ITR", "https://dados.cvm.gov.br/dados/CIA_ABERTA/DOC/ITR/DADOS/itr_cia_aberta_2026.zip", IB),
 ("S&P planilha", "https://www.spglobal.com/spdji/en/documents/additional-material/sp-500-eps-est.xlsx", IB),
 ("S&P pagina", "https://www.spglobal.com/spdji/en/indices/equity/sp-500/", IB),
 ("Stooq", "https://stooq.com/q/d/l/?s=^spx&i=d", IB),
 ("Yahoo SPX", Y % "%5EGSPC", IB), ("Yahoo IBOV", Y % "%5EBVSP", IB),
 ("BCB Focus PDF", "https://www.bcb.gov.br/content/focus/focus/R20261224.pdf", BF),
]
def pede(nome, url, cab):
    t = time.monotonic()
    try:
        r = requests.get(url, headers=cab, timeout=(12, 90))
        print(f"{nome:16} HTTP {r.status_code} {len(r.content):>10} bytes {time.monotonic()-t:5.1f}s {r.content[:45]!r}", flush=True)
        return r
    except Exception as e:
        print(f"{nome:16} FALHA {type(e).__name__} {time.monotonic()-t:5.1f}s", flush=True)
for a in ALVOS:
    r = pede(*a)
    if a[0] == "Shiller pagina" and r is not None:
        import re
        m = re.search(r'href=["\']([^"\']*?/downloads/[^"\']*?ie_data\.xls[^"\']*)', r.text)
        if m: pede("Shiller xls", ("https:" if m[1].startswith("//") else "") + m[1], IB)
for dia in (dt.date(2026, 12, 29), dt.date(2026, 12, 30)):
    try:
        f, o = fetch_b3.fetch_day(dia)
        print("B3 up2data", dia, "futuros", len(f), "opcoes", len(o), "DI1", (f.codigo == "DI1").sum())
    except Exception as e:
        print("B3 up2data", dia, type(e).__name__, e)
