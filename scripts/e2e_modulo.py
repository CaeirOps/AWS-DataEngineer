#!/usr/bin/env python3
"""Teste e2e de um Modulo na conta AWS do executor (manual, fora do CI).

Uso, sempre com o Python principal do repositorio:

    .venv/bin/python scripts/e2e_modulo.py 01
    .venv/bin/python scripts/e2e_modulo.py 02
    .venv/bin/python scripts/e2e_modulo.py --sem-docker 01

Com `--sem-docker` (sandbox do Kiro Web, sem Docker) a Plataforma sobe como processo local
(`app.server:create_app`) so em 127.0.0.1:5052, sem `start.py` nem Docker Compose, e so
credenciais temporarias sao aceitas (ADR-0002): AWS_SESSION_TOKEN com AWS_CREDENTIAL_EXPIRATION,
ou um profile SSO/`aws login`. O container e o gateway ficam para o CI (ADR-0015). O modo Docker
continua sendo o padrao.

Valores aceitos para o modulo: 01, 1, lab-01, 02, 2, lab-02. Um modulo por execucao.

Origem da exigencia de validar antes e depois: o ADR-0011 ("cada pratica pela
trilha CLI com falha antes e acerto depois") e o item 2 da issue #24. Nenhuma
pratica pula a validacao antes da acao.

Este arquivo reune, por enquanto, as funcoes puras e os modelos de dados
(`Resource`, `Ledger`, `StepResult`, `Leftover`, `Deps`, `parse_module`,
`format_resource_plan`, `compose_env`, `resolve_exit_code` e `format_leftovers`)
e os clientes `PlatformApi` (API local da Plataforma) e `AwsAccount` (boto3), alem dos
solvers das praticas (trilha CLI, em boto3): `Solver`, `SolverContext` e `build_solvers`,
e o fluxo `run_e2e` e `main` (pre-condicoes, lista de recursos e confirmacao, Plataforma isolada e deploy)
e o laco `run_steps` (validacao antes da acao, erro de proposito, acao e validacao depois),
alem do Teardown, da conferencia de Sobras, do relatorio e dos codigos de saida.

Compativel com Python 3.9. Nenhuma mensagem pode conter credenciais.
"""
from __future__ import annotations

import os
import re
import shlex
import shutil
import signal
import subprocess
import sys
import tempfile
import time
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

REPO_ROOT = Path(__file__).resolve().parent.parent


def _ensure_repo_on_path() -> None:
    """Permite importar `app`, `start` e `host_credentials` quando o script roda de `scripts/`."""
    root = str(REPO_ROOT)
    if root not in sys.path:
        sys.path.insert(0, root)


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
    platform_refresh: Optional[Callable[[], Any]] = None
    api: Any = None
    aws: Any = None
    solvers: Optional[Mapping[str, Any]] = None
    clock: Optional[Callable[[], float]] = None
    sleep: Optional[Callable[[float], None]] = None
    env: Optional[Mapping[str, str]] = None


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
    _ensure_repo_on_path()
    from app.lab_catalog import LabCatalog

    lab = LabCatalog(labs_dir).get_lab(lab_id)
    if lab is None:
        return {}
    return dict(lab.cost_notice or {})


def format_resource_plan(
    lab_id: str,
    region: str,
    cost_notice: Optional[Mapping[str, Any]],
) -> str:
    """Lista o que o e2e vai criar na conta do executor, sem custo nem links de precos.

    Os servicos vem do `cost_notice` do catalogo (so os nomes). O aviso de custo do
    produto, mostrado ao usuario final, nao muda (ADR-0008).
    """
    lines = ["Esta execucao cria recursos reais na conta AWS do profile ativo."]
    lines.append("Region: %s" % sanitize(region))
    services = (cost_notice or {}).get("services") or []
    names = [sanitize(item.get("name", "")) for item in services]
    if names:
        lines.append("Servicos: %s" % ", ".join(names))
    lines.append("Stack do CloudFormation: %s" % sanitize("workshop-%s" % lab_id))
    outside = FIXED_NAMES.get(lab_id, [])
    if outside:
        lines.append("Recursos criados pelas praticas, fora da stack:")
        for res in outside:
            lines.append("- %s: %s" % (sanitize(res.kind), sanitize(res.ident)))
    if lab_id == "lab-02":
        lines.append(
            "Residuo conhecido: o grupo de logs %s, que o Glue cria e o Teardown nao remove."
            % GLUE_CRAWLER_LOG_GROUP
        )
    lines.append("Ao terminar, o script faz o Teardown e confere se sobrou algo.")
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


# ---------------------------------------------------------------------------
# Plataforma (API HTTP local) e conta AWS
# ---------------------------------------------------------------------------

API_TIMEOUT_SECONDS = 120
_MAX_ERROR_CHARS = 300


class PlatformApiError(RuntimeError):
    """Resposta nao 2xx da Plataforma ou falha de conexao. `status` e 0 sem resposta."""

    def __init__(self, status: int, message: str):
        super().__init__(message)
        self.status = status
        self.message = message


class UnverifiableKind(ValueError):
    """Tipo de recurso sem verificador em `AwsAccount.exists` (conta como Sobra nao verificada)."""


class PlatformApi:
    """Cliente da API da Plataforma isolada do e2e (`127.0.0.1:<porta>`).

    Envia os cabecalhos exigidos pela ADR-0004: `Host` e `Origin` locais na
    porta publicada, `Content-Type: application/json` e `X-Workshop-Request: 1`.
    Nao usa proxy e nao guarda cookies nem credenciais.
    """

    def __init__(
        self,
        port: int = E2E_PORT,
        opener: Any = None,
        timeout: float = API_TIMEOUT_SECONDS,
        env: Optional[Mapping[str, str]] = None,
    ):
        import urllib.request

        self.port = int(port)
        self.timeout = timeout
        self._env = env if env is not None else os.environ
        self._host = "127.0.0.1:%d" % self.port
        self._base = "http://%s" % self._host
        self._opener = opener or urllib.request.build_opener(urllib.request.ProxyHandler({}))

    def _headers(self) -> Dict[str, str]:
        return {
            "Host": self._host,
            "Origin": self._base,
            "Content-Type": "application/json",
            "X-Workshop-Request": "1",
            "Accept": "application/json",
        }

    def _request(
        self, method: str, path: str, body: Optional[Mapping[str, Any]] = None
    ) -> Dict[str, Any]:
        import json
        import urllib.error
        import urllib.request

        data = json.dumps(body if body is not None else {}).encode("utf-8") if method == "POST" else None
        req = urllib.request.Request(
            self._base + path, data=data, headers=self._headers(), method=method
        )
        try:
            with self._opener.open(req, timeout=self.timeout) as resp:
                raw = resp.read()
        except urllib.error.HTTPError as exc:
            raw_err = b""
            try:
                raw_err = exc.read()
            except Exception:  # noqa: BLE001 - corpo ilegivel nao muda o erro
                pass
            raise PlatformApiError(exc.code, self._error_message(exc.code, raw_err)) from None
        except (urllib.error.URLError, OSError) as exc:
            reason = getattr(exc, "reason", exc)
            msg = mask_credentials(sanitize("Falha de conexao com a Plataforma: %s" % reason), self._env)
            raise PlatformApiError(0, msg) from None
        try:
            payload = json.loads(raw.decode("utf-8")) if raw else {}
        except (ValueError, UnicodeDecodeError):
            raise PlatformApiError(0, "Resposta da Plataforma nao e JSON valido.") from None
        if not isinstance(payload, dict):
            raise PlatformApiError(0, "Resposta da Plataforma inesperada.")
        return payload

    def _error_message(self, status: int, raw: bytes) -> str:
        import json

        detail = ""
        try:
            data = json.loads(raw.decode("utf-8"))
            if isinstance(data, dict):
                detail = str(data.get("error") or data.get("message") or "")
        except (ValueError, UnicodeDecodeError):
            pass
        text = "Plataforma respondeu HTTP %d" % status
        if detail:
            text += ": " + detail
        return mask_credentials(sanitize(text)[:_MAX_ERROR_CHARS], self._env)

    # Rotas -----------------------------------------------------------------

    def deploy(self, lab_id: str) -> Dict[str, Any]:
        return self._request("POST", "/api/deploy/%s" % lab_id)

    def stack_status(self, lab_id: str) -> Optional[Dict[str, Any]]:
        """Status da stack, ou `None` quando a Plataforma responde 404 (stack inexistente)."""
        try:
            return self._request("GET", "/api/stack-status/%s" % lab_id)
        except PlatformApiError as exc:
            if exc.status == 404:
                return None
            raise

    def validate(
        self, lab_id: str, step_id: str, context: Optional[Mapping[str, Any]] = None
    ) -> Dict[str, Any]:
        """Resultado do validador: `passed`, `message` e `hint` (campos extras sao ignorados)."""
        body: Dict[str, Any] = {"context": dict(context)} if context else {}
        data = self._request("POST", "/api/validate/%s/%s" % (lab_id, step_id), body)
        return {
            "passed": data.get("passed") is True,
            "message": str(data.get("message") or ""),
            "hint": str(data.get("hint") or ""),
        }

    def teardown(self, lab_id: str) -> Dict[str, Any]:
        return self._request("POST", "/api/teardown/%s" % lab_id, {"confirm": True})

    def session(self) -> Dict[str, Any]:
        return self._request("GET", "/api/session")

    def lab(self, lab_id: str) -> Dict[str, Any]:
        return self._request("GET", "/api/labs/%s" % lab_id)


# Tipos de recurso dos `stack.yaml` e o `kind` que os verifica. `None` significa que o
# tipo desaparece junto com o recurso pai e usa o verificador dele.
CFN_TYPE_KINDS: Dict[str, Optional[str]] = {
    "AWS::S3::Bucket": "s3-bucket",
    "AWS::S3::BucketPolicy": None,
    "AWS::Logs::LogGroup": "log-group",
    "AWS::IAM::Role": "iam-role",
    "AWS::Lambda::Function": "lambda",
    "AWS::Glue::Database": "glue-database",
    "Custom::DadosFicticios": None,
}

# Nomes fixos que as praticas criam fora da stack (checagem previa de propriedade).
FIXED_NAMES: Dict[str, List[Resource]] = {
    "lab-01": [Resource("s3-access-point", "analytics")],
    "lab-02": [
        Resource("glue-crawler", "workshop-lab-02-pedidos"),
        Resource("glue-crawler", "workshop-lab-02-fontes"),
    ],
}

