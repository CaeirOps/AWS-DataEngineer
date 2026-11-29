"""Validadores do Módulo 03 com boto3 simulado (task 19.7).
Valida: Requirements 5.1, 5.2, 5.3.
"""
import base64
import json
import boto3
import pytest
from botocore.stub import Stubber
from app.validators import lab03
ACCOUNT = "123456789012"
REGION = "us-east-1"
BUCKET = f"workshop-lab-03-dados-{ACCOUNT}-{REGION}"
CSV_BYTES = 4_000_000
class FakeSession:
    region_name = REGION
    def __init__(self):
        kw = dict(region_name=REGION, aws_access_key_id="x", aws_secret_access_key="x")
        self.clients = {n: boto3.client(n, **kw) for n in ("sts", "glue", "s3", "athena")}
        self.stubs = {n: Stubber(c) for n, c in self.clients.items()}
        for stub in self.stubs.values():
            stub.activate()
        self.stubs["sts"].add_response("get_caller_identity", {"Account": ACCOUNT, "Arn": "arn:aws:iam::1:user/x", "UserId": "x"})
    def client(self, name):
        return self.clients[name]
    def add(self, service, method, response):
        self.stubs[service].add_response(method, response)
    def error(self, service, method, code):
        self.stubs[service].add_client_error(method, service_error_code=code, http_status_code=400)
    def queries(self, *items):
        """Registra a listagem e a leitura das consultas: cada item é (sql, bytes_lidos, estado)."""
        ids = [f"q-{i}" for i in range(len(items))]
        self.add("athena", "list_query_executions", {"QueryExecutionIds": ids} if ids else {})
        if not ids:
            return
        self.add("athena", "batch_get_query_execution", {"QueryExecutions": [
            {"QueryExecutionId": qid, "Query": sql, "Status": {"State": state},
             "Statistics": {"DataScannedInBytes": scanned}}
            for qid, (sql, scanned, state) in zip(ids, items)]})
@pytest.fixture
def s():
    return FakeSession()
def run(step, session):
    return lab03.validate_step(session, {"step_id": step})
def table(name="pedidos", keys=("dt",), cols=("id_pedido", "valor"), location=None, **over):
    t = {"Name": name, "DatabaseName": lab03.DATABASE, "PartitionKeys": [{"Name": k, "Type": "string"} for k in keys],
         "StorageDescriptor": {"Columns": [{"Name": c, "Type": "string"} for c in cols],
                               "Location": location or f"s3://{BUCKET}/pedidos/"}}
    t.update(over)
    return {"Table": t}
def partitions(datas):
    return {"Partitions": [{"Values": [d], "DatabaseName": lab03.DATABASE, "TableName": "pedidos"} for d in datas]}
def parquet_table(**over):
    data = table("pedidos_parquet", location=f"s3://{BUCKET}/resultados/tables/abc", **over)
    data["Table"]["StorageDescriptor"]["InputFormat"] = "org.apache.hadoop.hive.ql.io.parquet.MapredParquetInputFormat"
    return data
def view(sql="SELECT dt, id_loja, sum(valor) receita FROM pedidos_parquet WHERE status <> 'cancelado' GROUP BY dt, id_loja",
         table_type="VIRTUAL_VIEW", encoded=True):
    body = base64.b64encode(json.dumps({"originalSql": sql}).encode()).decode()
    text = f"/* Presto View: {body} */" if encoded else "SELECT 1"
    return {"Table": {"Name": lab03.VIEW, "DatabaseName": lab03.DATABASE, "TableType": table_type,
                      "ViewOriginalText": text, "PartitionKeys": []}}
# --------------------------------------------------------------- step 04
def ok_step04(s, query="SELECT dt, count(*) FROM pedidos GROUP BY dt", scanned=4_500_000, state="SUCCEEDED"):
    s.add("glue", "get_table", table())
    s.add("glue", "get_partitions", partitions(lab03.DATAS))
    s.queries((query, scanned, state))
