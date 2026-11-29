"""Confere que o CI não mudou por causa do lint de conteúdo e do teste e2e (ADR-0014).

O lint roda como testes pytest dentro do job `tests`, que já é check obrigatório.
Por isso o `ci.yml` não ganha job novo, e o teste e2e (manual) nunca roda no CI.
"""

import re
from pathlib import Path

import yaml

RAIZ = Path(__file__).resolve().parents[2]
CI = RAIZ / ".github" / "workflows" / "ci.yml"

JOBS_ESPERADOS = {"tests", "dco", "secrets", "dependencies", "dockerfile", "cloudformation"}


def _texto() -> str:
    return CI.read_text(encoding="utf-8")


def _jobs() -> dict:
    dados = yaml.safe_load(_texto())
    jobs = dados.get("jobs")
    assert isinstance(jobs, dict), "ci.yml deve declarar jobs em formato de mapa"
    return jobs


def test_conjunto_de_jobs_nao_mudou():
    assert set(_jobs()) == JOBS_ESPERADOS


def test_nomes_dos_jobs_continuam_iguais_as_chaves():
    # O nome do job é o que o GitHub usa como check obrigatório.
    for chave, job in _jobs().items():
        assert job.get("name", chave) == chave


def test_nao_ha_job_de_lint_de_conteudo():
    for chave, job in _jobs().items():
        assert "lint" not in chave.lower()
        assert "content" not in chave.lower()
        assert "content" not in str(job.get("name", "")).lower()


def test_job_tests_continua_chamando_tests_unit():
    passos = _jobs()["tests"]["steps"]
    comandos = [str(p.get("run", "")) for p in passos]
    # `pytest tests` (ADR-0015) inclui tests/unit, onde roda o lint de conteúdo.
    assert any(
        "pytest" in c and re.search(r"\btests(/unit)?(\s|$)", c) for c in comandos
    ), "o job tests deve executar pytest sobre tests ou tests/unit, onde roda o lint de conteúdo"


def test_nenhum_job_chama_e2e_modulo():
    assert "e2e_modulo" not in _texto()
    for chave, job in _jobs().items():
        for passo in job.get("steps", []):
            assert "e2e_modulo" not in str(passo.get("run", "")), (
                f"o job {chave} não pode executar o teste e2e (manual, fora do CI)"
            )
