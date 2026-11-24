"""Testes de segurança do workflow semanal de links (`links.yml`, ADR-0014).

O workflow confere links externos, não bloqueia PR e não pode ter credenciais.
A checagem de SHA de 40 caracteres em todo `uses:` fica em `test_repository_policy.py`.
"""

import re
from pathlib import Path

import yaml

RAIZ = Path(__file__).resolve().parents[2]
WORKFLOWS = RAIZ / ".github" / "workflows"
LINKS = WORKFLOWS / "links.yml"
CI = WORKFLOWS / "ci.yml"


def _texto() -> str:
    return LINKS.read_text(encoding="utf-8")


def _gatilhos() -> dict:
    dados = yaml.safe_load(_texto())
    # O YAML 1.1 interpreta a chave `on` como booleano True.
    gatilhos = dados.get("on", dados.get(True))
    assert isinstance(gatilhos, dict), "links.yml deve declarar gatilhos em formato de mapa"
    return gatilhos


def test_links_yml_existe():
    assert LINKS.is_file()


def test_gatilhos_sao_somente_agendamento_e_manual():
    gatilhos = _gatilhos()
    assert set(gatilhos) == {"schedule", "workflow_dispatch"}
    cron = gatilhos["schedule"]
    assert isinstance(cron, list) and len(cron) == 1 and cron[0].get("cron")


def test_nao_roda_em_pr_nem_em_push():
    gatilhos = _gatilhos()
    for proibido in ("pull_request", "pull_request_target", "push"):
        assert proibido not in gatilhos, f"links.yml não pode rodar em {proibido}"
    assert not re.search(r"^\s*(pull_request|pull_request_target|push)\s*:", _texto(), re.M)


def test_permissoes_somente_leitura_no_workflow_e_sem_extras_em_jobs():
    dados = yaml.safe_load(_texto())
    assert dados.get("permissions") == {"contents": "read"}
    for nome, job in dados["jobs"].items():
        assert "permissions" not in job, f"o job {nome} não pode declarar permissões extras"


def test_sem_secrets_nem_credenciais_aws():
    texto = _texto()
    assert "secrets." not in texto
    assert "AWS_" not in texto
    assert "configure-aws-credentials" not in texto
    assert "id-token" not in texto


def test_checkout_sem_persistir_credenciais():
    dados = yaml.safe_load(_texto())
    checkouts = [
        passo
        for job in dados["jobs"].values()
        for passo in job["steps"]
        if str(passo.get("uses", "")).startswith("actions/checkout@")
    ]
    assert checkouts, "links.yml deve usar actions/checkout"
    for passo in checkouts:
        assert passo.get("with", {}).get("persist-credentials") is False


def test_ci_nao_referencia_o_workflow_de_links():
    texto = CI.read_text(encoding="utf-8")
    assert "links.yml" not in texto
    assert "check_links" not in texto
    dados = yaml.safe_load(texto)
    nomes = {str(job.get("name", chave)).lower() for chave, job in dados["jobs"].items()}
    assert "links" not in nomes
    assert "links" not in dados["jobs"]