def test_step04_ok(s):
    ok_step04(s)
    assert run("step-04", s).passed is True
def test_step04_aceita_consulta_com_with(s):
    ok_step04(s, query="WITH t AS (SELECT * FROM pedidos) SELECT count(*) FROM t")
    assert run("step-04", s).passed is True
def test_step04_tabela_inexistente(s):
    s.error("glue", "get_table", "EntityNotFoundException")
    result = run("step-04", s)
    assert not result.passed and "não existe" in result.message
def test_step04_chave_de_particao_errada(s):
    s.add("glue", "get_table", table(keys=("data",)))
    result = run("step-04", s)
    assert not result.passed and "chaves de partição" in result.message
def test_step04_localizacao_errada(s):
    s.add("glue", "get_table", table(location=f"s3://{BUCKET}/"))
    result = run("step-04", s)
    assert not result.passed and "pedidos/" in result.hint
def test_step04_dt_duplicado_como_coluna_e_particao(s):
    s.add("glue", "get_table", table(cols=("id_pedido", "dt")))
    result = run("step-04", s)
    assert not result.passed and "chave de partição" in result.message
def test_step04_sem_particoes_sugere_msck(s):
    s.add("glue", "get_table", table())
    s.add("glue", "get_partitions", partitions([]))
    result = run("step-04", s)
    assert not result.passed and "MSCK REPAIR TABLE" in result.hint
@pytest.mark.parametrize("consultas", [
    [],
    [("SELECT count(*) FROM pedidos", 0, "SUCCEEDED")],
    [("SELECT count(*) FROM pedidos", 4_500_000, "FAILED")],
    [("SELECT count(*) FROM outra_tabela", 4_500_000, "SUCCEEDED")],
    [("MSCK REPAIR TABLE pedidos", 0, "SUCCEEDED")],
])
def test_step04_sem_consulta_valida(s, consultas):
    s.add("glue", "get_table", table())
    s.add("glue", "get_partitions", partitions(lab03.DATAS))
    s.queries(*consultas)
    result = run("step-04", s)
    assert not result.passed and lab03.WORKGROUP in result.message
def test_step04_nao_confunde_pedidos_parquet_com_pedidos(s):
    s.add("glue", "get_table", table())
    s.add("glue", "get_partitions", partitions(lab03.DATAS))
    s.queries(("SELECT sum(valor) FROM pedidos_parquet", 50_000, "SUCCEEDED"))
    assert not run("step-04", s).passed
def test_step04_erro_aws_vira_resultado(s):
    s.error("glue", "get_table", "AccessDeniedException")
    result = run("step-04", s)
    assert result.passed is False
# --------------------------------------------------------------- step 06
FILTRADA = "SELECT sum(valor) FROM pedidos_parquet WHERE dt = '2026-03-10'"
def ok_step06(s, scanned=20_000, query=FILTRADA, csv=CSV_BYTES):
    s.add("glue", "get_table", parquet_table())
    s.add("glue", "get_partitions", partitions(lab03.DATAS))
    s.add("s3", "list_objects_v2", {"Contents": [{"Key": "pedidos/a.csv", "Size": csv}], "KeyCount": 1, "IsTruncated": False})
    s.queries((query, scanned, "SUCCEEDED"))
def test_step06_ok(s):
    ok_step06(s)
    result = run("step-06", s)
    assert result.passed is True and "20000" in result.message
def test_step06_tabela_inexistente(s):
    s.error("glue", "get_table", "EntityNotFoundException")
    result = run("step-06", s)
    assert not result.passed and "pedidos_parquet" in result.message
def test_step06_formato_nao_parquet(s):
    data = table("pedidos_parquet", location=f"s3://{BUCKET}/resultados/tables/abc")
    data["Table"]["StorageDescriptor"]["InputFormat"] = "org.apache.hadoop.mapred.TextInputFormat"
    s.add("glue", "get_table", data)
    result = run("step-06", s)
    assert not result.passed and "Parquet" in result.message
