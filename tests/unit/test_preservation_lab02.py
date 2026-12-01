"""Preservação do Módulo 02 durante o diagnóstico da prática JDBC (issue #20).

**Feature: jdbc-crawler-practice-fix, Property 2: Preservation**
**Validates: Requirements 3.1, 3.2, 3.3, 3.4, 3.5, 3.6**

Metodologia de observação primeiro: estes testes fixam o comportamento do
Módulo 02 que já existe na `release/v0.3.0` e precisam passar antes e depois
da correção. Nenhum deles usa a AWS.
"""

import os
import shutil
import subprocess
import tempfile
from fractions import Fraction
from pathlib import Path

import pytest
import yaml
from hypothesis import HealthCheck, given, settings, strategies as st

from app.lab_catalog import LabCatalog, default_labs_dir
from app.progress_store import ProgressStore
from app.quiz import grade

LAB_ID = "lab-02"
REPO_ROOT = Path(__file__).resolve().parents[2]
LAB_DIR = REPO_ROOT / "labs" / LAB_ID
# Passos que a correção não pode alterar (design da spec, requisito 3.1).
PRESERVED_STEPS = [f"step-{n:02d}" for n in range(1, 12)] + ["step-15", "step-16"]
BASE_REF = os.environ.get("PRESERVATION_BASE_REF", "origin/release/v0.3.0")

# Tipos de recurso de banco ou cobrados por hora que a prática obrigatória do
# Módulo 02 não pode criar (requisito 3.3).
FORBIDDEN_PREFIXES = (
    "AWS::RDS::",
    "AWS::Redshift",
    "AWS::DocDB::",
    "AWS::Neptune",
    "AWS::DynamoDB::",
    "AWS::ElastiCache::",
    "AWS::EMR::",
    "AWS::MSK::",
    "AWS::OpenSearch",
    "AWS::Elasticsearch::",
    "AWS::DMS::",
    "AWS::MWAA::",
    "AWS::Kinesis::",
    "AWS::KinesisAnalytics",
    "AWS::EC2::Instance",
    "AWS::EC2::NatGateway",
    "AWS::EC2::VPCEndpoint",
    "AWS::EC2::FlowLog",
    "AWS::Glue::DevEndpoint",
    "AWS::SageMaker::",
)


@pytest.fixture(scope="module")
def catalog():
    return LabCatalog(default_labs_dir())


@pytest.fixture(scope="module")
def lab(catalog):
    meta = catalog.get_lab(LAB_ID)
    assert meta is not None
    return meta


# ----------------------------------------------------------------------
# Progresso salvo e recuperado
# ----------------------------------------------------------------------


@settings(max_examples=40, deadline=None, suppress_health_check=[HealthCheck.function_scoped_fixture])
@given(data=st.data())
def test_progress_of_visited_steps_is_preserved(lab, data):
    """Para qualquer conjunto de passos visitados, o progresso salvo é o recuperado."""
    visitable = [s.step_id for s in lab.steps if s.type not in ("task", "quiz")]
    visited = data.draw(st.lists(st.sampled_from(visitable), max_size=20))
    tmp = tempfile.mkdtemp(prefix="preservation-")
    try:
        path = os.path.join(tmp, "progress.json")
        store = ProgressStore(path)
        for step_id in visited:
            store.mark_visited(LAB_ID, step_id, lab)
        saved = store.get_lab_progress(LAB_ID)
        recovered = ProgressStore(path).get_lab_progress(LAB_ID)
        assert recovered == saved
        passed = {sid for sid, st_ in saved["steps"].items() if st_["status"] == "passed"}
        assert passed == set(visited)
        assert all(st_["attempts"] == 0 for st_ in saved["steps"].values())
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


# ----------------------------------------------------------------------
# Correção do quiz do step-14 no servidor
# ----------------------------------------------------------------------


@settings(max_examples=60, deadline=None, suppress_health_check=[HealthCheck.function_scoped_fixture])
@given(data=st.data())
def test_quiz_grading_is_preserved(catalog, data):
    """Para qualquer resposta gerada, a nota segue a regra observada: conjunto igual ao gabarito."""
    quiz = catalog.get_quiz(LAB_ID, "step-14")
    answers = {}
    for question in quiz.questions:
        ids = [o.option_id for o in question.options]
        answers[question.question_id] = data.draw(st.lists(st.sampled_from(ids), unique=True, max_size=len(ids)))
    result = grade(quiz, answers)
    expected_right = sum(
        1 for q in quiz.questions if frozenset(answers[q.question_id]) == q.correct
    )
    assert result["right"] == expected_right
    assert result["total"] == len(quiz.questions)
    assert result["score"] == float(Fraction(expected_right, len(quiz.questions)))
    assert result["passed"] == (Fraction(expected_right, len(quiz.questions)) >= Fraction(str(quiz.pass_score)))


