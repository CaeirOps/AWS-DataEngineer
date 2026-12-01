"""Limpeza das ENIs do Glue no template da prática JDBC (step-13). Nenhum teste usa a AWS."""

import re
from pathlib import Path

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
    assert re.search(r"try:\n\s+apagar_enis_do_glue\(props\)\n\s+except Exception", TEMPLATE)
