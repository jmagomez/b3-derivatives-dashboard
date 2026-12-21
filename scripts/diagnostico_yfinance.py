"""Diagnostico do yfinance: o que muda se o teto `<0.3` for levantado.

Nao corrige nada e nao mexe em requirements. Existe porque o teto de versao
deste repositorio virou divida: `yfinance>=0.2.50,<0.3` congela a biblioteca na
linha 0.2 enquanto o upstream ja esta em 1.9.x, e subir um MAJOR sem evidencia
e exatamente o tipo de aposta que o projeto nao faz.

O que ele responde, em duas camadas:

  1. ASSINATURA -- `fetch_markets.py` chama
     `Ticker(t).history(start=, end=, interval=, auto_adjust=)`. Esta camada
     confere, por introspeccao, se a versao instalada ainda aceita esses quatro
     parametros. Roda sem rede, e ja elimina o modo de falha mais bobo.

  2. FORMA DO RETORNO -- o que o `fetch_markets.py` de fato consome: um
     DataFrame com coluna `Close`, indice de datas e uma barra por pregao.
     Assinatura compativel nao garante nada disso; so a chamada real garante, e
     por isso esta camada precisa de rede e diz com todas as letras quando nao
     a teve.

Como usar a saida para decidir o teto:

  - as duas camadas OK na 0.2.x = baseline registrada;
  - instale `yfinance>=1.9,<2` num ambiente separado, rode de novo e compare.
    Mesmas colunas, mesmo indice, mesma contagem de barras para a mesma janela
    => o teto pode subir, com esta saida colada no PR. Qualquer diferenca de
    forma => o teto fica, e a diferenca vira issue com numero.

Uso: python scripts/diagnostico_yfinance.py
"""

from __future__ import annotations

import datetime as dt
import inspect
import sys

# Os quatro parametros que fetch_markets.py passa hoje. Mudou la? Mude aqui, ou
# o diagnostico passa a conferir uma chamada que ninguem faz.
PARAMETROS_USADOS = ("start", "end", "interval", "auto_adjust")

# Um ticker so, e o mais liquido: o diagnostico mede FORMA, nao cobertura. Bater
# nos quatro da SERIES multiplicaria o tempo sem mudar a conclusao.
TICKER = "^GSPC"
JANELA_DIAS = 10


def _assinatura_de_history(yfinance) -> inspect.Signature | None:
    """A assinatura real, e nao a do embrulho.

    Na linha 1.x `Ticker.history` e um repassador `(*args, **kwargs)`: olhar so
    para ele diria "aceita tudo", que e a resposta mais inutil possivel. A
    implementacao vive em `PriceHistory.history`; quando ela nao for
    encontravel, o diagnostico diz isso em vez de fingir conclusao.
    """
    sig = inspect.signature(yfinance.Ticker.history)
    nomes = set(sig.parameters)
    if not nomes <= {"self", "args", "kwargs"}:
        return sig
    try:
        from yfinance.scrapers.history import PriceHistory
    except Exception as exc:  # noqa: BLE001
        print(
            f"  aviso: Ticker.history e um repassador e PriceHistory nao foi "
            f"encontrado ({type(exc).__name__}); assinatura indeterminada"
        )
        return None
    return inspect.signature(PriceHistory.history)


def camada_assinatura(yfinance) -> bool:
    print("=" * 72 + "\nyfinance -- assinatura\n" + "=" * 72)
    print(f"  versao instalada: {getattr(yfinance, '__version__', '?')}")
    sig = _assinatura_de_history(yfinance)
    if sig is None:
        return False
    nomes = set(sig.parameters)
    faltando = [p for p in PARAMETROS_USADOS if p not in nomes]
    print(f"  parametros de history: {[p for p in sig.parameters if p != 'self']}")
    if faltando:
        print(f"  INCOMPATIVEL: fetch_markets.py passa {faltando}, que esta versao nao aceita")
        return False
    print(f"  OK: os quatro parametros usados ({', '.join(PARAMETROS_USADOS)}) existem")
    # `.info` nao e usado aqui, mas e usado no oil-gas-financial-dashboard, que
    # compartilha a mesma decisao de teto. Registrar a presenca ajuda la.
    print(f"  (informativo) Ticker tem atributo info: {'info' in dir(yfinance.Ticker)}")
    return True


def camada_forma(yfinance) -> None:
    print("=" * 72 + "\nyfinance -- forma do retorno (precisa de rede)\n" + "=" * 72)
    fim = dt.date.today()
    ini = fim - dt.timedelta(days=JANELA_DIAS)
    try:
        hist = yfinance.Ticker(TICKER).history(
            start=ini.isoformat(),
            end=(fim + dt.timedelta(days=1)).isoformat(),
            interval="1d",
            auto_adjust=False,
        )
    except Exception as exc:  # noqa: BLE001
        print(f"  SEM RESPOSTA: {type(exc).__name__}: {str(exc)[:200]}")
        print(
            "  Conclusao: esta camada NAO foi verificada. Nao use esta execucao "
            "para justificar mudanca de teto."
        )
        return
    if hist is None or len(hist) == 0:
        print(
            "  resposta VAZIA (sem excecao) -- o modo de falha mais perigoso, porque parece sucesso"
        )
        return
    print(f"  linhas: {len(hist)} | colunas: {list(hist.columns)}")
    print(f"  indice: {type(hist.index).__name__}, tz={getattr(hist.index, 'tz', None)}")
    print(
        f"  tem 'Close': {'Close' in hist} | nulos em Close: "
        f"{int(hist['Close'].isna().sum()) if 'Close' in hist else 'n/a'}"
    )
    print(f"  primeira/ultima barra: {hist.index.min()} .. {hist.index.max()}")


def main() -> int:
    try:
        import yfinance  # type: ignore
    except ImportError:
        print("yfinance nao instalado -- rode pip install -r requirements.txt")
        return 1
    ok = camada_assinatura(yfinance)
    camada_forma(yfinance)
    print("=" * 72)
    print("  assinatura compativel" if ok else "  assinatura INCOMPATIVEL -- ver acima")
    return 0


if __name__ == "__main__":
    sys.exit(main())