GLUE_CRAWLER_LOG_GROUP = "/aws-glue/crawlers"
LOG_STREAM_PREFIX = "workshop-lab-02-"
_VERIFIED_KINDS = (
    "stack",
    "s3-bucket",
    "lambda",
    "iam-role",
    "log-group",
    "glue-database",
    "glue-crawler",
    "s3-access-point",
    "log-streams",
)
_NOT_FOUND_CODES = frozenset(
    {
        "404",
        "NoSuchBucket",
        "NotFound",
        "ResourceNotFoundException",
        "NoSuchEntity",
        "EntityNotFoundException",
        "NoSuchAccessPoint",
    }
)


def _error_code(exc: Exception) -> str:
    response = getattr(exc, "response", None) or {}
    return str((response.get("Error") or {}).get("Code", ""))


class AwsAccount:
    """Consultas e remocoes na conta AWS pelo boto3 do host.

    A Region e a de `AWS_DEFAULT_REGION` (padrao `us-east-1`), a mesma que os
    validadores usam no container. `delete` so remove itens do Ledger.
    """

    def __init__(
        self,
        session: Any = None,
        region: Optional[str] = None,
        env: Optional[Mapping[str, str]] = None,
        credentials: Optional[Callable[[], Any]] = None,
    ):
        self._env = env if env is not None else os.environ
        # Com `credentials`, o host usa exatamente essas credenciais (modo --sem-docker com
        # chaves no ambiente) e ignora AWS_PROFILE.
        self._credentials = credentials
        self.region = region or self._env.get("AWS_DEFAULT_REGION") or "us-east-1"
        self._session = session
        self._clients: Dict[str, Any] = {}
        self._account_id: Optional[str] = None

    # Infraestrutura --------------------------------------------------------

    def _boto_session(self) -> Any:
        if self._session is None:
            import boto3

            if self._credentials is not None:
                creds = self._credentials()
                self._session = boto3.Session(
                    aws_access_key_id=creds.access_key_id,
                    aws_secret_access_key=creds.secret_access_key,
                    aws_session_token=creds.session_token,
                    region_name=self.region,
                )
                return self._session
            profile = self._env.get("AWS_PROFILE") or None
            self._session = boto3.Session(profile_name=profile, region_name=self.region)
        return self._session

    def _client(self, service: str) -> Any:
        if service not in self._clients:
            self._clients[service] = self._boto_session().client(service, region_name=self.region)
        return self._clients[service]

    def client(self, service: str) -> Any:
        """Cliente boto3 do host na Region do e2e (usado pelos solvers)."""
        return self._client(service)

    def account_id(self) -> str:
        if self._account_id is None:
            self._account_id = self._client("sts").get_caller_identity()["Account"]
        return self._account_id

    @staticmethod
    def stack_name(lab_id: str) -> str:
        return "workshop-%s" % lab_id

    def _region_of(self, resource: Resource) -> str:
        return resource.region or self.region

    # Leitura ---------------------------------------------------------------

    def stack_resources(self, lab_id: str) -> List[Resource]:
        """Snapshot da stack: recursos com verificador, pelo tipo e id fisico.

        Devolve lista vazia se a stack nao existe. Tipos sem mapeamento viram
        `Resource(kind="cfn:<tipo>")`, que `exists` trata como nao verificavel.
        """
        cfn = self._client("cloudformation")
        found: List[Resource] = []
        try:
            paginator = cfn.get_paginator("list_stack_resources")
            for page in paginator.paginate(StackName=self.stack_name(lab_id)):
                for item in page.get("StackResourceSummaries", []):
                    rtype = item.get("ResourceType", "")
                    if item.get("ResourceStatus") == "DELETE_COMPLETE":
                        continue
                    physical = item.get("PhysicalResourceId") or ""
                    if rtype in CFN_TYPE_KINDS:
                        kind = CFN_TYPE_KINDS[rtype]
                        if kind is None or not physical:
                            continue
                        found.append(Resource(kind, physical, self.region))
                    else:
                        found.append(Resource("cfn:%s" % rtype, physical, self.region))
        except Exception as exc:  # noqa: BLE001 - so a ausencia da stack e esperada
            if _error_code(exc) == "ValidationError" or "does not exist" in str(exc):
                return []
            raise
        return found

    def exists(self, resource: Resource) -> bool:
        """Diz se o recurso ainda existe. Levanta `UnverifiableKind` para tipo sem verificador."""
        kind = resource.kind
        if kind not in _VERIFIED_KINDS:
            raise UnverifiableKind("Tipo sem verificador: %s" % sanitize(kind))
        ident = resource.ident
        try:
            if kind == "stack":
                stack = self._client("cloudformation").describe_stacks(StackName=ident)["Stacks"][0]
                return stack.get("StackStatus") != "DELETE_COMPLETE"
            if kind == "s3-bucket":
                self._client("s3").head_bucket(Bucket=ident)
                return True
            if kind == "lambda":
                self._client("lambda").get_function(FunctionName=ident)
                return True
            if kind == "iam-role":
                self._client("iam").get_role(RoleName=ident)
                return True
            if kind == "log-group":
                pages = self._client("logs").get_paginator("describe_log_groups")
                for page in pages.paginate(logGroupNamePrefix=ident):
                    if any(g.get("logGroupName") == ident for g in page.get("logGroups", [])):
                        return True
                return False
            if kind == "glue-database":
                self._client("glue").get_database(Name=ident)
                return True
            if kind == "glue-crawler":
                self._client("glue").get_crawler(Name=ident)
                return True
            if kind == "s3-access-point":
                self._client("s3control").get_access_point(AccountId=self.account_id(), Name=ident)
                return True
            # log-streams: ha algum stream do modulo no grupo?
            return bool(self._log_stream_names(ident))
        except Exception as exc:  # noqa: BLE001 - classificado pelo codigo de erro
            code = _error_code(exc)
            if code in _NOT_FOUND_CODES:
                return False
            if kind == "stack" and (code == "ValidationError" or "does not exist" in str(exc)):
                return False
            raise

    def _log_stream_names(self, group: str) -> List[str]:
        logs = self._client("logs")
        names: List[str] = []
        try:
            pages = logs.get_paginator("describe_log_streams")
            for page in pages.paginate(logGroupName=group, logStreamNamePrefix=LOG_STREAM_PREFIX):
                names.extend(s["logStreamName"] for s in page.get("logStreams", []))
        except Exception as exc:  # noqa: BLE001
            if _error_code(exc) == "ResourceNotFoundException":
                return []
            raise
        return names

    def preexisting(self, lab_id: str) -> List[Resource]:
        """Itens com os nomes fixos do modulo que ja existem na conta (a execucao recusa)."""
        candidates = [Resource("stack", self.stack_name(lab_id), self.region)]
        candidates.extend(
            Resource(r.kind, r.ident, self.region) for r in FIXED_NAMES.get(lab_id, [])
        )
        return [item for item in candidates if self.exists(item)]

    # Remocao ---------------------------------------------------------------

    def delete(self, resource: Resource, ledger: Ledger) -> bool:
        """Remove um item que a execucao criou. Recusa (ValueError) o que nao esta no Ledger.

        Devolve `True` se removeu e `False` se o item ja nao existia.
        """
        if resource not in ledger:
            raise ValueError("Recusado: o item nao esta no Ledger da execucao.")
        kind = resource.kind
        ident = resource.ident
        try:
            if kind == "s3-bucket":
                self._empty_bucket(ident)
                self._client("s3").delete_bucket(Bucket=ident)
            elif kind == "lambda":
                self._client("lambda").delete_function(FunctionName=ident)
            elif kind == "iam-role":
                self._delete_role(ident)
            elif kind == "log-group":
                self._client("logs").delete_log_group(logGroupName=ident)
            elif kind == "glue-database":
                self._client("glue").delete_database(Name=ident)
            elif kind == "glue-crawler":
                self._delete_crawler(ident)
            elif kind == "s3-access-point":
                self._client("s3control").delete_access_point(
                    AccountId=self.account_id(), Name=ident
                )
            elif kind == "log-streams":
                logs = self._client("logs")
                for name in self._log_stream_names(ident):
                    logs.delete_log_stream(logGroupName=ident, logStreamName=name)
            else:
                raise UnverifiableKind("Tipo sem remocao direta: %s" % sanitize(kind))
        except UnverifiableKind:
            raise
        except Exception as exc:  # noqa: BLE001
            if _error_code(exc) in _NOT_FOUND_CODES:
                return False
            raise
        return True

    def _empty_bucket(self, bucket: str) -> None:
        s3 = self._client("s3")
        while True:
            page = s3.list_object_versions(Bucket=bucket, MaxKeys=1000)
            items = [
                {"Key": v["Key"], "VersionId": v["VersionId"]}
                for v in list(page.get("Versions", [])) + list(page.get("DeleteMarkers", []))
            ]
            if not items:
                return
            s3.delete_objects(Bucket=bucket, Delete={"Objects": items, "Quiet": True})

    def _delete_role(self, role: str) -> None:
        iam = self._client("iam")
        for name in iam.list_role_policies(RoleName=role).get("PolicyNames", []):
            iam.delete_role_policy(RoleName=role, PolicyName=name)
        for pol in iam.list_attached_role_policies(RoleName=role).get("AttachedPolicies", []):
            iam.detach_role_policy(RoleName=role, PolicyArn=pol["PolicyArn"])
        iam.delete_role(RoleName=role)

    def _delete_crawler(self, name: str) -> None:
        glue = self._client("glue")
        state = glue.get_crawler(Name=name).get("Crawler", {}).get("State")
        if state == "RUNNING":
            try:
                glue.stop_crawler(Name=name)
            except Exception as exc:  # noqa: BLE001
                if _error_code(exc) != "CrawlerNotRunningException":
                    raise
        glue.delete_crawler(Name=name)


# ---------------------------------------------------------------------------
# Solvers das praticas (trilha CLI, em boto3)
# ---------------------------------------------------------------------------
#
# Cada solver e a "solucao de referencia" de uma pratica. Quando um `scenario.md`
# ou um `cli.md` mudar, o solver correspondente precisa mudar junto: o e2e detecta
# o descompasso, porque o validador reprovaria.
#
# O `step-15` do Modulo 01 (replicacao entre Regions) fica de fora: a pratica e
# opcional, gera custo e usa duas Regions (ADR-0014).

