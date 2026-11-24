"""Testes de exemplo de `scripts/e2e_modulo.py` (sem AWS, Docker nem rede).

**Validates: Requirements 7.5, 7.7, 10.4**
"""
import importlib.util
import re
import sys
from pathlib import Path
from unittest.mock import MagicMock

import pytest

ROOT = Path(__file__).resolve().parents[2]
LABS = ROOT / "labs"
MODULOS = ("lab-01", "lab-02")


@pytest.fixture(scope="module")
def e2e():
    if str(ROOT) not in sys.path:
        sys.path.insert(0, str(ROOT))
    spec = importlib.util.spec_from_file_location("e2e_modulo", ROOT / "scripts" / "e2e_modulo.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _tipos_do_stack(lab_id):
    texto = (LABS / lab_id / "cloudformation" / "stack.yaml").read_text(encoding="utf-8")
    return sorted(set(re.findall(r"^\s+Type:\s*([A-Za-z0-9:]+)\s*$", texto, re.MULTILINE)) - {"String"})


# Requirement 7.5: todo tipo de recurso dos stack.yaml tem verificador em AwsAccount.exists.
@pytest.mark.parametrize("lab_id", MODULOS)
def test_todo_tipo_do_stack_tem_verificador(e2e, lab_id):
    tipos = _tipos_do_stack(lab_id)
    assert tipos, "nenhum Type encontrado em %s" % lab_id
    conta = e2e.AwsAccount(session=MagicMock(), region="us-east-1", env={})
    for tipo in tipos:
        assert tipo in e2e.CFN_TYPE_KINDS, "tipo sem mapeamento para verificador: %s" % tipo
        kind = e2e.CFN_TYPE_KINDS[tipo]
        if kind is None:
            # Tipo que some junto com o recurso pai: precisa haver um pai verificado no stack.
            assert any(e2e.CFN_TYPE_KINDS.get(t) for t in tipos), tipo
            continue
        assert kind in e2e._VERIFIED_KINDS, "kind sem verificador: %s" % kind
        try:
            conta.exists(e2e.Resource(kind, "ident-ficticio", "us-east-1"))
        except e2e.UnverifiableKind:
            pytest.fail("AwsAccount.exists não verifica %s (%s)" % (kind, tipo))
        except Exception:  # noqa: BLE001 - só importa que o tipo seja verificável
            pass


def test_tipo_sem_verificador_levanta_unverifiable_kind(e2e):
    conta = e2e.AwsAccount(session=MagicMock(), region="us-east-1", env={})
    with pytest.raises(e2e.UnverifiableKind):
        conta.exists(e2e.Resource("cfn:AWS::Inexistente::Tipo", "x"))


# Requirement 7.7: um módulo por execução.
@pytest.mark.parametrize("argv", [["01", "02"], ["lab-01", "lab-02"], ["1", "2"]])
def test_dois_modulos_no_argv_saem_com_2(e2e, argv):
    chamadas = []

    def falha(*_a, **_k):
        chamadas.append(1)
        raise AssertionError("nenhuma dependência pode ser chamada")

    deps = e2e.Deps(
        out=falha, ask=falha, check_port=falha, export_credentials=falha,
        docker_available=falha, caller_identity=falha, platform_up=falha,
        platform_down=falha, platform_refresh=falha, env={},
    )
    assert e2e.main(argv, deps=deps, env={}) == e2e.EXIT_USAGE == 2
    assert chamadas == []


# Requirement 10.4: o step-15 (opcional, Módulo 01) fica fora do e2e.
def test_steps_exercitados_do_modulo_01_nao_incluem_step_15(e2e):
    steps = e2e.task_step_ids("lab-01")
    assert steps, "o Módulo 01 precisa ter steps de prática"
    assert "step-15" not in steps
    assert "step-15" not in e2e.build_solvers("lab-01")
    assert set(steps) == set(e2e.build_solvers("lab-01"))
