"""Limpeza das ENIs do Glue no template da prática JDBC (step-13). Nenhum teste usa a AWS."""

import re
import sys
import types
from pathlib import Path
from unittest import mock

import pytest
import yaml

TEMPLATE = (Path(__file__).resolve().parents[2] / "labs" / "lab-02" / "cloudformation" / "jdbc-opcional.yaml").read_text(
    encoding="utf-8"
)


def _bloco(sid: str) -> str:
    inicio = TEMPLATE.index(f"Sid: {sid}")
    return TEMPLATE[inicio : TEMPLATE.index("- Sid:", inicio + 1)]


def test_listar_enis_nao_aceita_escopo_e_fica_na_regiao():
    bloco = _bloco("ListarInterfacesDeRede")
    assert "ec2:DescribeNetworkInterfaces" in bloco
    assert 'Resource: "*"' in bloco
    assert "aws:RequestedRegion" in bloco


def test_apagar_enis_restrito_as_subnets_da_stack_e_a_regiao():
    bloco = _bloco("ApagarInterfacesDoGlueNasSubnets")
    assert re.search(r"Action: ec2:DeleteNetworkInterface\n", bloco)
    assert "ec2:Subnet" in bloco and "subnet/${SubnetA}" in bloco and "subnet/${SubnetB}" in bloco
    assert "aws:RequestedRegion" in bloco
    assert 'Resource: "*"' not in bloco


def test_recurso_de_limpeza_recebe_subnets_e_role_do_crawler():
    recurso = TEMPLATE[TEMPLATE.index("  LimpezaDoGlue:") : TEMPLATE.index("\nOutputs:")]
    assert "CrawlerRoleArn: !GetAtt CrawlerRole.Arn" in recurso
    assert "- !Ref SubnetA" in recurso and "- !Ref SubnetB" in recurso


def test_limpeza_das_enis_so_registra_falha():
    assert "Attached to Glue using role*" in TEMPLATE
    assert re.search(r"try:\n\s+espera = [^\n]+\n\s+apagar_enis_do_glue\(props, espera\)\n\s+except Exception", TEMPLATE)


# --- Executa o código embutido da função de limpeza com boto3, sleep e relógio simulados ---

ROLE_ARN = "arn:aws:iam::000000000000:role/papel-do-crawler"
PROPS = {"CrawlerRoleArn": ROLE_ARN, "SubnetIds": ["subnet-a", "subnet-b"]}


class _Loader(yaml.SafeLoader):
    pass


_Loader.add_multi_constructor("!", lambda loader, suffix, node: None)


def _codigo_da_funcao() -> str:
    modelo = yaml.load(TEMPLATE, Loader=_Loader)
    return modelo["Resources"]["CleanupFunction"]["Properties"]["Code"]["ZipFile"]


class _Relogio:
    def __init__(self):
        self.agora = 0.0
        self.pausas = []

    def time(self):
        return self.agora

    def sleep(self, segundos):
        self.pausas.append(segundos)
        self.agora += segundos


class _Ec2:
    """Cada chamada de describe devolve o próximo estado da lista; o último se repete."""

    def __init__(self, estados, falhas=()):
        self.estados, self.apagadas, self.falhas, self.consultas = estados, [], set(falhas), 0

    def describe_network_interfaces(self, **kwargs):
        estado = self.estados[min(self.consultas, len(self.estados) - 1)]
        self.consultas += 1
        return {"NetworkInterfaces": [
            {"NetworkInterfaceId": i, "Status": st, "Description": f"Attached to Glue using role: {nome}"}
            for i, st, nome in estado]}

    def delete_network_interface(self, NetworkInterfaceId):
        if NetworkInterfaceId in self.falhas:
            raise RuntimeError("UnauthorizedOperation")
        self.apagadas.append(NetworkInterfaceId)


@pytest.fixture
def funcao():
    boto3 = types.ModuleType("boto3")
    boto3.client = lambda *a, **k: mock.MagicMock()
    relogio = _Relogio()
    with mock.patch.dict(sys.modules, {"boto3": boto3}):
        espaco = {}
        exec(_codigo_da_funcao(), espaco)
    espaco["time"] = relogio
    return espaco, relogio


def test_eni_em_uso_que_fica_disponivel_e_apagada(funcao):
    espaco, relogio = funcao
    ec2 = _Ec2([
        [("eni-1", "in-use", "papel-do-crawler"), ("eni-2", "in-use", "papel-do-crawler")],
        [("eni-1", "in-use", "papel-do-crawler"), ("eni-2", "available", "papel-do-crawler")],
        [("eni-1", "available", "papel-do-crawler")],
        [],
    ])
    espaco["ec2"] = ec2
    espaco["apagar_enis_do_glue"](PROPS, 780)
    assert ec2.apagadas == ["eni-2", "eni-1"]
    assert relogio.pausas == [15, 15]  # consulta a cada 15 segundos, para ao não restar nenhuma


def test_sem_enis_termina_sem_esperar(funcao):
    espaco, relogio = funcao
    ec2 = _Ec2([[]])
    espaco["ec2"] = ec2
    espaco["apagar_enis_do_glue"](PROPS, 780)
    assert ec2.apagadas == [] and relogio.pausas == [] and ec2.consultas == 1


def test_eni_de_outra_role_nunca_e_apagada(funcao):
    espaco, relogio = funcao
    ec2 = _Ec2([[("eni-x", "available", "outra-role")], []])
    espaco["ec2"] = ec2
    espaco["apagar_enis_do_glue"](PROPS, 780)
    assert ec2.apagadas == []


def test_falha_de_exclusao_e_tolerada_e_a_espera_acaba_no_limite(funcao):
    espaco, relogio = funcao
    ec2 = _Ec2([[("eni-1", "available", "papel-do-crawler")]], falhas={"eni-1"})
    espaco["ec2"] = ec2
    espaco["apagar_enis_do_glue"](PROPS, 780)  # não levanta exceção
    assert relogio.agora >= 780 and set(relogio.pausas) == {15}
    assert relogio.agora < 780 + 15


def test_eni_que_nunca_e_liberada_nao_passa_do_limite(funcao):
    espaco, relogio = funcao
    ec2 = _Ec2([[("eni-1", "in-use", "papel-do-crawler")]])
    espaco["ec2"] = ec2
    espaco["apagar_enis_do_glue"](PROPS, 780)
    assert ec2.apagadas == [] and 780 <= relogio.agora < 795


def test_limite_cabe_no_timeout_da_funcao():
    modelo = yaml.load(TEMPLATE, Loader=_Loader)["Resources"]
    timeout = modelo["CleanupFunction"]["Properties"]["Timeout"]
    assert timeout == 900
    assert modelo["LimpezaDoGlue"]["Properties"]["ServiceTimeout"] > timeout
    assert "min(780, context.get_remaining_time_in_millis() / 1000 - 60)" in TEMPLATE