NOVA_DATA_LAB01 = "2026-03-11"
CLIENTE_EXCLUIDO = "clientes/cliente-0042.json"
ACCESS_POINT_NAME = "analytics"
LAB01_FUNCTION = "workshop-lab-01-indexador"
NOTIFICATION_WAIT_SECONDS = 60
CRAWLER_POLL_SECONDS = 10
CRAWLER_TIMEOUT_SECONDS = 600

LAB02_DATABASE = "workshop-lab-02-anycompany"
LAB02_CRAWLER_PEDIDOS = "workshop-lab-02-pedidos"
LAB02_CRAWLER_FONTES = "workshop-lab-02-fontes"
LAB02_NOVA_PARTICAO = "2026-03-11"
LAB02_ESTOQUE_KEY = "fornecedores/estoque-2026-03-10.csv"
LAB02_ESTOQUE_CSV = (
    "sku,descricao,quantidade,preco,categoria\n"
    "CAM-050,Meia esportiva,60,9.90,moda\n"
    "CAL-009,Bermuda,25,79.90,moda\n"
    "TEN-014,Tenis corrida,18,299.90,calcados\n"
)


class SolverError(RuntimeError):
    """Falha de um solver (por exemplo, crawler que nao terminou com sucesso)."""


@dataclass
class SolverContext:
    """O que um solver precisa: a conta (boto3 do host), o Ledger e a espera.

    Nenhum solver imprime credenciais. Todo recurso criado fora da stack entra no
    `ledger` logo depois de criado.
    """

    aws: Any
    ledger: Ledger
    lab_id: str
    sleep: Callable[[float], None] = time.sleep
    clock: Callable[[], float] = time.monotonic

    @property
    def region(self) -> str:
        return self.aws.region

    @property
    def account(self) -> str:
        return self.aws.account_id()

    def client(self, service: str) -> Any:
        return self.aws.client(service)

    # Nomes seguem os templates `labs/<lab>/cloudformation/stack.yaml`.
    @property
    def raw_bucket(self) -> str:
        return "workshop-lab-01-raw-%s-%s" % (self.account, self.region)

    @property
    def curated_bucket(self) -> str:
        return "workshop-lab-01-curated-%s-%s" % (self.account, self.region)

    @property
    def lab02_bucket(self) -> str:
        return "workshop-lab-02-dados-%s-%s" % (self.account, self.region)

    @property
    def lab02_role_arn(self) -> str:
        return "arn:aws:iam::%s:role/workshop-lab-02-crawler-%s" % (self.account, self.region)


@dataclass(frozen=True)
class Solver:
    """Solucao de referencia de uma pratica.

    `act` executa a pratica correta e e idempotente em relacao ao que `wrong` deixa
    na conta. `wrong` e o erro de proposito, declarado so quando o validador tem um
    ramo de erro explicito para ele: depois de `wrong`, o validador precisa reprovar;
    depois de `act`, precisa aprovar.
    """

    step_id: str
    act: Callable[[SolverContext], None]
    wrong: Optional[Callable[[SolverContext], None]] = None
    wrong_description: str = ""


def _code_of(exc: Exception) -> str:
    return _error_code(exc)


# --- Modulo 01 -------------------------------------------------------------


def _list_keys(s3: Any, bucket: str, prefix: str) -> List[str]:
    keys: List[str] = []
    for page in s3.get_paginator("list_objects_v2").paginate(Bucket=bucket, Prefix=prefix):
        keys.extend(o["Key"] for o in page.get("Contents", []))
    return keys


def _entrada_destination(key: str) -> str:
    """Destino de um objeto de `entrada/`, como em `cli.md` do step 04."""
    name = key.split("/", 1)[1]
    if re.fullmatch(r"pedidos-\d{4}-\d{2}-\d{2}\.csv", name):
        day = name[len("pedidos-") : -len(".csv")]
        return "pedidos/dt=%s/%s" % (day, name)
    if re.fullmatch(r"cliente-\d+\.json", name):
        return "clientes/%s" % name
    raise SolverError("Objeto inesperado em entrada/: %s" % sanitize(name))


def _organizar(ctx: SolverContext, delete_origin: bool) -> None:
    s3 = ctx.client("s3")
    bucket = ctx.raw_bucket
    for key in _list_keys(s3, bucket, "entrada/"):
        if key.endswith("/"):
            continue
        s3.copy_object(
            Bucket=bucket, Key=_entrada_destination(key), CopySource={"Bucket": bucket, "Key": key}
        )
        if delete_origin:
            s3.delete_object(Bucket=bucket, Key=key)


def lab01_step04(ctx: SolverContext) -> None:
    """`aws s3 mv` de cada arquivo de entrada/ para a particao ou para clientes/."""
    _organizar(ctx, delete_origin=True)


def lab01_step04_wrong(ctx: SolverContext) -> None:
    """Copia em vez de mover: entrada/ continua com objetos."""
    _organizar(ctx, delete_origin=False)


def lab01_step06(ctx: SolverContext) -> None:
    ctx.client("s3").put_bucket_versioning(
        Bucket=ctx.raw_bucket, VersioningConfiguration={"Status": "Enabled"}
    )


def lab01_step06_wrong(ctx: SolverContext) -> None:
    """Ativa e depois suspende: o validador reprova o estado Suspended."""
    s3 = ctx.client("s3")
    s3.put_bucket_versioning(Bucket=ctx.raw_bucket, VersioningConfiguration={"Status": "Enabled"})
    s3.put_bucket_versioning(Bucket=ctx.raw_bucket, VersioningConfiguration={"Status": "Suspended"})


def _lifecycle_rule(prefix: str) -> Dict[str, Any]:
    return {
        "ID": "pedidos-retencao",
        "Status": "Enabled",
        "Filter": {"Prefix": prefix},
        "Transitions": [
            {"Days": 30, "StorageClass": "STANDARD_IA"},
            {"Days": 90, "StorageClass": "GLACIER_IR"},
        ],
        "Expiration": {"Days": 365},
        "NoncurrentVersionExpiration": {"NoncurrentDays": 30},
    }


def lab01_step08(ctx: SolverContext) -> None:
    ctx.client("s3").put_bucket_lifecycle_configuration(
        Bucket=ctx.raw_bucket, LifecycleConfiguration={"Rules": [_lifecycle_rule("pedidos/")]}
    )


def lab01_step08_wrong(ctx: SolverContext) -> None:
    """Regra com o prefixo errado (sem a barra final de pedidos/)."""
    ctx.client("s3").put_bucket_lifecycle_configuration(
        Bucket=ctx.raw_bucket, LifecycleConfiguration={"Rules": [_lifecycle_rule("pedidos")]}
    )


def _allow_s3_invoke(ctx: SolverContext) -> None:
    try:
        ctx.client("lambda").add_permission(
            FunctionName=LAB01_FUNCTION,
            StatementId="s3-raw-pedidos",
            Action="lambda:InvokeFunction",
            Principal="s3.amazonaws.com",
            SourceArn="arn:aws:s3:::%s" % ctx.raw_bucket,
            SourceAccount=ctx.account,
        )
    except Exception as exc:  # noqa: BLE001 - so o conflito (ja existe) e aceito
        if _code_of(exc) != "ResourceConflictException":
            raise


def _put_notification(ctx: SolverContext, with_filter: bool) -> None:
    fn_arn = ctx.client("lambda").get_function(FunctionName=LAB01_FUNCTION)["Configuration"][
        "FunctionArn"
    ]
    config: Dict[str, Any] = {
        "Id": "pedidos-csv",
        "LambdaFunctionArn": fn_arn,
        "Events": ["s3:ObjectCreated:*"],
    }
    if with_filter:
        config["Filter"] = {
            "Key": {
                "FilterRules": [
                    {"Name": "prefix", "Value": "pedidos/"},
                    {"Name": "suffix", "Value": ".csv"},
                ]
            }
        }
    ctx.client("s3").put_bucket_notification_configuration(
        Bucket=ctx.raw_bucket, NotificationConfiguration={"LambdaFunctionConfigurations": [config]}
    )


def lab01_step10(ctx: SolverContext) -> None:
    """Permissao, notificacao com filtros e copia de dt=2026-03-10 para dt=2026-03-11."""
    _allow_s3_invoke(ctx)
    _put_notification(ctx, with_filter=True)
    # O S3 leva um tempo para aplicar a notificacao; um arquivo copiado antes nao gera evento.
    ctx.sleep(NOTIFICATION_WAIT_SECONDS)
    ctx.client("s3").copy_object(
        Bucket=ctx.raw_bucket,
        Key="pedidos/dt=%s/pedidos-%s.csv" % (NOVA_DATA_LAB01, NOVA_DATA_LAB01),
        CopySource={
            "Bucket": ctx.raw_bucket,
            "Key": "pedidos/dt=2026-03-10/pedidos-2026-03-10.csv",
        },
    )


def lab01_step10_wrong(ctx: SolverContext) -> None:
    """Notificacao sem o filtro de prefixo e sufixo."""
    _allow_s3_invoke(ctx)
    _put_notification(ctx, with_filter=False)


def lab01_step12_wrong(ctx: SolverContext) -> None:
    """Exclusao sem versao: so cria um delete marker."""
    ctx.client("s3").delete_object(Bucket=ctx.raw_bucket, Key=CLIENTE_EXCLUIDO)


def lab01_step12(ctx: SolverContext) -> None:
    """Apaga cada versao e cada delete marker de clientes/cliente-0042.json, pelo VersionId."""
    s3 = ctx.client("s3")
    bucket = ctx.raw_bucket
    for page in s3.get_paginator("list_object_versions").paginate(
        Bucket=bucket, Prefix=CLIENTE_EXCLUIDO
    ):
        items = list(page.get("Versions", [])) + list(page.get("DeleteMarkers", []))
        for item in items:
            if item["Key"] != CLIENTE_EXCLUIDO:  # --prefix pega qualquer chave que comece igual
                continue
            s3.delete_object(Bucket=bucket, Key=item["Key"], VersionId=item["VersionId"])


def _ensure_access_point(ctx: SolverContext) -> None:
    s3c = ctx.client("s3control")
    try:
        s3c.get_access_point(AccountId=ctx.account, Name=ACCESS_POINT_NAME)
        return
    except Exception as exc:  # noqa: BLE001
        if _code_of(exc) not in ("NoSuchAccessPoint", "NotFound", "404"):
            raise
    s3c.create_access_point(
        AccountId=ctx.account,
        Name=ACCESS_POINT_NAME,
        Bucket=ctx.curated_bucket,
    )
    ctx.ledger.add(Resource("s3-access-point", ACCESS_POINT_NAME, ctx.region))


