"""Testes de exemplo de `scripts/e2e_modulo.py` (sem AWS, Docker nem rede).

**Validates: Requirements 7.5, 7.7, 7.9, 10.1, 10.3, 10.4**
"""
import importlib.util
import re
import sys
from pathlib import Path
from types import SimpleNamespace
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
    sys.modules[spec.name] = module  # o @dataclass consulta sys.modules ao resolver anotações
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


# Requirement 7.9: Ctrl+C durante o deploy e durante os steps, com Deps falsas.
class _Registro:
    """Fakes de API, conta AWS e Plataforma que gravam a ordem das chamadas."""

    def __init__(self, interromper_em, sobras=False):
        self.eventos = []
        self.interromper_em = interromper_em
        self.sobras = sobras
        self.tempo = 0.0
        self.teardown_feito = False

    # Relógio falso: o sleep avança o tempo, sem espera real.
    def clock(self):
        return self.tempo

    def sleep(self, segundos):
        self.tempo += segundos

    def _ponto(self, nome):
        self.eventos.append(nome)
        if self.interromper_em == nome:
            raise KeyboardInterrupt

    # API da Plataforma
    def deploy(self, _lab):
        self._ponto("deploy")
        return {}

    def stack_status(self, _lab):
        if self.teardown_feito:
            return None
        return {"status": "CREATE_COMPLETE"}

    def validate(self, _lab, _step, context=None):
        self._ponto("validate")
        return {"passed": False, "message": "", "hint": ""}

    def teardown(self, _lab):
        self.eventos.append("teardown")
        self.teardown_feito = True
        return {}

    def session(self):
        return {"status": "active", "seconds_remaining": 100000}

    # Conta AWS
    def preexisting(self, _lab):
        return []

    def stack_resources(self, _lab):
        return []

    def exists(self, recurso):
        self.eventos.append("exists:%s" % recurso.kind)
        return self.sobras and recurso.kind == "stack"

    def delete(self, _recurso, _ledger):
        self.eventos.append("delete")
        return True

    def platform_down(self):
        self.eventos.append("platform_down")
        return True


def _executa(e2e, interromper_em, sobras=False):
    reg = _Registro(interromper_em, sobras)

    def solver_act(_ctx):
        reg._ponto("act")

    solver = SimpleNamespace(act=solver_act, wrong=None)
    primeiro = e2e.task_step_ids("lab-01")[0]
    deps = e2e.Deps(
        out=lambda _t: None,
        ask=lambda _p: "sim",
        check_port=lambda _p: True,
        export_credentials=lambda *_a, **_k: None,
        docker_available=lambda: True,
        caller_identity=lambda: "conta-ficticia",
        platform_up=lambda: True,
        platform_down=reg.platform_down,
        platform_refresh=lambda: True,
        api=reg,
        aws=reg,
        solvers={primeiro: solver},
        clock=reg.clock,
        sleep=reg.sleep,
        env={},
    )
    return e2e.run_e2e("lab-01", deps), reg.eventos


@pytest.mark.parametrize("ponto", ["deploy", "validate", "act"])
def test_ctrl_c_faz_teardown_confere_sobras_e_sai_com_130(e2e, ponto):
    codigo, eventos = _executa(e2e, ponto)
    assert codigo == e2e.EXIT_INTERRUPTED == 130
    assert eventos.count(ponto) == 1
    assert eventos.count("teardown") == 1
    assert eventos.count("exists:stack") == 1  # conferência de Sobras
    assert eventos.index("teardown") > eventos.index(ponto)
    assert eventos.index("exists:stack") > eventos.index("teardown")
    assert eventos.count("platform_down") == 1
    assert eventos[-1] == "platform_down"


@pytest.mark.parametrize("ponto", ["deploy", "validate", "act"])
def test_ctrl_c_com_sobras_sai_com_4(e2e, ponto):
    codigo, eventos = _executa(e2e, ponto, sobras=True)
    assert codigo == e2e.EXIT_LEFTOVERS == 4
    assert eventos.count("teardown") == 1
    assert "exists:stack" in eventos[eventos.index("teardown"):]
    assert eventos[-1] == "platform_down"
