"""Validadores do Módulo 03 (Athena e SQL analítico).
Só fazem leituras na conta. Os nomes seguem o template
`labs/lab-03/cloudformation/stack.yaml`, calculados a partir da conta e da
Region da sessão:
    workshop-lab-03-dados-<conta>-<region>   (bucket)
    workshop_lab_03_anycompany               (database do Glue)
    workshop-lab-03                          (workgroup das consultas SQL)
    workshop-lab-03-spark                    (workgroup Apache Spark)
"""
import base64
import json
import re
from typing import Any, Optional
from botocore.exceptions import ClientError
from app.models import ValidationResult
from app.validators.base import _safe_validate, dispatch_step
STACK = "workshop-lab-03"
DATABASE = "workshop_lab_03_anycompany"
WORKGROUP = STACK
WORKGROUP_SPARK = f"{STACK}-spark"
DATAS = ("2026-03-08", "2026-03-09", "2026-03-10")
NOVA_PARTICAO = "2026-03-11"
VIEW = "vw_vendas_diarias"
# Quantas consultas recentes do workgroup os validadores leem.
MAX_CONSULTAS = 200
class Names:
    """Nomes dos recursos do módulo na conta e Region da sessão."""
    def __init__(self, session: Any):
        self.region = session.region_name or "us-east-1"
        self.account = session.client("sts").get_caller_identity()["Account"]
        self.bucket = f"{STACK}-dados-{self.account}-{self.region}"
def _fail(message: str, hint: Optional[str] = None) -> ValidationResult:
    return ValidationResult(passed=False, message=message, hint=hint)
def _code(exc: ClientError) -> str:
    return exc.response.get("Error", {}).get("Code", "")
def _get_table(glue: Any, name: str) -> Optional[dict]:
    try:
        return glue.get_table(DatabaseName=DATABASE, Name=name)["Table"]
    except ClientError as exc:
        if _code(exc) == "EntityNotFoundException":
            return None
        raise
def _partition_values(glue: Any, table: str) -> list[str]:
    values: list[str] = []
    for page in glue.get_paginator("get_partitions").paginate(DatabaseName=DATABASE, TableName=table):
        values.extend(p["Values"][0] for p in page.get("Partitions", []) if p.get("Values"))
    return sorted(values)
def _location(table: dict) -> str:
    return (table.get("StorageDescriptor") or {}).get("Location", "")
def _same_path(path: str, bucket: str, prefix: str) -> bool:
    return path.rstrip("/") == f"s3://{bucket}/{prefix}".rstrip("/")
def _partition_keys(table: dict) -> list[str]:
    return [k["Name"] for k in table.get("PartitionKeys", [])]
def _queries(athena: Any) -> list[dict]:
    """Consultas recentes do workgroup do módulo que terminaram com sucesso."""
    ids: list[str] = []
    token: Optional[str] = None
    while len(ids) < MAX_CONSULTAS:
        args: dict = {"WorkGroup": WORKGROUP, "MaxResults": 50}
        if token:
            args["NextToken"] = token
        page = athena.list_query_executions(**args)
        ids.extend(page.get("QueryExecutionIds", []))
        token = page.get("NextToken")
        if not token:
            break
    ids = ids[:MAX_CONSULTAS]
    found: list[dict] = []
    for i in range(0, len(ids), 50):
        batch = athena.batch_get_query_execution(QueryExecutionIds=ids[i:i + 50])
        for item in batch.get("QueryExecutions", []):
            if (item.get("Status") or {}).get("State") == "SUCCEEDED":
                found.append(item)
    return found
def _sql(query: dict) -> str:
    return " ".join((query.get("Query") or "").lower().split())
def _scanned(query: dict) -> int:
    return int((query.get("Statistics") or {}).get("DataScannedInBytes") or 0)
def _mentions(sql: str, name: str) -> bool:
    return re.search(rf"\b{re.escape(name)}\b", sql) is not None
def _view_sql(table: dict) -> str:
    """SQL original da view. O Athena guarda `/* Presto View: <base64 do JSON> */`."""
    text = table.get("ViewOriginalText") or ""
    match = re.search(r"Presto View:\s*([A-Za-z0-9+/=]+)", text)
    if not match:
        return ""
    try:
        return " ".join(str(json.loads(base64.b64decode(match.group(1))).get("originalSql", "")).lower().split())
    except (ValueError, TypeError):
        return ""
