"""Texto público da prática JDBC opcional do Módulo 02 (issue #20, tarefa 5.5 da spec).

Os arquivos novos ou alterados pela correção não podem conter dado de ambiente
pessoal, credencial, ID de conta, flag exclusiva do mantenedor, pendência
administrativa nem travessão, e o conteúdo escrito para as pessoas precisa estar
em português do Brasil. Nenhum teste usa a AWS.
"""

import re
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
STEP_13 = ROOT / "labs" / "lab-02" / "steps" / "step-13"

# Arquivos que a correção cria ou altera. Os que ainda não existem (ADR e README
# entram em outra etapa) são ignorados até existirem.
PUBLIC_FILES = [
    *sorted(STEP_13.glob("*.md")),
    ROOT / "labs" / "lab-02" / "cloudformation" / "jdbc-opcional.yaml",
    ROOT / "labs" / "lab-02" / "steps" / "step-12" / "content.md",
    ROOT / "labs" / "lab-02" / "metadata.json",
    *sorted((ROOT / "docs" / "adr").glob("0013-*.md")),
]
MARKDOWN_FILES = [p for p in PUBLIC_FILES if p.suffix == ".md"]

FORBIDDEN = {
    "flag --admin (exclusiva do mantenedor)": re.compile(r"--admin\b"),
    "profile SSO do mantenedor": re.compile(r"Caeiro|sso login|sso_session|AWS_PROFILE=(?!<)\S", re.IGNORECASE),
    "ID de conta de 12 dígitos": re.compile(r"(?<!\d)\d{12}(?!\d)"),
    "chave de acesso AKIA ou ASIA": re.compile(r"\b(?:AKIA|ASIA)[A-Z0-9]{16}\b"),
    "travessão (em dash)": re.compile("\u2014"),
    "pendência administrativa": re.compile(
        r"non_provider_patterns|validity_checks|secret scanning|pend[eê]ncias? administrativas?", re.IGNORECASE
    ),
}

# Palavras funcionais do português que quase todo parágrafo tem.
PT_WORDS = {"de", "que", "o", "a", "os", "as", "um", "uma", "para", "com", "em", "no", "na", "do", "da", "não", "você", "é", "se"}
EN_WORDS = {"the", "and", "is", "are", "to", "of", "with", "for", "this", "that", "you", "your"}


def violations(text: str) -> list[str]:
    return [name for name, pattern in FORBIDDEN.items() if pattern.search(text)]


def prose(text: str) -> list[str]:
    """Palavras do texto corrido: sem blocos de código, código em linha, links e URLs."""
    text = re.sub(r"```.*?```", " ", text, flags=re.DOTALL)
    text = re.sub(r"`[^`]*`", " ", text)
    text = re.sub(r"\(https?://[^)]*\)", " ", text)
    return re.findall(r"[a-záàâãéêíóôõúç]+", text.lower())


def looks_portuguese(text: str) -> bool:
    words = prose(text)
    if len(words) < 10:
        return True
    pt = sum(w in PT_WORDS for w in words)
    en = sum(w in EN_WORDS for w in words)
    return pt > en * 2


def existing(paths):
    return [p for p in paths if p.is_file()]


def test_arquivos_da_pratica_existem():
    nomes = {p.name for p in STEP_13.glob("*.md")}
    assert nomes == {"scenario.md", "console.md", "cli.md", "hint-console.md", "hint-cli.md"}
    assert (ROOT / "labs" / "lab-02" / "cloudformation" / "jdbc-opcional.yaml").is_file()


@pytest.mark.parametrize("path", existing(PUBLIC_FILES), ids=lambda p: str(p.relative_to(ROOT)))
def test_texto_publico_sem_termos_proibidos(path):
    assert violations(path.read_text(encoding="utf-8")) == [], str(path.relative_to(ROOT))


@pytest.mark.parametrize("path", existing(MARKDOWN_FILES), ids=lambda p: str(p.relative_to(ROOT)))
def test_texto_em_portugues_do_brasil(path):
    assert looks_portuguese(path.read_text(encoding="utf-8")), str(path.relative_to(ROOT))


def test_aviso_de_custo_sem_valores_em_usd():
    """ADR-0008: o aviso de custo não mostra valores em USD."""
    text = (STEP_13 / "scenario.md").read_text(encoding="utf-8")
    assert "[!COST]" in text
    assert not re.search(r"US\$|\$\s?\d|\bUSD\b|\d\s?dólares?", text)
    for link in ("rds/postgresql/pricing", "privatelink/pricing", "secrets-manager/pricing"):
        assert f"https://aws.amazon.com/{link}/" in text


# Os testes abaixo conferem que as regras detectam o texto proibido: se uma regra for
# afrouxada, o teste correspondente falha.
@pytest.mark.parametrize(
    "texto,esperado",
    [
        ("gh pr merge 1 --admin", "flag --admin (exclusiva do mantenedor)"),
        ("aws sso login --profile Meu", "profile SSO do mantenedor"),
        ("export AWS_PROFILE=meu-profile", "profile SSO do mantenedor"),
        ("arn:aws:iam::210987654321:role/x", "ID de conta de 12 dígitos"),
        ("AKIA" + "ABCDEFGHIJKLMNOP", "chave de acesso AKIA ou ASIA"),
        ("ASIA" + "ABCDEFGHIJKLMNOP", "chave de acesso AKIA ou ASIA"),
        ("texto \u2014 com travessão", "travessão (em dash)"),
        ("Pendências administrativas: secret scanning", "pendência administrativa"),
    ],
)
def test_regras_detectam_o_texto_proibido(texto, esperado):
    assert esperado in violations(texto)


def test_regras_aceitam_o_texto_permitido():
    assert violations("export AWS_PROFILE=<seu-profile>\nExemplo de conta: <conta>") == []


def test_deteccao_de_idioma_recusa_texto_em_ingles():
    ingles = "This is the lab that you run with your account and the stack is ready for the next step of the lab " * 2
    assert not looks_portuguese(ingles)
