"""O e-mail diario precisa de remetente com endereco.

Ate a v6, a dawidd6/action-send-mail completava `from: "Nome"` com o usuario SMTP.
A v24 nao completa: aborta com "'from' address is invalid". Em 23/12/2026 isso derrubou
o envio do pregao de 22/12 depois de o commit ja ter marcado o pregao como publicado,
e as retentativas nao reenviaram.
"""

import re
from pathlib import Path

WORKFLOWS = Path(__file__).resolve().parent.parent / ".github" / "workflows"


def test_todo_envio_de_email_tem_endereco_no_remetente():
    achados = []
    for arq in sorted(WORKFLOWS.glob("*.yml")):
        texto = arq.read_text(encoding="utf-8")
        for passo in texto.split("dawidd6/action-send-mail@")[1:]:
            m = re.search(r"^\s+from:\s*(.+)$", passo, re.M)
            assert m, f"{arq.name}: envio sem `from`"
            achados.append((arq.name, m.group(1)))
    assert achados, "nenhum envio de e-mail encontrado nos workflows"
    for nome, remetente in achados:
        assert re.search(r"<.+>", remetente), f"{nome}: `from` sem endereco: {remetente}"