def _csv_bytes(session: Any, bucket: str) -> int:
    total = 0
    for page in session.client("s3").get_paginator("list_objects_v2").paginate(Bucket=bucket, Prefix="pedidos/"):
        total += sum(obj["Size"] for obj in page.get("Contents", []))
    return total
# ----------------------------------------------------------------- step 04
@_safe_validate
def _validate_consulta(session: Any, ctx: dict) -> ValidationResult:
    names = Names(session)
    glue = session.client("glue")
    table = _get_table(glue, "pedidos")
    if table is None:
        return _fail(
            f"A tabela pedidos não existe no database {DATABASE} da Region {names.region}.",
            f"Crie a tabela com CREATE EXTERNAL TABLE no database {DATABASE}. Confira também a Region.",
        )
    if _partition_keys(table) != ["dt"]:
        return _fail(f"A tabela pedidos tem as chaves de partição {_partition_keys(table)}, e esperava ['dt'].")
    if not _same_path(_location(table), names.bucket, "pedidos"):
        return _fail(
            f"A tabela aponta para {_location(table)!r}.",
            f"A localização é s3://{names.bucket}/pedidos/ (o prefixo de pedidos, e não o bucket inteiro).",
        )
    columns = [c["Name"] for c in (table.get("StorageDescriptor") or {}).get("Columns", [])]
    if "dt" in columns:
        return _fail(
            "A coluna dt aparece nas colunas e também como chave de partição.",
            "Declare dt só em PARTITIONED BY: o arquivo não repete a data.",
        )
    registered = _partition_values(glue, "pedidos")
    missing = [d for d in DATAS if d not in registered]
    if missing:
        return _fail(
            "Faltam partições no catálogo: " + ", ".join(f"dt={d}" for d in missing) + ".",
            "Uma tabela particionada recém-criada não tem partições. Rode MSCK REPAIR TABLE pedidos.",
        )
    athena = session.client("athena")
    consultas = [q for q in _queries(athena)
                 if _mentions(_sql(q), "pedidos") and _sql(q).startswith(("select", "with")) and _scanned(q) > 0]
    if not consultas:
        return _fail(
            f"Não encontrei uma consulta SELECT com sucesso sobre pedidos no workgroup {WORKGROUP}.",
            f"Escolha o workgroup {WORKGROUP} no editor do Athena (ou use --work-group na CLI) e consulte a tabela "
            "depois de registrar as partições.",
        )
    return ValidationResult(
        passed=True,
        message=f"Tabela pedidos com as partições das três datas e consulta executada no workgroup {WORKGROUP}.",
    )
# ----------------------------------------------------------------- step 06
@_safe_validate
def _validate_parquet(session: Any, ctx: dict) -> ValidationResult:
    names = Names(session)
    glue = session.client("glue")
    table = _get_table(glue, "pedidos_parquet")
    if table is None:
        return _fail(
            "A tabela pedidos_parquet não existe. Conclua o step 04 e crie a tabela com CTAS.",
            "O nome é exatamente pedidos_parquet, criado com CREATE TABLE pedidos_parquet WITH (...) AS SELECT ...",
        )
    input_format = (table.get("StorageDescriptor") or {}).get("InputFormat", "")
    if "parquet" not in input_format.lower():
        return _fail(
            "A tabela pedidos_parquet não está em formato Parquet.",
            "Use format = 'PARQUET' na cláusula WITH do CTAS.",
        )
    if _partition_keys(table) != ["dt"]:
        return _fail(
            f"A tabela pedidos_parquet tem as chaves de partição {_partition_keys(table)}, e esperava ['dt'].",
            "Use partitioned_by = ARRAY['dt'] e deixe a coluna dt por último no SELECT.",
        )
    if not _location(table).startswith(f"s3://{names.bucket}/"):
        return _fail(f"A tabela aponta para {_location(table)!r}, fora do bucket do módulo.")
    found = _partition_values(glue, "pedidos_parquet")
    missing = [d for d in DATAS if d not in found]
    if missing:
        return _fail("Faltam partições em pedidos_parquet: " + ", ".join(f"dt={d}" for d in missing) + ".")
    limite = _csv_bytes(session, names.bucket) // 4
    athena = session.client("athena")
    filtradas = [q for q in _queries(athena)
                 if _mentions(_sql(q), "pedidos_parquet") and _sql(q).startswith(("select", "with"))
                 and re.search(r"\bwhere\b.*\bdt\b", _sql(q))]
    if not filtradas:
        return _fail(
            "Não encontrei uma consulta sobre pedidos_parquet com filtro na coluna dt.",
            "Execute, por exemplo, SELECT sum(valor) FROM pedidos_parquet WHERE dt = '2026-03-10' no workgroup do módulo.",
        )
    menor = min(_scanned(q) for q in filtradas)
    if menor >= limite:
        return _fail(
            f"A consulta com filtro leu {menor} bytes, perto do tamanho do CSV inteiro.",
            "Selecione só as colunas necessárias (evite SELECT *) e filtre pela partição dt.",
        )
    return ValidationResult(
        passed=True,
        message=f"Tabela Parquet particionada criada. A consulta com filtro em dt leu {menor} bytes.",
    )
