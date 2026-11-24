#!/usr/bin/env python3
"""Teste e2e de um Modulo na conta AWS do executor (manual, fora do CI).

Uso, sempre com o Python principal do repositorio:

    .venv/bin/python scripts/e2e_modulo.py 01
    .venv/bin/python scripts/e2e_modulo.py 02

Valores aceitos para o modulo: 01, 1, lab-01, 02, 2, lab-02. Um modulo por execucao.

Origem da exigencia de validar antes e depois: o ADR-0011 ("cada pratica pela
trilha CLI com falha antes e acerto depois") e o item 2 da issue #24. Nenhuma
pratica pula a validacao antes da acao.

Este arquivo reune, por enquanto, as funcoes puras e os modelos de dados
(sem E/S): `Resource`, `Ledger`, `StepResult`, `Leftover`, `Deps`,
`parse_module`, `format_cost_notice`, `compose_env`, `resolve_exit_code` e
`format_leftovers`.

Compativel com Python 3.9. Nenhuma mensagem pode conter credenciais.
"""
from __future__ import annotations

import os
import re
import shlex
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable, Dict, Iterable, List, Mapping, Optional

# Codigos de saida (tabela do design)
EXIT_OK = 0
EXIT_FAILED = 1
EXIT_USAGE = 2
EXIT_PRECONDITION = 3
EXIT_LEFTOVERS = 4
EXIT_NOT_CONFIRMED = 5
EXIT_INTERRUPTED = 130

E2E_PORT = 5052
E2E_PROJECT = "workshop-e2e"

ACCEPTED_MODULES = {
    "01": "lab-01",
    "1": "lab-01",
    "lab-01": "lab-01",
    "02": "lab-02",
    "2": "lab-02",
    "lab-02": "lab-02",
}

_CREDENTIAL_VARS = ("AWS_ACCESS_KEY_ID", "AWS_SECRET_ACCESS_KEY", "AWS_SESSION_TOKEN")
_CONTROL_CHARS = re.compile(r"[\x00-\x1f\x7f]")
_MIN_SECRET_LEN = 8


# ---------------------------------------------------------------------------
# Modelos de dados
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class Resource:
    """Recurso na conta. `kind` e um de: stack, s3-bucket, lambda, iam-role,
    log-group, glue-database, glue-crawler, s3-access-point, log-streams."""

    kind: str
    ident: str
    region: str = ""


@dataclass
class Ledger:
    """Recursos que a execucao criou fora da stack. So estes podem ser apagados
    diretamente pelo script."""

    items: List[Resource] = field(default_factory=list)

    def add(self, resource: Resource) -> None:
        if resource not in self.items:
            self.items.append(resource)

    def __contains__(self, resource: object) -> bool:
        return resource in self.items

    def __iter__(self):
        return iter(list(self.items))

    def __len__(self) -> int:
        return len(self.items)


@dataclass(frozen=True)
class StepResult:
    """Resultado de um step. `message` fica vazia quando o step passou."""

    step_id: str
    passed: bool
    message: str = ""


@dataclass(frozen=True)
class Leftover:
    """Sobra apos o Teardown. `verified` e falso quando o tipo nao tem verificador."""

    resource: Resource
    verified: bool = True


@dataclass
class Deps:
    """Dependencias de E/S injetadas em `run_e2e` (substituidas por fakes nos testes).

    Os campos seguem a tabela do design; cada um e opcional ate a tarefa que o usa.
    """

    out: Optional[Callable[[str], None]] = None
    ask: Optional[Callable[[str], str]] = None
    check_port: Optional[Callable[[int], bool]] = None
    export_credentials: Optional[Callable[..., Any]] = None
    docker_available: Optional[Callable[[], bool]] = None
    caller_identity: Optional[Callable[[], Any]] = None
    platform_up: Optional[Callable[..., Any]] = None
    platform_down: Optional[Callable[[], Any]] = None
    api: Any = None
    aws: Any = None
    solvers: Optional[Mapping[str, Any]] = None
    clock: Optional[Callable[[], float]] = None
    sleep: Optional[Callable[[float], None]] = None


# ---------------------------------------------------------------------------
# Mascaramento e saneamento
# ---------------------------------------------------------------------------


def mask_credentials(text: str, env: Mapping[str, str]) -> str:
    """Troca valores de credenciais de `env` por `***` (estilo de `start.mask_credentials`)."""
    for name in _CREDENTIAL_VARS:
        value = env.get(name, "")
        if len(value) >= _MIN_SECRET_LEN:
            text = text.replace(value, "***")
    return text


def sanitize(text: str) -> str:
    """Troca caracteres de controle por espaco para a saida nao ser manipulada."""
    return _CONTROL_CHARS.sub(" ", str(text))


# ---------------------------------------------------------------------------
# Funcoes puras
# ---------------------------------------------------------------------------


def parse_module(arg: Optional[str]) -> str:
    """Converte o argumento em `lab-01` ou `lab-02`. Retorna '' se nao for aceito."""
    if not isinstance(arg, str):
        return ""
    return ACCEPTED_MODULES.get(arg, "")