def _put_access_point_policy(ctx: SolverContext, action: str) -> None:
    import json

    analista = "arn:aws:iam::%s:role/workshop-lab-01-analista-%s" % (ctx.account, ctx.region)
    ap_arn = "arn:aws:s3:%s:%s:accesspoint/%s" % (ctx.region, ctx.account, ACCESS_POINT_NAME)
    policy = {
        "Version": "2012-10-17",
        "Statement": [
            {
                "Sid": "AnalistaLeResumos",
                "Effect": "Allow",
                "Principal": {"AWS": analista},
                "Action": action,
                "Resource": "%s/object/resumos/*" % ap_arn,
            }
        ],
    }
    ctx.client("s3control").put_access_point_policy(
        AccountId=ctx.account, Name=ACCESS_POINT_NAME, Policy=json.dumps(policy)
    )


def lab01_step14(ctx: SolverContext) -> None:
    """Access Point `analytics` no bucket curated, com s3:GetObject so em resumos/*."""
    _ensure_access_point(ctx)
    _put_access_point_policy(ctx, "s3:GetObject")


def lab01_step14_wrong(ctx: SolverContext) -> None:
    """Politica que tambem permite escrita (s3:PutObject)."""
    _ensure_access_point(ctx)
    _put_access_point_policy(ctx, "s3:PutObject")


# --- Modulo 02 -------------------------------------------------------------


def _crawler_exists(glue: Any, name: str) -> bool:
    try:
        glue.get_crawler(Name=name)
        return True
    except Exception as exc:  # noqa: BLE001
        if _code_of(exc) == "EntityNotFoundException":
            return False
        raise


def _register_crawler(ctx: SolverContext, name: str) -> None:
    ctx.ledger.add(Resource("glue-crawler", name, ctx.region))
    # Cada execucao de crawler grava streams em /aws-glue/crawlers (residual documentado).
    ctx.ledger.add(Resource("log-streams", GLUE_CRAWLER_LOG_GROUP, ctx.region))


def _run_crawler(ctx: SolverContext, name: str) -> None:
    glue = ctx.client("glue")
    glue.start_crawler(Name=name)
    start = ctx.clock()
    while True:
        crawler = glue.get_crawler(Name=name)["Crawler"]
        if crawler.get("State") == "READY":
            break
        if ctx.clock() - start > CRAWLER_TIMEOUT_SECONDS:
            raise SolverError("O crawler %s nao voltou a READY a tempo." % name)
        ctx.sleep(CRAWLER_POLL_SECONDS)
    status = (crawler.get("LastCrawl") or {}).get("Status")
    if status != "SUCCEEDED":
        raise SolverError(
            "A execucao do crawler %s terminou com status %s." % (name, sanitize(str(status)))
        )


def _pedidos_target(ctx: SolverContext, whole_bucket: bool = False) -> Dict[str, Any]:
    path = "s3://%s/" % ctx.lab02_bucket if whole_bucket else "s3://%s/pedidos/" % ctx.lab02_bucket
    return {"S3Targets": [{"Path": path}]}


def _upsert_pedidos_crawler(ctx: SolverContext, whole_bucket: bool) -> None:
    glue = ctx.client("glue")
    targets = _pedidos_target(ctx, whole_bucket)
    if _crawler_exists(glue, LAB02_CRAWLER_PEDIDOS):
        glue.update_crawler(Name=LAB02_CRAWLER_PEDIDOS, Targets=targets)
        return
    glue.create_crawler(
        Name=LAB02_CRAWLER_PEDIDOS,
        Role=ctx.lab02_role_arn,
        DatabaseName=LAB02_DATABASE,
        Targets=targets,
    )
    _register_crawler(ctx, LAB02_CRAWLER_PEDIDOS)


def lab02_step04(ctx: SolverContext) -> None:
    _upsert_pedidos_crawler(ctx, whole_bucket=False)
    _run_crawler(ctx, LAB02_CRAWLER_PEDIDOS)


def lab02_step04_wrong(ctx: SolverContext) -> None:
    """Crawler apontando para o bucket inteiro, e nao para pedidos/ (nao executa)."""
    _upsert_pedidos_crawler(ctx, whole_bucket=True)


def _fontes_targets(ctx: SolverContext) -> Dict[str, Any]:
    return {
        "S3Targets": [
            {"Path": "s3://%s/%s/" % (ctx.lab02_bucket, folder)}
            for folder in ("pedidos", "clientes", "fornecedores")
        ]
    }


def _upsert_fontes_crawler(ctx: SolverContext, table_prefix: str) -> None:
    glue = ctx.client("glue")
    fields: Dict[str, Any] = {
        "Name": LAB02_CRAWLER_FONTES,
        "Role": ctx.lab02_role_arn,
        "DatabaseName": LAB02_DATABASE,
        "TablePrefix": table_prefix,
        "Targets": _fontes_targets(ctx),
        "Schedule": "cron(0 6 * * ? *)",
        "SchemaChangePolicy": {"UpdateBehavior": "LOG", "DeleteBehavior": "LOG"},
    }
    if _crawler_exists(glue, LAB02_CRAWLER_FONTES):
        glue.update_crawler(**fields)
        return
    glue.create_crawler(**fields)
    _register_crawler(ctx, LAB02_CRAWLER_FONTES)


def lab02_step06(ctx: SolverContext) -> None:
    _upsert_fontes_crawler(ctx, "raw_")
    _run_crawler(ctx, LAB02_CRAWLER_FONTES)


def lab02_step06_wrong(ctx: SolverContext) -> None:
    """Crawler sem o prefixo de tabela raw_ (nao executa)."""
    _upsert_fontes_crawler(ctx, "")


def _register_partition(ctx: SolverContext, location_day: str) -> None:
    """Registra a particao dt=2026-03-11 apontando para a pasta de `location_day`."""
    glue = ctx.client("glue")
    base = glue.get_partition(
        DatabaseName=LAB02_DATABASE, TableName="pedidos", PartitionValues=["2026-03-10"]
    )["Partition"]["StorageDescriptor"]
    sd = dict(base)
    sd["Location"] = "s3://%s/pedidos/dt=%s/" % (ctx.lab02_bucket, location_day)
    # Se a particao ja existe (por exemplo, apos o erro de proposito), recria com a localizacao certa.
    try:
        glue.delete_partition(
            DatabaseName=LAB02_DATABASE, TableName="pedidos", PartitionValues=[LAB02_NOVA_PARTICAO]
        )
    except Exception as exc:  # noqa: BLE001
        if _code_of(exc) != "EntityNotFoundException":
            raise
    result = glue.batch_create_partition(
        DatabaseName=LAB02_DATABASE,
        TableName="pedidos",
        PartitionInputList=[{"Values": [LAB02_NOVA_PARTICAO], "StorageDescriptor": sd}],
    )
    if result.get("Errors"):
        raise SolverError("batch-create-partition devolveu erros: %s" % sanitize(str(result["Errors"])))


def _copy_new_partition_file(ctx: SolverContext) -> None:
    bucket = ctx.lab02_bucket
    ctx.client("s3").copy_object(
        Bucket=bucket,
        Key="pedidos/dt=%s/pedidos-%s.csv" % (LAB02_NOVA_PARTICAO, LAB02_NOVA_PARTICAO),
        CopySource={"Bucket": bucket, "Key": "pedidos/dt=2026-03-10/pedidos-2026-03-10.csv"},
    )


def lab02_step08(ctx: SolverContext) -> None:
    _copy_new_partition_file(ctx)
    _register_partition(ctx, LAB02_NOVA_PARTICAO)


def lab02_step08_wrong(ctx: SolverContext) -> None:
    """Particao nova apontando para a pasta de dt=2026-03-10 (localizacao errada)."""
    _copy_new_partition_file(ctx)
    _register_partition(ctx, "2026-03-10")


def lab02_step11(ctx: SolverContext) -> None:
    """Envia o arquivo com a coluna nova, executa com LOG, muda a politica e executa de novo."""
    glue = ctx.client("glue")
    ctx.client("s3").put_object(
        Bucket=ctx.lab02_bucket,
        Key=LAB02_ESTOQUE_KEY,
        Body=LAB02_ESTOQUE_CSV.encode("utf-8"),
    )
    _run_crawler(ctx, LAB02_CRAWLER_FONTES)
    glue.update_crawler(
        Name=LAB02_CRAWLER_FONTES,
        SchemaChangePolicy={"UpdateBehavior": "UPDATE_IN_DATABASE", "DeleteBehavior": "LOG"},
    )
    _run_crawler(ctx, LAB02_CRAWLER_FONTES)


def lab02_step11_wrong(ctx: SolverContext) -> None:
    """Politica que apaga tabelas do catalogo (DELETE_FROM_DATABASE); nao executa o crawler."""
    ctx.client("glue").update_crawler(
        Name=LAB02_CRAWLER_FONTES,
        SchemaChangePolicy={
            "UpdateBehavior": "UPDATE_IN_DATABASE",
            "DeleteBehavior": "DELETE_FROM_DATABASE",
        },
    )


# --- Registro ----------------------------------------------------------------

# Erros de proposito: so onde o validador tem um ramo de erro explicito para a variante.
# Modulo 01: step-04 (entrada/ nao vazia), step-06 (Suspended), step-08 (prefixo),
# step-10 (filtro da notificacao), step-12 (so delete marker) e step-14 (escrita).
# Modulo 02: step-04 (alvo do crawler), step-06 (prefixo de tabela), step-08 (localizacao
# da particao) e step-11 (DeleteBehavior).
_LAB01_SOLVERS = (
    Solver("step-04", lab01_step04, lab01_step04_wrong, "copiar em vez de mover (entrada/ nao fica vazio)"),
    Solver("step-06", lab01_step06, lab01_step06_wrong, "versionamento suspenso"),
    Solver("step-08", lab01_step08, lab01_step08_wrong, "regra de Lifecycle com o prefixo errado"),
    Solver("step-10", lab01_step10, lab01_step10_wrong, "notificacao sem filtro de prefixo e sufixo"),
    Solver("step-12", lab01_step12, lab01_step12_wrong, "excluir sem versao (so delete marker)"),
    Solver("step-14", lab01_step14, lab01_step14_wrong, "politica do Access Point com escrita"),
)