# ----------------------------------------------------------------- step 08
def _range_covers(value: str) -> bool:
    """O intervalo `inicio,fim` de projection.dt.range cobre a partição nova."""
    parts = [p.strip() for p in value.split(",")]
    if len(parts) != 2:
        return False
    start, end = parts
    if re.fullmatch(r"\d{4}-\d{2}-\d{2}", start) and start > NOVA_PARTICAO:
        return False
    if end.upper().startswith("NOW"):
        return True
    return bool(re.fullmatch(r"\d{4}-\d{2}-\d{2}", end)) and end >= NOVA_PARTICAO
@_safe_validate
def _validate_dia_novo(session: Any, ctx: dict) -> ValidationResult:
    names = Names(session)
    glue = session.client("glue")
    s3 = session.client("s3")
    chave = f"pedidos/dt={NOVA_PARTICAO}/"
    if not s3.list_objects_v2(Bucket=names.bucket, Prefix=chave, MaxKeys=1).get("KeyCount"):
        return _fail(
            f"Não há arquivo em {chave} no bucket do módulo.",
            "Copie pedidos/dt=2026-03-10/pedidos-2026-03-10.csv para pedidos/dt=2026-03-11/pedidos-2026-03-11.csv.",
        )
    pedidos = _get_table(glue, "pedidos")
    if pedidos is None:
        return _fail("A tabela pedidos não existe. Conclua o step 04 primeiro.")
    if NOVA_PARTICAO not in _partition_values(glue, "pedidos"):
        return _fail(
            f"A partição dt={NOVA_PARTICAO} ainda não está registrada na tabela pedidos.",
            "Rode MSCK REPAIR TABLE pedidos (ou ALTER TABLE pedidos ADD PARTITION ...).",
        )
    proj = _get_table(glue, "pedidos_proj")
    if proj is None:
        return _fail(
            "A tabela pedidos_proj não existe.",
            "Crie pedidos_proj com as mesmas colunas de pedidos e as propriedades de partition projection.",
        )
    params = proj.get("Parameters") or {}
    if str(params.get("projection.enabled", "")).lower() != "true":
        return _fail("A tabela pedidos_proj não tem projection.enabled = 'true'.")
    if params.get("projection.dt.type") != "date":
        return _fail(
            f"projection.dt.type está {params.get('projection.dt.type')!r}, e precisa ser 'date'.",
            "A chave dt é uma data: use também projection.dt.format = 'yyyy-MM-dd'.",
        )
    if not _range_covers(params.get("projection.dt.range", "")):
        return _fail(
            f"projection.dt.range é {params.get('projection.dt.range')!r} e não cobre a data {NOVA_PARTICAO}.",
            "Use um intervalo como '2026-03-01,NOW'.",
        )
    if not params.get("storage.location.template"):
        return _fail(
            "Falta storage.location.template na tabela pedidos_proj.",
            "O padrão é s3://<bucket>/pedidos/dt=${dt}/.",
        )
    athena = session.client("athena")
    consultas = [q for q in _queries(athena) if _mentions(_sql(q), "pedidos_proj") and _scanned(q) > 0]
    if not consultas:
        return _fail(
            "Não encontrei uma consulta com sucesso sobre pedidos_proj.",
            f"Consulte pedidos_proj no workgroup {WORKGROUP} para ver o dia novo sem registrar a partição.",
        )
    return ValidationResult(
        passed=True,
        message=f"Partição dt={NOVA_PARTICAO} registrada em pedidos e consultável por projeção em pedidos_proj.",
    )
