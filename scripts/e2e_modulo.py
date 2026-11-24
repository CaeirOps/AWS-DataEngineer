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
(`Resource`, `Ledger`, `StepResult`, `Leftover`, `Deps`, `parse_module`,
`format_cost_notice`, `compose_env`, `resolve_exit_code` e `format_leftovers`)
e os clientes `PlatformApi` (API local da Plataforma) e `AwsAccount` (boto3).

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
    ):
        self._env = env if env is not None else os.environ
        self.region = region or self._env.get("AWS_DEFAULT_REGION") or "us-east-1"
        self._session = session
        self._clients: Dict[str, Any] = {}
        self._account_id: Optional[str] = None

    # Infraestrutura --------------------------------------------------------

    def _boto_session(self) -> Any:
        if self._session is None:
            import boto3

            profile = self._env.get("AWS_PROFILE") or None
            self._session = boto3.Session(profile_name=profile, region_name=self.region)
        return self._session

    def _client(self, service: str) -> Any:
        if service not in self._clients:
            self._clients[service] = self._boto_session().client(service, region_name=self.region)
        return self._clients[service]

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