_LAB02_SOLVERS = (
    Solver("step-04", lab02_step04, lab02_step04_wrong, "crawler com alvo no bucket inteiro"),
    Solver("step-06", lab02_step06, lab02_step06_wrong, "crawler sem o prefixo de tabela raw_"),
    Solver("step-08", lab02_step08, lab02_step08_wrong, "particao com localizacao errada"),
    Solver("step-11", lab02_step11, lab02_step11_wrong, "DeleteBehavior DELETE_FROM_DATABASE"),
)

_SOLVERS_BY_LAB: Dict[str, Any] = {"lab-01": _LAB01_SOLVERS, "lab-02": _LAB02_SOLVERS}


def build_solvers(lab_id: str) -> Dict[str, Solver]:
    """Mapa step_id para `Solver` do modulo, na ordem do metadata. Vazio para modulo desconhecido.

    O `step-15` do Modulo 01 nao esta no mapa (pratica opcional, fora do e2e).
    """
    return {s.step_id: s for s in _SOLVERS_BY_LAB.get(lab_id, ())}


# ---------------------------------------------------------------------------
# Orquestracao: pre-condicoes, lista de recursos e confirmacao, Plataforma isolada e deploy
# ---------------------------------------------------------------------------

SEM_DOCKER_FLAG = "--sem-docker"
USAGE = "Uso: .venv/bin/python scripts/e2e_modulo.py [--sem-docker] 01|02"
CONFIRM_ANSWER = "sim"
DEPLOY_POLL_SECONDS = 10
DEPLOY_TIMEOUT_SECONDS = 20 * 60
DOCKER_TIMEOUT_SECONDS = 30
COMPOSE_DOWN_TIMEOUT_SECONDS = 300
CREDENTIALS_HINT = (
    "Use credenciais temporarias: AWS IAM Identity Center (SSO), com "
    "`aws sso login --profile <profile>`, ou `aws login`."
)


@dataclass
class E2EContext:
    """Estado compartilhado entre as etapas de `run_e2e` (usado tambem pelas tasks seguintes)."""

    lab_id: str
    deps: Deps
    ledger: Ledger
    account_id: str = ""
    region: str = ""
    teardown_ok: Optional[bool] = None

    def say(self, text: str) -> None:
        _say(self.deps, text)

    def sleep(self, seconds: float) -> None:
        (self.deps.sleep or time.sleep)(seconds)

    def now(self) -> float:
        return (self.deps.clock or time.monotonic)()


def _say(deps: Deps, text: str) -> None:
    """Imprime `text` com os valores de credenciais do ambiente mascarados."""
    text = mask_credentials(text, deps.env or {})
    if deps.out is not None:
        deps.out(text)
    else:
        print(text, flush=True)


def _profile_of(env: Mapping[str, str]) -> str:
    return (env.get("AWS_PROFILE") or "").strip() or "default"


def check_preconditions(ctx: E2EContext) -> int:
    """Pre-condicoes sem efeito (nada e criado). Devolve 0 ou `EXIT_PRECONDITION`."""
    deps = ctx.deps
    env = deps.env or {}
    profile = _profile_of(env)

    if deps.check_port is not None and not deps.check_port(E2E_PORT):
        ctx.say(
            "Erro: a porta %d esta ocupada. Libere a porta (o e2e usa uma porta propria, "
            "diferente da Plataforma que voce usa no dia a dia) e tente de novo." % E2E_PORT
        )
        return EXIT_PRECONDITION

    if deps.export_credentials is not None:
        try:
            deps.export_credentials(profile)
        except Exception as exc:  # noqa: BLE001 - qualquer falha de credencial e pre-condicao
            ctx.say("Erro: %s" % sanitize(exc))
            ctx.say(CREDENTIALS_HINT.replace("<profile>", profile))
            return EXIT_PRECONDITION

    if deps.docker_available is not None and not deps.docker_available():
        ctx.say(
            "Erro: o Docker nao esta disponivel. Abra o Docker Desktop (ou inicie o daemon) "
            "e rode `python check_requirements.py`."
        )
        return EXIT_PRECONDITION

    ctx.region = (env.get("AWS_DEFAULT_REGION") or "").strip() or "us-east-1"
    if deps.caller_identity is not None:
        try:
            ctx.account_id = str(deps.caller_identity())
        except Exception as exc:  # noqa: BLE001
            ctx.say("Erro ao identificar a conta AWS: %s" % sanitize(exc))
            ctx.say(CREDENTIALS_HINT.replace("<profile>", profile))
            return EXIT_PRECONDITION

    # So conta, Region e profile. Nenhum valor de credencial.
    ctx.say(
        "Conta: %s | Region: %s | Profile: %s"
        % (sanitize(ctx.account_id or "?"), sanitize(ctx.region), sanitize(profile))
    )
    return 0


def confirm_creation(ctx: E2EContext) -> bool:
    """Lista os recursos que serao criados e so aceita a resposta `sim`. EOF e vazio recusam."""
    ctx.say(format_resource_plan(ctx.lab_id, ctx.region, cost_notice_for(ctx.lab_id)))
    try:
        answer = (ctx.deps.ask or input)('Digite "sim" para criar esses recursos: ')
    except EOFError:
        answer = ""
    return str(answer).strip().lower() == CONFIRM_ANSWER


def check_ownership(ctx: E2EContext) -> bool:
    """Recusa a execucao se a conta ja tem os nomes que a pratica cria. Nada e apagado."""
    found = list(ctx.deps.aws.preexisting(ctx.lab_id))
    if not found:
        return True
    ctx.say(
        "Erro: a conta ja tem recursos com os nomes que este modulo usa. O e2e nao apaga "
        "o que nao criou. Remova-os (ou use outra conta) e rode de novo:"
    )
    for res in found:
        ctx.say("- %s: %s" % (sanitize(res.kind), sanitize(res.ident)))
        ctx.say("    remocao manual: %s" % _removal_command(res, sanitize(ctx.account_id or "<conta>")))
    return False