# ----------------------------------------------------------------- step 10
@_safe_validate
def _validate_analitico(session: Any, ctx: dict) -> ValidationResult:
    glue = session.client("glue")
    view = _get_table(glue, VIEW)
    if view is None:
        return _fail(
            f"A view {VIEW} não existe no database {DATABASE}.",
            f"Crie com CREATE OR REPLACE VIEW {VIEW} AS SELECT ...",
        )
    if view.get("TableType") != "VIRTUAL_VIEW":
        return _fail(f"{VIEW} existe, mas é uma tabela e não uma view.", "Use CREATE VIEW, e não CREATE TABLE.")
    sql = _view_sql(view)
    if not sql:
        return _fail(f"Não consegui ler a definição da view {VIEW}.", "Recrie a view com CREATE OR REPLACE VIEW.")
    if "group by" not in sql or "sum(" not in sql:
        return _fail(
            f"A view {VIEW} precisa agrupar (GROUP BY) e somar a receita (sum).",
            "Some o valor por dt e id_loja.",
        )
    if "cancelado" not in sql:
        return _fail(
            f"A view {VIEW} não exclui os pedidos cancelados.",
            "Filtre com WHERE status <> 'cancelado'.",
        )
    if "pedidos" not in sql:
        return _fail(f"A view {VIEW} não lê as tabelas de pedidos.")
    athena = session.client("athena")
    na_view = [_sql(q) for q in _queries(athena) if _mentions(_sql(q), VIEW) and _sql(q).startswith(("select", "with"))]
    if not any(re.search(r"\bover\b", s) and "rows between" in s and "avg(" in s for s in na_view):
        return _fail(
            f"Não encontrei uma consulta com média móvel sobre {VIEW}.",
            "Use avg(receita) OVER (PARTITION BY id_loja ORDER BY dt ROWS BETWEEN 1 PRECEDING AND CURRENT ROW).",
        )
    if not any("group by" in s and ("filter" in s or "case when" in s) and "sum(" in s for s in na_view):
        return _fail(
            f"Não encontrei uma consulta com pivot sobre {VIEW}.",
            "Use sum(receita) FILTER (WHERE id_loja = '04') AS loja_04, uma coluna por loja, com GROUP BY dt.",
        )
    return ValidationResult(passed=True, message=f"View {VIEW} criada, com média móvel e pivot executados sobre ela.")
# ----------------------------------------------------------------- step 13
def _paginate(call: Any, key: str, **args: Any) -> list[dict]:
    items: list[dict] = []
    token: Optional[str] = None
    while True:
        page = call(**({**args, "NextToken": token} if token else args))
        items.extend(page.get(key, []))
        token = page.get("NextToken")
        if not token:
            return items
@_safe_validate
def _validate_spark(session: Any, ctx: dict) -> ValidationResult:
    athena = session.client("athena")
    try:
        sessoes = _paginate(athena.list_sessions, "Sessions", WorkGroup=WORKGROUP_SPARK)
    except ClientError as exc:
        if _code(exc) == "InvalidRequestException":
            return _fail(f"O workgroup {WORKGROUP_SPARK} não existe. Faça o deploy do módulo.")
        raise
    if not sessoes:
        return _fail(
            f"Não há sessão no workgroup {WORKGROUP_SPARK}.",
            "Inicie uma sessão no workgroup Spark, pelo notebook do console ou por start-session.",
        )
    ativas = [s for s in sessoes if (s.get("Status") or {}).get("State") not in ("TERMINATED", "TERMINATING", "FAILED")]
    for sessao in sessoes:
        calculos = _paginate(athena.list_calculation_executions, "Calculations", SessionId=sessao["SessionId"])
        for calculo in calculos:
            if (calculo.get("Status") or {}).get("State") != "COMPLETED":
                continue
            codigo = athena.get_calculation_execution_code(
                CalculationExecutionId=calculo["CalculationExecutionId"]
            ).get("CodeBlock", "").lower()
            if "pedidos" in codigo:
                aviso = (" A sessão continua ativa: encerre-a para parar a cobrança." if ativas else "")
                return ValidationResult(
                    passed=True,
                    message=f"Cálculo Spark concluído sobre os pedidos.{aviso}",
                )
    return _fail(
        "Não encontrei um cálculo concluído que leia as tabelas de pedidos.",
        "Rode uma célula com spark.sql sobre workshop_lab_03_anycompany.pedidos_parquet e espere COMPLETED.",
    )
STEP_VALIDATORS = {
    "step-04": _validate_consulta,
    "step-06": _validate_parquet,
    "step-08": _validate_dia_novo,
    "step-10": _validate_analitico,
    "step-13": _validate_spark,
}
def validate_step(boto3_session: Any, context: dict) -> ValidationResult:
    return dispatch_step(STEP_VALIDATORS, boto3_session, context)