def test_step06_sem_particao_dt(s):
    s.add("glue", "get_table", parquet_table(keys=()))
    result = run("step-06", s)
    assert not result.passed and "chaves de partição" in result.message
def test_step06_fora_do_bucket(s):
    data = parquet_table()
    data["Table"]["StorageDescriptor"]["Location"] = "s3://outro-bucket/x"
    s.add("glue", "get_table", data)
    assert not run("step-06", s).passed
def test_step06_faltam_particoes(s):
    s.add("glue", "get_table", parquet_table())
    s.add("glue", "get_partitions", partitions(["2026-03-08"]))
    result = run("step-06", s)
    assert not result.passed and "dt=2026-03-09" in result.message
def test_step06_sem_consulta_filtrada(s):
    ok_step06(s, query="SELECT sum(valor) FROM pedidos_parquet")
    result = run("step-06", s)
    assert not result.passed and "filtro" in result.message
def test_step06_consulta_leu_demais(s):
    ok_step06(s, scanned=3_900_000)
    result = run("step-06", s)
    assert not result.passed and "3900000" in result.message
def test_step06_limite_e_um_quarto_do_csv(s):
    ok_step06(s, scanned=CSV_BYTES // 4 - 1)
    assert run("step-06", s).passed is True
def test_step06_consulta_com_fonte_csv_nao_conta(s):
    ok_step06(s, query="SELECT sum(valor) FROM pedidos WHERE dt = '2026-03-10'")
    assert not run("step-06", s).passed
# --------------------------------------------------------------- step 08
def proj_params(**over):
    params = {"projection.enabled": "true", "projection.dt.type": "date", "projection.dt.range": "2026-03-01,NOW",
              "projection.dt.format": "yyyy-MM-dd", "storage.location.template": f"s3://{BUCKET}/pedidos/dt=${{dt}}/"}
    params.update(over)
    return {k: v for k, v in params.items() if v is not None}
def ok_step08(s, params=None, consultas=None):
    s.add("s3", "list_objects_v2", {"KeyCount": 1, "IsTruncated": False})
    s.add("glue", "get_table", table())
    s.add("glue", "get_partitions", partitions(lab03.DATAS + (lab03.NOVA_PARTICAO,)))
    s.add("glue", "get_table", table("pedidos_proj", Parameters=params or proj_params()))
    s.queries(*(consultas if consultas is not None else [("SELECT dt, count(*) FROM pedidos_proj GROUP BY dt", 4_500_000, "SUCCEEDED")]))
def test_step08_ok(s):
    ok_step08(s)
    assert run("step-08", s).passed is True
def test_step08_arquivo_nao_copiado(s):
    s.add("s3", "list_objects_v2", {"KeyCount": 0, "IsTruncated": False})
    result = run("step-08", s)
    assert not result.passed and "dt=2026-03-11" in result.message
def test_step08_tabela_pedidos_inexistente(s):
    s.add("s3", "list_objects_v2", {"KeyCount": 1, "IsTruncated": False})
    s.error("glue", "get_table", "EntityNotFoundException")
    result = run("step-08", s)
    assert not result.passed and "step 04" in result.message
def test_step08_particao_nao_registrada(s):
    s.add("s3", "list_objects_v2", {"KeyCount": 1, "IsTruncated": False})
    s.add("glue", "get_table", table())
    s.add("glue", "get_partitions", partitions(lab03.DATAS))
    result = run("step-08", s)
    assert not result.passed and "MSCK REPAIR TABLE" in result.hint
def test_step08_sem_tabela_com_projecao(s):
    s.add("s3", "list_objects_v2", {"KeyCount": 1, "IsTruncated": False})
    s.add("glue", "get_table", table())
    s.add("glue", "get_partitions", partitions(lab03.DATAS + (lab03.NOVA_PARTICAO,)))
    s.error("glue", "get_table", "EntityNotFoundException")
    result = run("step-08", s)
    assert not result.passed and "pedidos_proj" in result.message
@pytest.mark.parametrize("params,trecho", [
    (proj_params(**{"projection.enabled": "false"}), "projection.enabled"),
    (proj_params(**{"projection.enabled": None}), "projection.enabled"),
    (proj_params(**{"projection.dt.type": "enum"}), "projection.dt.type"),
    (proj_params(**{"projection.dt.range": "2026-03-01,2026-03-10"}), "não cobre"),
    (proj_params(**{"projection.dt.range": "2026-04-01,NOW"}), "não cobre"),
    (proj_params(**{"projection.dt.range": "2026-03-01"}), "não cobre"),
    (proj_params(**{"storage.location.template": None}), "storage.location.template"),
])
def test_step08_projecao_incompleta(s, params, trecho):
    ok_step08(s, params=params)
    result = run("step-08", s)
    assert not result.passed and trecho in result.message
@pytest.mark.parametrize("faixa", ["2026-03-01,NOW", "2026-03-01,NOW+1DAY", "2026-03-11,NOW", "2026-03-01,2026-03-11", "2026-03-01,2026-12-31"])
def test_step08_aceita_intervalos_que_cobrem_a_data(s, faixa):
    ok_step08(s, params=proj_params(**{"projection.dt.range": faixa}))
    assert run("step-08", s).passed is True
def test_step08_sem_consulta_em_pedidos_proj(s):
    ok_step08(s, consultas=[("SELECT count(*) FROM pedidos", 4_500_000, "SUCCEEDED")])
    result = run("step-08", s)
    assert not result.passed and "pedidos_proj" in result.message
# --------------------------------------------------------------- step 10
MEDIA = ("SELECT dt, id_loja, avg(receita) OVER (PARTITION BY id_loja ORDER BY dt "
         "ROWS BETWEEN 1 PRECEDING AND CURRENT ROW) AS media_movel FROM vw_vendas_diarias")
PIVOT = ("SELECT dt, sum(receita) FILTER (WHERE id_loja = '04') AS loja_04 FROM vw_vendas_diarias GROUP BY dt")
PIVOT_CASE = ("SELECT dt, sum(CASE WHEN id_loja = '04' THEN receita END) AS loja_04 FROM vw_vendas_diarias GROUP BY dt")
def ok_step10(s, consultas=None, **view_args):
    s.add("glue", "get_table", view(**view_args))
    s.queries(*(consultas if consultas is not None else [(MEDIA, 77_000, "SUCCEEDED"), (PIVOT, 77_000, "SUCCEEDED")]))
def test_step10_ok(s):
    ok_step10(s)
    assert run("step-10", s).passed is True
def test_step10_aceita_pivot_com_case(s):
    ok_step10(s, consultas=[(MEDIA, 77_000, "SUCCEEDED"), (PIVOT_CASE, 77_000, "SUCCEEDED")])
    assert run("step-10", s).passed is True
def test_step10_view_inexistente(s):
    s.error("glue", "get_table", "EntityNotFoundException")
    result = run("step-10", s)
    assert not result.passed and lab03.VIEW in result.message
def test_step10_tabela_no_lugar_de_view(s):
    ok_step10(s, table_type="EXTERNAL_TABLE")
    result = run("step-10", s)
    assert not result.passed and "view" in result.message
def test_step10_definicao_ilegivel(s):
    ok_step10(s, encoded=False)
    result = run("step-10", s)
    assert not result.passed and "definição" in result.message
@pytest.mark.parametrize("sql,trecho", [
    ("SELECT dt, id_loja, valor FROM pedidos_parquet WHERE status <> 'cancelado'", "agrupar"),
    ("SELECT dt, id_loja, count(*) FROM pedidos_parquet WHERE status <> 'cancelado' GROUP BY dt, id_loja", "agrupar"),
    ("SELECT dt, id_loja, sum(valor) FROM pedidos_parquet GROUP BY dt, id_loja", "cancelados"),
    ("SELECT dt, id_loja, sum(valor) FROM outra WHERE status <> 'cancelado' GROUP BY dt, id_loja", "pedidos"),
])
def test_step10_view_incompleta(s, sql, trecho):
    ok_step10(s, sql=sql)
    result = run("step-10", s)
    assert not result.passed and trecho in result.message
def test_step10_sem_media_movel(s):
    ok_step10(s, consultas=[(PIVOT, 77_000, "SUCCEEDED")])
    result = run("step-10", s)
    assert not result.passed and "média móvel" in result.message
def test_step10_media_sem_quadro_nao_conta(s):
    sem_quadro = "SELECT dt, avg(receita) OVER (PARTITION BY id_loja ORDER BY dt) FROM vw_vendas_diarias"
    ok_step10(s, consultas=[(sem_quadro, 77_000, "SUCCEEDED"), (PIVOT, 77_000, "SUCCEEDED")])
    assert "média móvel" in run("step-10", s).message
def test_step10_sem_pivot(s):
    ok_step10(s, consultas=[(MEDIA, 77_000, "SUCCEEDED")])
    result = run("step-10", s)
    assert not result.passed and "pivot" in result.message
def test_step10_consulta_com_falha_nao_conta(s):
    ok_step10(s, consultas=[(MEDIA, 0, "FAILED"), (PIVOT, 77_000, "SUCCEEDED")])
    assert "média móvel" in run("step-10", s).message
# --------------------------------------------------------------- step 13
CODIGO = "df = spark.sql('SELECT * FROM workshop_lab_03_anycompany.pedidos_parquet')"
def sessao(state="TERMINATED", sid="sess-1"):
    return {"SessionId": sid, "Status": {"State": state}}
def ok_step13(s, sessoes=None, calculos=None, codigo=CODIGO):
    s.add("athena", "list_sessions", {"Sessions": sessoes if sessoes is not None else [sessao()]})
    for calc_list in (calculos if calculos is not None else [[("calc-1", "COMPLETED")]]):
        s.add("athena", "list_calculation_executions", {"Calculations": [
            {"CalculationExecutionId": c, "Status": {"State": st}} for c, st in calc_list]})
        for c, st in calc_list:
            if st == "COMPLETED":
                s.add("athena", "get_calculation_execution_code", {"CodeBlock": codigo})
def test_step13_ok(s):
    ok_step13(s)
    result = run("step-13", s)
    assert result.passed is True and "encerre" not in result.message
def test_step13_avisa_quando_a_sessao_continua_ativa(s):
    ok_step13(s, sessoes=[sessao("IDLE")])
    result = run("step-13", s)
    assert result.passed is True and "encerre" in result.message
def test_step13_workgroup_inexistente(s):
    s.error("athena", "list_sessions", "InvalidRequestException")
    result = run("step-13", s)
    assert not result.passed and "não existe" in result.message
def test_step13_sem_sessao(s):
    ok_step13(s, sessoes=[])
    result = run("step-13", s)
    assert not result.passed and "Não há sessão" in result.message
def test_step13_calculo_nao_concluido(s):
    ok_step13(s, calculos=[[("calc-1", "FAILED")]])
    assert not run("step-13", s).passed
def test_step13_codigo_sem_pedidos(s):
    ok_step13(s, codigo="print('oi')")
    result = run("step-13", s)
    assert not result.passed and "pedidos" in result.message
def test_step13_procura_em_todas_as_sessoes(s):
    ok_step13(s, sessoes=[sessao(sid="a"), sessao(sid="b")],
              calculos=[[("c1", "FAILED")], [("c2", "COMPLETED")]])
    assert run("step-13", s).passed is True
# --------------------------------------------------------------- despacho
def test_step_desconhecido_nao_valida(s):
    assert run("step-99", s).passed is False
def test_todos_os_steps_task_do_metadata_tem_validador():
    from pathlib import Path
    meta = json.loads((Path(__file__).resolve().parents[2] / "labs" / "lab-03" / "metadata.json").read_text())
    tasks = {st["step_id"] for st in meta["steps"] if st["type"] == "task"}
    assert tasks == set(lab03.STEP_VALIDATORS)