def deploy_and_wait(ctx: E2EContext) -> "tuple[bool, str]":
    """Faz o deploy pela API e espera `CREATE_COMPLETE`. Devolve (ok, motivo)."""
    api = ctx.deps.api
    api.deploy(ctx.lab_id)
    deadline = ctx.now() + DEPLOY_TIMEOUT_SECONDS
    while True:
        info = api.stack_status(ctx.lab_id)
        if info is None:
            return False, "a stack nao existe depois do deploy"
        status = str(info.get("status") or "")
        if status == "CREATE_COMPLETE":
            return True, ""
        if status != "CREATE_IN_PROGRESS":
            reason = str(info.get("status_reason") or "").strip()
            return False, "stack em %s%s" % (sanitize(status), ": " + sanitize(reason) if reason else "")
        if ctx.now() >= deadline:
            return False, "o deploy excedeu %d minutos" % (DEPLOY_TIMEOUT_SECONDS // 60)
        ctx.sleep(DEPLOY_POLL_SECONDS)


AFTER_ATTEMPTS = 3
AFTER_WAIT_SECONDS = 20
MSG_APPROVED_BEFORE = "o validador aprovou antes da acao"
MSG_APPROVED_WRONG = "o validador aprovou o erro de proposito"


def task_step_ids(lab_id: str, labs_dir: Optional[str] = None) -> List[str]:
    """Steps `task` nao opcionais do modulo, na ordem do `metadata.json`.

    A mesma fonte da Plataforma (`LabCatalog`). O `step-15` do Modulo 01 e opcional
    e por isso fica de fora (ADR-0014).
    """
    _ensure_repo_on_path()
    from app.lab_catalog import LabCatalog

    lab = LabCatalog(labs_dir).get_lab(lab_id)
    if lab is None:
        return []
    return [s.step_id for s in lab.steps if s.type == "task" and not s.optional]


def _fail_text(exc: BaseException, env: Mapping[str, str]) -> str:
    return mask_credentials(sanitize("%s: %s" % (type(exc).__name__, exc)), env)


def _validate_after(ctx: E2EContext, step_id: str) -> "tuple[bool, str]":
    """Validacao depois da acao: ate 3 tentativas, 20 s entre elas. Devolve (passou, mensagem)."""
    api = ctx.deps.api
    message = ""
    for attempt in range(1, AFTER_ATTEMPTS + 1):
        outcome = api.validate(ctx.lab_id, step_id)
        if outcome.get("passed") is True:
            return True, ""
        message = str(outcome.get("message") or "")
        if attempt < AFTER_ATTEMPTS:
            ctx.sleep(AFTER_WAIT_SECONDS)
    return False, message


def run_step(ctx: E2EContext, step_id: str, solver: Any) -> StepResult:
    """Uma pratica: validar antes (deve reprovar), [erro de proposito], agir, validar depois.

    Exigencia do ADR-0011 e do item 2 da issue #24: nenhuma pratica pula a validacao
    antes da acao. `KeyboardInterrupt` nao e capturado aqui.
    """
    env = ctx.deps.env or {}
    api = ctx.deps.api
    solver_ctx = SolverContext(
        aws=ctx.deps.aws,
        ledger=ctx.ledger,
        lab_id=ctx.lab_id,
        sleep=ctx.sleep,
        clock=ctx.now,
    )
    try:
        # 1. Validacao antes (Requirements 8.1 e 8.3)
        if api.validate(ctx.lab_id, step_id).get("passed") is True:
            return StepResult(step_id, False, MSG_APPROVED_BEFORE)

        # 2. Erro de proposito, quando a pratica define um (Requirement 8.5)
        if solver.wrong is not None:
            solver.wrong(solver_ctx)
            if api.validate(ctx.lab_id, step_id).get("passed") is True:
                return StepResult(step_id, False, MSG_APPROVED_WRONG)

        # 3. Acao pela trilha CLI
        solver.act(solver_ctx)

        # 4. Validacao depois (Requirements 8.2 e 8.4)
        passed, message = _validate_after(ctx, step_id)
        if not passed:
            text = mask_credentials(sanitize(message), env) or "o validador reprovou"
            return StepResult(step_id, False, text)
    except Exception as exc:  # noqa: BLE001 - a falha do step entra no relatorio
        return StepResult(step_id, False, _fail_text(exc, env))
    return StepResult(step_id, True, "")


def run_steps(ctx: E2EContext, results: Optional[List[StepResult]] = None) -> List[StepResult]:
    """Laco de validacao antes e depois de cada pratica, na ordem do `metadata.json`.

    Origem da exigencia: ADR-0011 e item 2 da issue #24. O primeiro step com falha
    interrompe os seguintes, porque os steps do Modulo 02 dependem uns dos outros.

    Cada resultado entra em `results` (quando informado) assim que o step termina, para o
    relatorio nao perder os steps ja feitos se uma excecao ou o Ctrl+C interromper o laco.
    O step interrompido por Ctrl+C entra como falho e a interrupcao continua subindo.
    """
    solvers = ctx.deps.solvers if ctx.deps.solvers is not None else build_solvers(ctx.lab_id)
    if results is None:
        results = []
    for step_id in task_step_ids(ctx.lab_id):
        solver = solvers.get(step_id)
        try:
            if solver is None:
                result = StepResult(step_id, False, "sem solver para este step")
            else:
                result = run_step(ctx, step_id, solver)
        except KeyboardInterrupt:
            results.append(StepResult(step_id, False, "interrompido por Ctrl+C"))
            raise
        results.append(result)
        if result.passed:
            ctx.say("%s  passou" % step_id)
        else:
            ctx.say("%s  falhou: %s" % (step_id, result.message))
            break
    return results


# ---------------------------------------------------------------------------
# Teardown, conferencia de Sobras e relatorio
# ---------------------------------------------------------------------------

TEARDOWN_POLL_SECONDS = 10
TEARDOWN_TIMEOUT_SECONDS = 30 * 60
CHECK_POLL_SECONDS = 5
CHECK_TIMEOUT_SECONDS = 60
SESSION_MIN_SECONDS = 600
TEARDOWN_WARNING = (
    "Teardown em andamento, aguarde. Interromper agora pode deixar recursos na conta."
)
RESIDUAL_LOG_NOTE = (
    "Residual documentado: o grupo de logs %s permanece (so os streams %s* "
    "sao conferidos)." % (GLUE_CRAWLER_LOG_GROUP, LOG_STREAM_PREFIX)
)


class _IgnoreSigint:
    """Ignora Ctrl+C (com aviso) enquanto o Teardown e a conferencia rodam.

    So instala o tratador na thread principal; fora dela nao faz nada. Restaura o
    tratador anterior ao sair.
    """

    def __init__(self, ctx: E2EContext):
        self._ctx = ctx
        self._previous: Any = None
        self._installed = False

    def __enter__(self) -> "_IgnoreSigint":
        def handler(_signum: int, _frame: Any) -> None:
            self._ctx.say("Ctrl+C ignorado. " + TEARDOWN_WARNING)

        try:
            self._previous = signal.signal(signal.SIGINT, handler)
            self._installed = True
        except (ValueError, OSError):  # fora da thread principal
            self._installed = False
        return self

    def __exit__(self, *_exc: Any) -> None:
        if self._installed:
            try:
                signal.signal(signal.SIGINT, self._previous)
            except (ValueError, OSError, TypeError):
                pass


def _guarded(ctx: E2EContext, label: str, fn: Callable[[], Any], default: Any = None) -> Any:
    """Roda uma etapa de limpeza. Falha e `KeyboardInterrupt` viram aviso e a limpeza segue."""
    env = ctx.deps.env or {}
    try:
        return fn()
    except KeyboardInterrupt:
        ctx.say("Aviso: Ctrl+C ignorado durante %s. %s" % (label, TEARDOWN_WARNING))
    except Exception as exc:  # noqa: BLE001 - a limpeza continua nas etapas seguintes
        ctx.say("Aviso: falha em %s: %s" % (label, _fail_text(exc, env)))
    return default


def _refresh_session_if_needed(ctx: E2EContext) -> None:
    """`start.py --refresh` quando a sessao da Plataforma esta expirada ou perto do fim."""
    needs = False
    try:
        info = ctx.deps.api.session()
        status = str(info.get("status") or "")
        remaining = int(info.get("seconds_remaining") or 0)
        needs = status in ("expired", "expiring") or remaining < SESSION_MIN_SECONDS
    except Exception:  # noqa: BLE001 - sem estado da sessao, renova por precaucao
        needs = True
    if not needs:
        return
    refresh = ctx.deps.platform_refresh
    if refresh is None:
        ctx.say("Aviso: a sessao da Plataforma esta perto do fim e nao ha como renova-la aqui.")
        return
    ctx.say("Sessao perto do fim: renovando as credenciais da Plataforma (start.py --refresh).")
    if not refresh():
        ctx.say("Aviso: nao foi possivel renovar as credenciais da Plataforma.")


def _wait_stack_gone(ctx: E2EContext) -> str:
    """Espera a stack sumir. Devolve `gone`, `failed` (DELETE_FAILED) ou `timeout`."""
    api = ctx.deps.api
    deadline = ctx.now() + TEARDOWN_TIMEOUT_SECONDS
    while True:
        info = api.stack_status(ctx.lab_id)
        if info is None:
            return "gone"
        status = str(info.get("status") or "")
        if status == "DELETE_COMPLETE":
            return "gone"
        if status == "DELETE_FAILED":
            return "failed"
        if ctx.now() >= deadline:
            return "timeout"
        ctx.sleep(TEARDOWN_POLL_SECONDS)


def _run_teardown(ctx: E2EContext) -> bool:
    """Teardown pela API da Plataforma, com uma repeticao em `DELETE_FAILED`."""
    api = ctx.deps.api
    try:
        api.teardown(ctx.lab_id)
    except PlatformApiError as exc:
        if exc.status == 404:
            return True  # a stack nao existe: nada a remover
        raise
    outcome = _wait_stack_gone(ctx)
    if outcome == "failed":
        ctx.say("Teardown terminou em DELETE_FAILED. Repetindo uma vez.")
        api.teardown(ctx.lab_id)
        ctx.sleep(TEARDOWN_POLL_SECONDS)
        outcome = _wait_stack_gone(ctx)
    if outcome == "timeout":
        ctx.say("Aviso: o Teardown excedeu %d minutos." % (TEARDOWN_TIMEOUT_SECONDS // 60))
    elif outcome == "failed":
        ctx.say("Aviso: o Teardown terminou em DELETE_FAILED de novo.")
    return outcome == "gone"


def _clean_ledger(ctx: E2EContext) -> None:
    """Remove direto so o que o Ledger registra (criado pela execucao, fora da stack)."""
    aws = ctx.deps.aws
    for item in list(ctx.ledger):
        try:
            if aws.exists(item):
                aws.delete(item, ctx.ledger)
        except UnverifiableKind:
            ctx.say("Aviso: sem verificador para %s." % sanitize(item.kind))
        except KeyboardInterrupt:
            ctx.say("Aviso: Ctrl+C ignorado durante a limpeza do Ledger. " + TEARDOWN_WARNING)
        except Exception as exc:  # noqa: BLE001 - a conferencia reporta o que sobrar
            ctx.say(
                "Aviso: nao foi possivel remover %s %s: %s"
                % (sanitize(item.kind), sanitize(item.ident), _fail_text(exc, ctx.deps.env or {}))
            )


def _check_leftovers(ctx: E2EContext, snapshot: List[Resource]) -> List[Leftover]:
    """Confere snapshot da stack + Ledger + a propria stack, com repeticao por ate 60 s."""
    aws = ctx.deps.aws
    stack = Resource("stack", "workshop-%s" % ctx.lab_id, ctx.region)
    targets: List[Resource] = []
    for item in list(snapshot) + list(ctx.ledger) + [stack]:
        if item not in targets:
            targets.append(item)

    unverified: List[Resource] = []
    pending: List[Resource] = []
    for item in targets:
        if item.kind not in _VERIFIED_KINDS:
            unverified.append(item)
        else:
            pending.append(item)

    still_there: Dict[Resource, bool] = {}
    deadline = ctx.now() + CHECK_TIMEOUT_SECONDS
    while pending:
        remaining: List[Resource] = []
        for item in pending:
            try:
                if aws.exists(item):
                    still_there[item] = True
                    remaining.append(item)
                else:
                    still_there.pop(item, None)
            except UnverifiableKind:
                unverified.append(item)
            except Exception:  # noqa: BLE001 - nao conseguir conferir conta como Sobra nao verificada
                still_there[item] = False
                remaining.append(item)
        pending = remaining
        if not pending or ctx.now() >= deadline:
            break
        ctx.sleep(CHECK_POLL_SECONDS)

    leftovers = [Leftover(item, verified=True) for item in pending if still_there.get(item)]
    leftovers += [Leftover(item, verified=False) for item in pending if not still_there.get(item)]
    leftovers += [Leftover(item, verified=False) for item in unverified]
    return leftovers


def teardown_and_check(ctx: E2EContext) -> List[Leftover]:
    """Teardown pela API, limpeza do Ledger e conferencia de Sobras (Requirements 10.1 a 10.7).

    Roda uma vez, no `finally`, mesmo depois de falha ou Ctrl+C. Ctrl+C durante esta
    funcao e ignorado com aviso. Falha de uma etapa nao impede as seguintes: o que nao
    puder ser removido ou conferido aparece como Sobra.
    """
    aws = ctx.deps.aws
    ctx.say(TEARDOWN_WARNING)
    with _IgnoreSigint(ctx):
        snapshot = _guarded(
            ctx, "o snapshot da stack", lambda: list(aws.stack_resources(ctx.lab_id)), []
        )
        _guarded(ctx, "a renovacao da sessao", lambda: _refresh_session_if_needed(ctx))
        ctx.teardown_ok = bool(
            _guarded(ctx, "o Teardown", lambda: _run_teardown(ctx), False)
        )
        _clean_ledger(ctx)
        found = _guarded(ctx, "a conferencia de Sobras", lambda: _check_leftovers(ctx, snapshot))
        if found is None:
            # Conferencia interrompida ou quebrada: falha fechada.
            found = [Leftover(Resource("stack", "workshop-%s" % ctx.lab_id, ctx.region), False)]
    if any(item.kind == "log-streams" for item in ctx.ledger):
        ctx.say(RESIDUAL_LOG_NOTE)
    return found


def format_report(
    results: Iterable[StepResult],
    teardown_ok: Optional[bool],
    leftovers: Iterable[Leftover],
    code: int,
    account_id: str = "<conta>",
) -> str:
    """Relatorio final: um linha por step, Teardown, Sobras (ou confirmacao) e codigo de saida."""
    lines = ["Relatorio do e2e:"]
    steps = list(results)
    if not steps:
        lines.append("  Nenhum step executado.")
    for item in steps:
        if item.passed:
            lines.append("  %s  passou" % sanitize(item.step_id))
        else:
            detail = ": %s" % sanitize(item.message) if item.message else ""
            lines.append("  %s  falhou%s" % (sanitize(item.step_id), detail))
    if teardown_ok is None:
        lines.append("Teardown: nao executado.")
    else:
        lines.append("Teardown: %s." % ("concluido" if teardown_ok else "nao concluido"))
    lines.append(format_leftovers(leftovers, account_id))
    lines.append("Codigo de saida: %d" % code)
    return "\n".join(lines)


def run_e2e(lab_id: str, deps: Deps) -> int:
    """Fluxo completo do e2e de um modulo. Devolve o codigo de saida."""
    try:
        return _run_e2e(lab_id, deps)
    except KeyboardInterrupt:
        # So chega aqui se a interrupcao ocorreu antes de existir algo a limpar.
        _say(deps, "Interrompido.")
        return EXIT_INTERRUPTED


def _run_e2e(lab_id: str, deps: Deps) -> int:
    ctx = E2EContext(lab_id=lab_id, deps=deps, ledger=Ledger())

    code = check_preconditions(ctx)
    if code:
        return code
    if not confirm_creation(ctx):
        ctx.say("Execucao cancelada: a criacao dos recursos nao foi confirmada. Nada foi criado.")
        return EXIT_NOT_CONFIRMED

    results: List[StepResult] = []
    leftovers: List[Leftover] = []
    deploy_ok = False
    interrupted = False
    platform_attempted = False
    try:
        platform_attempted = True
        try:
            up = deps.platform_up()
        except Exception as exc:  # noqa: BLE001
            ctx.say("Erro ao subir a Plataforma isolada: %s" % sanitize(exc))
            return EXIT_PRECONDITION
        if not up:
            ctx.say("Erro: a Plataforma isolada nao subiu (projeto %s, porta %d)." % (E2E_PROJECT, E2E_PORT))
            return EXIT_PRECONDITION

        try:
            owned = check_ownership(ctx)
        except Exception as exc:  # noqa: BLE001
            ctx.say("Erro ao conferir a conta: %s" % sanitize(exc))
            return EXIT_PRECONDITION
        if not owned:
            return EXIT_PRECONDITION

        try:
            ctx.say("Fazendo o deploy da stack workshop-%s ..." % lab_id)
            deploy_ok, reason = deploy_and_wait(ctx)
            if not deploy_ok:
                ctx.say("Falha no deploy: %s" % reason)
            else:
                run_steps(ctx, results)
        except KeyboardInterrupt:
            interrupted = True
            ctx.say("Interrompido. Fazendo o Teardown.")
        except Exception as exc:  # noqa: BLE001 - a falha entra no relatorio
            msg = mask_credentials(sanitize("%s: %s" % (type(exc).__name__, exc)), deps.env or {})
            ctx.say("Erro: %s" % msg)
            results.append(StepResult("e2e", False, msg))
        finally:
            leftovers = _teardown_safely(ctx)
    finally:
        if platform_attempted and deps.platform_down is not None:
            try:
                deps.platform_down()
            except KeyboardInterrupt:
                ctx.say("Aviso: Ctrl+C ignorado ao derrubar a Plataforma isolada.")
            except Exception as exc:  # noqa: BLE001
                ctx.say("Aviso: falha ao derrubar a Plataforma isolada: %s" % sanitize(exc))

    code = resolve_exit_code(deploy_ok, results, leftovers, interrupted)
    ctx.say(format_report(results, ctx.teardown_ok, leftovers, code, ctx.account_id or "<conta>"))
    return code


def _teardown_safely(ctx: E2EContext) -> List[Leftover]:
    """Chama `teardown_and_check`; se ele quebrar, falha fechada com a stack como Sobra nao verificada."""
    try:
        return list(teardown_and_check(ctx))
    except BaseException as exc:  # noqa: BLE001 - nem Ctrl+C pode pular o relatorio de Sobras
        ctx.say("Erro no Teardown: %s" % _fail_text(exc, ctx.deps.env or {}))
        return [Leftover(Resource("stack", "workshop-%s" % ctx.lab_id, ctx.region), verified=False)]


# ---------------------------------------------------------------------------
# Plataforma isolada (projeto Compose proprio) e dependencias reais
# ---------------------------------------------------------------------------


class IsolatedPlatform:
    """Sobe e derruba a Plataforma do e2e: porta 5052, projeto `workshop-e2e`,
    progresso em diretorio temporario. Usa `start.main` sem abrir o navegador."""

    def __init__(self, env: Mapping[str, str], start_module: Any = None, run: Any = None):
        self.env = dict(env)
        self._start = start_module
        self._run_fn = run or self._run
        self.tmpdir: Optional[Path] = None
        self.compose_environment: Dict[str, str] = compose_env(self.env)

    @staticmethod
    def _run(cmd: List[str], timeout: int = 1800, env: Optional[Dict[str, str]] = None):
        proc = subprocess.run(
            cmd,
            env=env,
            cwd=str(REPO_ROOT),
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            universal_newlines=True,
            timeout=timeout,
        )
        return proc.returncode, proc.stdout, proc.stderr

    def refresh(self) -> bool:
        """`start.py --refresh`: recria so o servico `workshop` com credenciais novas."""
        if self._start is None or self.tmpdir is None:
            return False
        progress = self.tmpdir / "progress"

        def run(cmd: List[str], timeout: int = 1800, env: Optional[Dict[str, str]] = None):
            return self._run_fn(cmd, timeout=timeout, env=env or self.compose_environment)

        code = self._start.main(
            env=self.compose_environment,
            run=run,
            browser_open=lambda _url: None,
            argv=["--refresh"],
            out=sys.stdout,
            progress_dir=progress,
        )
        return code == 0

    def up(self) -> bool:
        if self._start is None:
            _ensure_repo_on_path()
            import start as start_module

            self._start = start_module
        self.tmpdir = Path(tempfile.mkdtemp(prefix="workshop-e2e-"))
        progress = self.tmpdir / "progress"
        progress.mkdir()
        override = self.tmpdir / "compose.override.yml"
        override.write_text(progress_override_text(progress), encoding="utf-8")
        self.compose_environment = compose_env(self.env, override)

        def run(cmd: List[str], timeout: int = 1800, env: Optional[Dict[str, str]] = None):
            return self._run_fn(cmd, timeout=timeout, env=env or self.compose_environment)

        code = self._start.main(
            env=self.compose_environment,
            run=run,
            browser_open=lambda _url: None,
            argv=[],
            out=sys.stdout,
            progress_dir=progress,
        )
        return code == 0

    def down(self) -> bool:
        """`compose down` do projeto isolado (com `stop` e `rm -f` de reserva) e limpeza do temporario."""
        ok = self._compose(["down", "--remove-orphans"])
        if not ok:
            ok = self._compose(["stop"]) and self._compose(["rm", "-f"])
            if not ok:
                print(
                    "Aviso: nao foi possivel remover os containers. Remova o projeto Compose "
                    "'%s' manualmente." % E2E_PROJECT,
                    flush=True,
                )
        if self.tmpdir is not None:
            shutil.rmtree(str(self.tmpdir), ignore_errors=True)
            self.tmpdir = None
        return ok

    def _compose(self, args: List[str]) -> bool:
        cmd = ["docker", "compose", "-p", E2E_PROJECT] + args
        try:
            code, _out, _err = self._run_fn(
                cmd, timeout=COMPOSE_DOWN_TIMEOUT_SECONDS, env=self.compose_environment
            )
        except (OSError, subprocess.TimeoutExpired):
            return False
        return code == 0


# ---------------------------------------------------------------------------
# Modo --sem-docker: a aplicacao sobe como processo local
# ---------------------------------------------------------------------------

LOCAL_HEALTH_TIMEOUT_SECONDS = 60
LOCAL_HEALTH_POLL_SECONDS = 0.5
LOCAL_STOP_TIMEOUT_SECONDS = 10
NO_DOCKER_NOTICE = (
    "Modo --sem-docker: a Plataforma sobe como processo local em 127.0.0.1:%d. "
    "O container e o gateway de saida nao sao exercitados aqui (cobertos no CI, ADR-0015)." % E2E_PORT
)
_ENV_EXPIRATION = "AWS_CREDENTIAL_EXPIRATION"
_CHILD_PASSTHROUGH = (
    "PATH", "LANG", "LC_ALL", "TMPDIR", "HOME", "SYSTEMROOT",
    "HTTPS_PROXY", "HTTP_PROXY", "NO_PROXY", "https_proxy", "http_proxy", "no_proxy",
    "AWS_CA_BUNDLE", "REQUESTS_CA_BUNDLE", "SSL_CERT_FILE",
)
# Bind sempre em 127.0.0.1 e na porta do e2e; nada de 0.0.0.0.
LOCAL_LAUNCHER = (
    "import os\n"
    "from werkzeug.serving import make_server\n"
    "from app.server import create_app\n"
    "port = int(os.environ['WORKSHOP_PORT'])\n"
    "make_server('127.0.0.1', port, create_app({'workshop_port': port}), threaded=True).serve_forever()\n"
)


def has_env_credentials(env: Mapping[str, str]) -> bool:
    return any((env.get(name) or "").strip() for name in _CREDENTIAL_VARS)


NO_REFRESH_NOTICE = (
    "Aviso: com chaves no ambiente a sessao da Plataforma local nao e renovada (as variaveis nao mudam). "
    "A execucao precisa caber na validade das chaves, inclusive o Teardown; para execucoes longas, "
    "use um profile SSO ou `aws login`, sem chaves no ambiente."
)


def resolve_temporary_credentials(
    env: Mapping[str, str],
    profile: str,
    export: Optional[Callable[[str], Any]] = None,
    now: Optional[Callable[[], Any]] = None,
) -> Any:
    """Credenciais temporarias para o modo --sem-docker (ADR-0002). Nunca longa duracao.

    Com chaves no ambiente, exige as tres variaveis e `AWS_CREDENTIAL_EXPIRATION`
    (a expiracao real; nenhum valor e presumido). Sem chaves, usa o provedor que
    renova a sessao (`host_credentials.export_credentials`). Credencial expirada e recusada.
    Nenhuma mensagem contem valores de credenciais.
    """
    from datetime import datetime, timezone

    _ensure_repo_on_path()
    import host_credentials

    clock = now or (lambda: datetime.now(timezone.utc))
    if has_env_credentials(env):
        access = (env.get("AWS_ACCESS_KEY_ID") or "").strip()
        secret = (env.get("AWS_SECRET_ACCESS_KEY") or "").strip()
        token = (env.get("AWS_SESSION_TOKEN") or "").strip()
        if not token:
            raise host_credentials.LongLivedCredentialsError(
                "chaves de longa duracao no ambiente (sem AWS_SESSION_TOKEN) sao recusadas "
                "pelo workshop (ADR-0002). Use credenciais temporarias."
            )
        if not access or not secret:
            raise host_credentials.CredentialsExportError(
                "o ambiente precisa de AWS_ACCESS_KEY_ID, AWS_SECRET_ACCESS_KEY e AWS_SESSION_TOKEN juntos."
            )
        raw = (env.get(_ENV_EXPIRATION) or "").strip()
        if not raw:
            raise host_credentials.CredentialsExportError(
                "defina %s com a expiracao real das credenciais (ISO 8601). Obtenha-a com "
                "`aws configure export-credentials --profile <profile>` (campo Expiration) "
                "ou use um profile SSO/`aws login`, sem chaves no ambiente." % _ENV_EXPIRATION
            )
        try:
            expiration = host_credentials._parse_expiration(raw)
        except ValueError:
            raise host_credentials.CredentialsExportError(
                "%s em formato invalido (use ISO 8601, por exemplo 2030-01-01T12:00:00Z)." % _ENV_EXPIRATION
            ) from None
        creds = host_credentials.TempCredentials(
            access_key_id=access,
            secret_access_key=secret,
            session_token=token,
            expiration=expiration,
        )
    else:
        creds = (export or host_credentials.export_credentials)(profile)
    if creds.expiration <= clock():
        raise host_credentials.CredentialsExportError(
            "as credenciais temporarias ja expiraram. Renove a sessao e tente de novo."
        )
    return creds


class LocalPlatform:
    """Sobe e derruba a Plataforma do e2e como processo local (`app.server:create_app`),
    so em 127.0.0.1:5052, sem `start.py` e sem Docker Compose."""

    def __init__(
        self,
        env: Mapping[str, str],
        profile: str = "default",
        export: Optional[Callable[[str], Any]] = None,
        popen: Optional[Callable[..., Any]] = None,
        health: Optional[Callable[[int], bool]] = None,
        clock: Optional[Callable[[], float]] = None,
        sleep: Optional[Callable[[float], None]] = None,
        now: Optional[Callable[[], Any]] = None,
        out: Optional[Callable[[str], None]] = None,
        health_timeout: float = LOCAL_HEALTH_TIMEOUT_SECONDS,
    ):
        self.env = env
        self.profile = profile
        self._export = export
        self._popen = popen or subprocess.Popen
        self._health = health or self._http_health
        self._clock = clock or time.monotonic
        self._sleep = sleep or time.sleep
        self._now = now
        self._out = out or (lambda text: print(text, flush=True))
        self._health_timeout = health_timeout
        self.tmpdir: Optional[Path] = None
        self.proc: Any = None
        self.child_env: Dict[str, str] = {}

    @staticmethod
    def _http_health(port: int) -> bool:
        import urllib.request

        opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
        try:
            with opener.open("http://127.0.0.1:%d/health" % port, timeout=2) as resp:
                return resp.status == 200
        except Exception:  # noqa: BLE001 - ainda nao esta de pe
            return False

    def _credentials(self) -> Any:
        return resolve_temporary_credentials(self.env, self.profile, self._export, self._now)

    def _build_env(self, creds: Any, tmpdir: Path) -> Dict[str, str]:
        import host_credentials

        child = {k: self.env[k] for k in _CHILD_PASSTHROUGH if self.env.get(k)}
        child.update(
            {
                "WORKSHOP_PORT": str(E2E_PORT),
                "WORKSHOP_PROGRESS_FILE": str(tmpdir / "progress" / "progress.json"),
                "AWS_DEFAULT_REGION": (self.env.get("AWS_DEFAULT_REGION") or "").strip() or "us-east-1",
                "AWS_SHARED_CREDENTIALS_FILE": os.devnull,
                "AWS_CONFIG_FILE": os.devnull,
                "AWS_EC2_METADATA_DISABLED": "true",
            }
        )
        child.update(host_credentials.to_environment(creds))
        return child

    def _spawn(self, creds: Any) -> bool:
        """Sobe o processo e espera o /health. Em falha, para o processo e devolve False."""
        assert self.tmpdir is not None
        self.child_env = self._build_env(creds, self.tmpdir)
        kwargs: Dict[str, Any] = {"cwd": str(REPO_ROOT), "env": self.child_env}
        if os.name == "nt":
            kwargs["creationflags"] = getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0)
        else:
            kwargs["start_new_session"] = True  # o Ctrl+C do terminal nao atinge o filho
        log_path = self.tmpdir / "platform.log"
        with open(str(log_path), "ab") as log:
            self.proc = self._popen(
                [sys.executable, "-c", LOCAL_LAUNCHER], stdout=log, stderr=subprocess.STDOUT, **kwargs
            )
        deadline = self._clock() + self._health_timeout
        while True:
            if self.proc.poll() is not None:
                break
            if self._health(E2E_PORT):
                return True
            if self._clock() >= deadline:
                break
            self._sleep(LOCAL_HEALTH_POLL_SECONDS)
        self._stop_process()
        self._show_log_tail(log_path)
        return False

    def _show_log_tail(self, log_path: Path) -> None:
        try:
            lines = log_path.read_text(encoding="utf-8", errors="replace").splitlines()[-15:]
        except OSError:
            return
        text = mask_credentials(sanitize("\n".join(lines)), self.child_env)
        if text.strip():
            self._out("Ultimas linhas do log da Plataforma local:\n%s" % text)

    def _stop_process(self) -> None:
        proc, self.proc = self.proc, None
        if proc is None or proc.poll() is not None:
            return
        try:
            proc.terminate()
            proc.wait(timeout=LOCAL_STOP_TIMEOUT_SECONDS)
        except subprocess.TimeoutExpired:
            proc.kill()
            try:
                proc.wait(timeout=LOCAL_STOP_TIMEOUT_SECONDS)
            except subprocess.TimeoutExpired:
                pass
        except BaseException:  # Ctrl+C durante a espera: mata e relanca
            proc.kill()
            raise

    def up(self) -> bool:
        creds = self._credentials()
        self.tmpdir = Path(tempfile.mkdtemp(prefix="workshop-e2e-"))
        (self.tmpdir / "progress").mkdir()
        return self._spawn(creds)

    def refresh(self) -> bool:
        """Re-resolve as credenciais e reinicia o processo com elas. Sem derrubar se falhar."""
        if self.tmpdir is None:
            return False
        if has_env_credentials(self.env):
            self._out(NO_REFRESH_NOTICE)
            return False
        try:
            creds = self._credentials()
        except Exception:  # noqa: BLE001 - mantem o servidor atual
            return False
        self._stop_process()
        return self._spawn(creds)

    def down(self) -> bool:
        """Idempotente. Nunca deixa o processo vivo; remove o diretorio temporario."""
        try:
            self._stop_process()
        finally:
            if self.tmpdir is not None:
                shutil.rmtree(str(self.tmpdir), ignore_errors=True)
                self.tmpdir = None
        return True


def docker_is_available() -> bool:
    try:
        proc = subprocess.run(
            ["docker", "info"],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            timeout=DOCKER_TIMEOUT_SECONDS,
        )
    except (OSError, subprocess.TimeoutExpired):
        return False
    return proc.returncode == 0


def build_deps(lab_id: str, env: Mapping[str, str], sem_docker: bool = False) -> Deps:
    """Dependencias reais (Docker, boto3, API local). Usado so por `main`.

    Com `sem_docker`, a Plataforma e um processo local (`LocalPlatform`) e so credenciais
    temporarias sao aceitas.
    """
    _ensure_repo_on_path()
    import host_credentials
    import start

    host_credentials_fn = None
    if sem_docker:
        profile = _profile_of(env)
        if has_env_credentials(env):
            # O host usa as mesmas chaves validadas que o filho recebe, nao o AWS_PROFILE.
            host_credentials_fn = lambda: resolve_temporary_credentials(env, profile)  # noqa: E731
    aws = AwsAccount(env=env, credentials=host_credentials_fn)
    if sem_docker:
        platform: Any = LocalPlatform(env, profile=profile)
    else:
        platform = IsolatedPlatform(env)

    def ask(prompt: str) -> str:
        try:
            return input(prompt)
        except EOFError:
            return ""

    return Deps(
        out=lambda text: print(text, flush=True),
        ask=ask,
        check_port=lambda port: start.default_port_checker(port) is None,
        export_credentials=(
            (lambda prof: resolve_temporary_credentials(env, prof))
            if sem_docker
            else host_credentials.export_credentials
        ),
        docker_available=None if sem_docker else docker_is_available,
        caller_identity=aws.account_id,
        platform_up=platform.up,
        platform_down=platform.down,
        platform_refresh=platform.refresh,
        api=PlatformApi(E2E_PORT, env=env),
        aws=aws,
        solvers=build_solvers(lab_id),
        clock=time.monotonic,
        sleep=time.sleep,
        env=env,
    )


def main(
    argv: Optional[List[str]] = None,
    deps: Optional[Deps] = None,
    env: Optional[Mapping[str, str]] = None,
) -> int:
    """Ponto de entrada. Argumento invalido sai com 2 antes de qualquer chamada externa."""
    args = list(sys.argv[1:] if argv is None else argv)
    sem_docker = SEM_DOCKER_FLAG in args
    positional = [a for a in args if a != SEM_DOCKER_FLAG]
    lab_id = parse_module(positional[0]) if len(positional) == 1 and args.count(SEM_DOCKER_FLAG) <= 1 else ""
    if not lab_id:
        print("%s\nModulos aceitos: 01 e 02 (um por execucao)." % USAGE, file=sys.stderr)
        return EXIT_USAGE
    environment = os.environ if env is None else env
    if deps is None:
        deps = build_deps(lab_id, environment, sem_docker=sem_docker)
    elif deps.env is None:
        deps.env = environment
    if sem_docker:
        _say(deps, NO_DOCKER_NOTICE)
        if has_env_credentials(deps.env if deps.env is not None else environment):
            _say(deps, NO_REFRESH_NOTICE)
    return run_e2e(lab_id, deps)


if __name__ == "__main__":
    sys.exit(main())