def cost_notice_for(lab_id: str, labs_dir: Optional[str] = None) -> Dict[str, Any]:
    """Le o `cost_notice` do modulo pela mesma fonte da Plataforma (`LabCatalog`)."""
    from app.lab_catalog import LabCatalog

    lab = LabCatalog(labs_dir).get_lab(lab_id)
    if lab is None:
        return {}
    return dict(lab.cost_notice or {})


def format_cost_notice(cost_notice: Optional[Mapping[str, Any]]) -> str:
    """Monta o Aviso de custo a partir do `cost_notice` do catalogo, sem valores em USD."""
    lines = ["Aviso de custo: esta execucao cria recursos reais na sua conta AWS."]
    services = (cost_notice or {}).get("services") or []
    for item in services:
        name = sanitize(item.get("name", ""))
        url = sanitize(item.get("pricing_url", ""))
        lines.append("- %s: %s" % (name, url))
    lines.append(
        "Os valores dependem da Region e do uso; consulte as paginas oficiais de precos."
    )
    return "\n".join(lines)


def compose_env(
    base_env: Mapping[str, str],
    override_file: Optional[os.PathLike] = None,
    compose_file: Optional[os.PathLike] = None,
) -> Dict[str, str]:
    """Ambiente do `docker compose` do e2e: porta 5052 e projeto isolado.

    Copia `base_env`, forca `WORKSHOP_PORT` e `COMPOSE_PROJECT_NAME` e, quando
    `override_file` e informado, define `COMPOSE_FILE` com o compose do repositorio
    seguido do override temporario que troca o volume de progresso.
    """
    env = dict(base_env)
    env["WORKSHOP_PORT"] = str(E2E_PORT)
    env["COMPOSE_PROJECT_NAME"] = E2E_PROJECT
    env.pop("COMPOSE_FILE", None)
    if override_file is not None:
        base = compose_file
        if base is None:
            base = Path(__file__).resolve().parent.parent / "docker-compose.yml"
        env["COMPOSE_FILE"] = os.pathsep.join([str(base), str(override_file)])
        env["COMPOSE_PATH_SEPARATOR"] = os.pathsep
    return env


def progress_override_text(progress_dir: os.PathLike) -> str:
    """Texto do arquivo Compose de override que troca so o volume de progresso."""
    # json.dumps gera uma string YAML valida e escapa o caminho.
    import json

    target = json.dumps("%s:/app/progress" % progress_dir)
    return "services:\n  workshop:\n    volumes:\n      - %s\n" % target


def resolve_exit_code(
    deploy_ok: bool,
    results: Iterable[StepResult],
    leftovers: Iterable[Leftover],
    interrupted: bool = False,
) -> int:
    """Codigo de saida: Sobras (4) tem precedencia, depois interrupcao (130), depois falhas (1)."""
    if list(leftovers):
        return EXIT_LEFTOVERS
    if interrupted:
        return EXIT_INTERRUPTED
    if not deploy_ok or not all(r.passed for r in results):
        return EXIT_FAILED
    return EXIT_OK


NO_LEFTOVERS_MESSAGE = "Nenhuma Sobra encontrada."


def _removal_command(res: Resource, account_id: str) -> str:
    q = shlex.quote
    region = " --region %s" % q(res.region) if res.region else ""
    ident = res.ident
    kind = res.kind
    if kind == "stack":
        return "aws cloudformation delete-stack --stack-name %s%s" % (q(ident), region)
    if kind == "s3-bucket":
        return "aws s3 rb %s --force%s" % (q("s3://" + ident), region)
    if kind == "lambda":
        return "aws lambda delete-function --function-name %s%s" % (q(ident), region)
    if kind == "iam-role":
        return "aws iam delete-role --role-name %s" % q(ident)
    if kind == "log-group":
        return "aws logs delete-log-group --log-group-name %s%s" % (q(ident), region)
    if kind == "glue-database":
        return "aws glue delete-database --name %s%s" % (q(ident), region)
    if kind == "glue-crawler":
        return "aws glue delete-crawler --name %s%s" % (q(ident), region)
    if kind == "s3-access-point":
        return "aws s3control delete-access-point --account-id %s --name %s%s" % (
            q(account_id),
            q(ident),
            region,
        )
    if kind == "log-streams":
        return (
            "aws logs describe-log-streams --log-group-name %s "
            "--log-stream-name-prefix workshop-lab-02-%s "
            "e remova cada stream com aws logs delete-log-stream" % (q(ident), region)
        )
    return "confira e remova manualmente no console ou na CLI"


def format_leftovers(leftovers: Iterable[Leftover], account_id: str = "<conta>") -> str:
    """Relatorio das Sobras: tipo, identificador e comando de remocao manual.

    Sem Sobras, devolve a confirmacao "Nenhuma Sobra encontrada.".
    """
    items = list(leftovers)
    if not items:
        return NO_LEFTOVERS_MESSAGE
    lines = ["Sobras encontradas (%d):" % len(items)]
    for item in items:
        res = item.resource
        status = "" if item.verified else " (nao verificada)"
        lines.append("- %s: %s%s" % (sanitize(res.kind), sanitize(res.ident), status))
        lines.append("    remocao manual: %s" % _removal_command(res, sanitize(account_id)))
    return "\n".join(lines)