def test_quiz_correct_answers_pass_and_empty_answers_fail(catalog):
    quiz = catalog.get_quiz(LAB_ID, "step-14")
    perfect = grade(quiz, {q.question_id: sorted(q.correct) for q in quiz.questions})
    assert perfect["right"] == perfect["total"] and perfect["passed"] is True
    empty = grade(quiz, {})
    assert empty["right"] == 0 and empty["passed"] is False


# ----------------------------------------------------------------------
# Conteúdo dos passos preservados idêntico ao da release
# ----------------------------------------------------------------------


def _git(*args):
    return subprocess.run(
        ["git", *args], cwd=REPO_ROOT, capture_output=True, text=True, check=False
    )


def _base_blobs():
    """Mapa caminho -> hash do blob de `labs/lab-02/steps` na release de base."""
    if _git("rev-parse", "--verify", "--quiet", f"{BASE_REF}^{{commit}}").returncode != 0:
        pytest.skip(f"referência {BASE_REF} indisponível (use git fetch ou PRESERVATION_BASE_REF)")
    out = _git("ls-tree", "-r", BASE_REF, "labs/lab-02/steps").stdout
    blobs = {}
    for line in out.splitlines():
        meta, name = line.split("\t", 1)
        blobs[name] = meta.split()[2]
    return blobs


@settings(max_examples=len(PRESERVED_STEPS) * 2, deadline=None)
@given(step=st.sampled_from(PRESERVED_STEPS))
def test_preserved_steps_match_release(step):
    """Para qualquer passo preservado, os arquivos são idênticos aos da release."""
    blobs = _base_blobs()
    prefix = f"labs/lab-02/steps/{step}/"
    base = {name: sha for name, sha in blobs.items() if name.startswith(prefix)}
    assert base, f"{step} não existe na {BASE_REF}"
    current = {}
    for file in (LAB_DIR / "steps" / step).rglob("*"):
        if file.is_file():
            rel = file.relative_to(REPO_ROOT).as_posix()
            current[rel] = _git("hash-object", str(file)).stdout.strip()
    assert current == base


# ----------------------------------------------------------------------
# stack.yaml do Módulo 02 sem banco nem recurso cobrado por hora
# ----------------------------------------------------------------------


class _CfnLoader(yaml.SafeLoader):
    pass


def _any_tag(loader, suffix, node):
    if isinstance(node, yaml.ScalarNode):
        return loader.construct_scalar(node)
    if isinstance(node, yaml.SequenceNode):
        return loader.construct_sequence(node)
    return loader.construct_mapping(node)


_CfnLoader.add_multi_constructor("!", _any_tag)


def _stack_resources():
    template = yaml.load((LAB_DIR / "cloudformation" / "stack.yaml").read_text(encoding="utf-8"), Loader=_CfnLoader)
    return template["Resources"]


@settings(max_examples=50, deadline=None)
@given(data=st.data())
def test_stack_has_no_database_or_hourly_resource(data):
    resources = _stack_resources()
    name = data.draw(st.sampled_from(sorted(resources)))
    rtype = resources[name]["Type"]
    assert not rtype.startswith(FORBIDDEN_PREFIXES), f"{name} ({rtype})"


def test_stack_has_no_jdbc_connection():
    """A prática JDBC não faz parte da stack obrigatória (ADR-0012)."""
    assert "AWS::Glue::Connection" not in {r["Type"] for r in _stack_resources().values()}


def test_optional_practice_template_is_not_the_module_stack():
    """A prática JDBC opcional (step-13) usa a stack separada `jdbc-opcional.yaml`.

    O catálogo e o deploy do módulo só leem `cloudformation/stack.yaml`, e o template
    de diagnóstico continua fora do módulo.
    """
    lab = LabCatalog(default_labs_dir()).get_lab(LAB_ID)
    assert lab is not None
    assert {s.step_id for s in lab.steps} == {
        f"step-{n:02d}" for n in (*range(1, 17),)
    }
    optional = [s.step_id for s in lab.steps if s.optional]
    assert optional == ["step-13"]
