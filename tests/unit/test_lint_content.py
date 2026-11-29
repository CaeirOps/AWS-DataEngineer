"""Exemplos por regra do lint de conteúdo (`scripts/lint_content.py`, ADR-0014).

Para cada regra de P1 há um exemplo que passa (o módulo válido do construtor) e
um que falha (um defeito injetado). Os testes não usam AWS nem rede.
"""
import ast
import importlib.util
import itertools
import json
import re
import subprocess
import sys
from pathlib import Path

import pytest

from app import quiz as quiz_module
from tests.unit.lint_content_builder import DEFECTS, LAB_IDS, build_labs

ROOT = Path(__file__).resolve().parents[2]
_SPEC = importlib.util.spec_from_file_location("lint_content", ROOT / "scripts" / "lint_content.py")
lint = importlib.util.module_from_spec(_SPEC)
sys.modules[_SPEC.name] = lint  # o @dataclass consulta sys.modules ao resolver anotações
_SPEC.loader.exec_module(lint)


def _rules(violations):
    return {v.rule for v in violations}


# ---- exemplos que passam -----------------------------------------------------


def test_modulos_validos_nao_geram_violacao(tmp_path):
    labs = build_labs(tmp_path)
    assert lint.lint_all(labs) == []


def test_modulo_00_teorico_sem_infraestrutura_e_aceito(tmp_path):
    labs = build_labs(tmp_path)
    assert not (labs / "lab-00" / "cloudformation").exists()
    assert lint.lint_module(labs, "lab-00") == []


def test_exemplos_dentro_de_codigo_e_sigla_usd_sozinha_nao_geram_violacao(tmp_path):
    # O conteúdo válido do construtor traz `> [!NOTE]`, `![](x.png)`, `$1` e "USD" em código ou sem valor.
    labs = build_labs(tmp_path)
    texto = (labs / "lab-01" / "steps" / "step-01" / "content.md").read_text(encoding="utf-8")
    assert "[!NOTE]" in texto and "echo $1" in texto and "USD" in texto
    assert lint.lint_module(labs, "lab-01") == []


# ---- exemplos que falham, um por defeito --------------------------------------


@pytest.mark.parametrize("defect,rule", sorted(DEFECTS.items()))
def test_defeito_injetado_e_acusado_pela_regra_certa(tmp_path, defect, rule):
    labs = build_labs(tmp_path, defect=defect, lab_id="lab-01")
    violations = lint.lint_all(labs)
    assert violations, f"o defeito {defect} não foi detectado"
    assert _rules(violations) == {rule}
    assert all("lab-01" in v.path or v.path.startswith("labs/lab-01") for v in violations)


@pytest.mark.parametrize("lab_id", LAB_IDS)
def test_defeito_de_conteudo_e_detectado_em_cada_modulo_alvo(tmp_path, lab_id):
    labs = build_labs(tmp_path, defect="usd-simbolo", lab_id=lab_id)
    violations = lint.lint_all(labs)
    assert _rules(violations) == {"USD"}
    assert all(f"labs/{lab_id}/" in v.path for v in violations)


@pytest.mark.parametrize("defect", ["preco-host-parecido", "preco-host-arroba"])
def test_preco_link_recusa_host_que_apenas_comeca_com_aws_amazon_com(tmp_path, defect):
    labs = build_labs(tmp_path, defect=defect)
    violations = lint.lint_all(labs)
    assert _rules(violations) == {"PRECO-LINK"}
    assert violations[0].line > 0


def test_preco_link_em_metadata_informa_o_arquivo(tmp_path):
    labs = build_labs(tmp_path, defect="preco-metadata")
    (violation,) = lint.lint_all(labs)
    assert violation.path == "labs/lab-01/metadata.json"
    assert violation.rule == "PRECO-LINK"


def test_usd_informa_arquivo_e_linha(tmp_path):
    labs = build_labs(tmp_path, defect="usd-simbolo")
    (violation,) = lint.lint_all(labs)
    assert violation.path == "labs/lab-01/steps/step-01/content.md"
    assert violation.line > 0


def test_destaque_invalido_informa_o_marcador(tmp_path):
    labs = build_labs(tmp_path, defect="destaque-invalido")
    (violation,) = lint.lint_all(labs)
    assert "[!NOTE]" in violation.message


# ---- QUIZ-EXPLICACAO ------------------------------------------------------------


@pytest.mark.parametrize(
    "defect,prefixo",
    [("quiz-explicacao-correta", "Correta."), ("quiz-explicacao-incorreta", "Incorreta.")],
)
def test_quiz_explicacao_cita_modulo_questao_e_alternativa(tmp_path, defect, prefixo):
    labs = build_labs(tmp_path, defect=defect, lab_id="lab-02")
    (violation,) = lint.lint_all(labs)
    assert violation.rule == "QUIZ-EXPLICACAO"
    assert "lab-02" in violation.message
    assert "'q1'" in violation.message
    assert "alternativa '" in violation.message
    assert f'"{prefixo}"' in violation.message
    assert violation.path.startswith("labs/lab-02/")


def test_quiz_explicacao_da_correta_sem_prefixo_aponta_a_alternativa_correta(tmp_path):
    labs = build_labs(tmp_path, defect="quiz-explicacao-correta")
    (violation,) = lint.lint_all(labs)
    assert "alternativa 'a'" in violation.message  # q1: a correta é a posição 1


def test_quiz_explicacao_da_incorreta_sem_prefixo_aponta_a_primeira_incorreta(tmp_path):
    labs = build_labs(tmp_path, defect="quiz-explicacao-incorreta")
    (violation,) = lint.lint_all(labs)
    assert "alternativa 'b'" in violation.message  # q1: a primeira incorreta é a posição 2


# ---- QUIZ-VIES ------------------------------------------------------------------


def test_quiz_vies_informa_modulo_posicao_e_fracao(tmp_path):
    labs = build_labs(tmp_path, defect="quiz-vies")
    (violation,) = lint.lint_all(labs)
    assert violation.rule == "QUIZ-VIES"
    assert "lab-01" in violation.message
    assert "posição 1" in violation.message
    assert "60%" in violation.message and "3 de 5" in violation.message


# ---- módulo ausente e linha de comando -----------------------------------------


def test_modulo_ausente_e_informado(tmp_path):
    labs = build_labs(tmp_path, modules=("lab-00", "lab-01"))
    (violation,) = lint.lint_all(labs)
    assert violation.rule == "MODULO-AUSENTE"
    assert "lab-02" in violation.message


def test_main_sem_violacao_sai_com_0(tmp_path, capsys):
    labs = build_labs(tmp_path)
    assert lint.main(["--labs-dir", str(labs)]) == 0
    assert "nenhuma violação em 3 módulos" in capsys.readouterr().out


def test_main_com_violacao_imprime_a_linha_e_sai_com_1(tmp_path, capsys):
    labs = build_labs(tmp_path, defect="usd-simbolo")
    assert lint.main(["--labs-dir", str(labs)]) == 1
    saida = capsys.readouterr().out.splitlines()
    assert saida[0].startswith("labs/lab-01/steps/step-01/content.md:")
    assert "[USD]" in saida[0]
    assert saida[-1] == "Lint de conteúdo: 1 violações em 1 arquivos."


def test_main_com_modulo_ausente_sai_com_1_e_cita_o_modulo(tmp_path, capsys):
    labs = build_labs(tmp_path, modules=("lab-00", "lab-02"))
    assert lint.main(["--labs-dir", str(labs)]) == 1
    saida = capsys.readouterr().out
    assert "[MODULO-AUSENTE]" in saida and "lab-01" in saida


def test_main_com_argumento_desconhecido_sai_com_2(capsys):
    assert lint.main(["--nao-existe"]) == 2
    capsys.readouterr()


# ---- dependências e marcadores (Requirements 2.6 e 3.5) -------------------------

_FALLBACK_STDLIB = {
    "__future__", "argparse", "ast", "collections", "dataclasses", "fractions", "json", "pathlib",
    "re", "sys", "typing", "urllib", "os", "enum", "functools", "itertools", "hashlib", "math",
}
_STDLIB = set(getattr(sys, "stdlib_module_names", _FALLBACK_STDLIB)) | {"__future__"}
_LOCAL_ALLOWED = {"app.quiz", "app.errors"}


def _imported_modules(path):
    tree = ast.parse(path.read_text(encoding="utf-8"))
    found = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            found.extend(alias.name for alias in node.names)
        elif isinstance(node, ast.ImportFrom):
            assert node.level == 0, f"{path.name}: import relativo"
            found.append(node.module)
    return found


@pytest.mark.parametrize("relative", ["scripts/lint_content.py", "app/quiz.py", "app/errors.py"])
def test_modulos_do_lint_importam_so_a_biblioteca_padrao(relative):
    for name in _imported_modules(ROOT / relative):
        top = name.split(".")[0]
        assert top in _STDLIB or name in _LOCAL_ALLOWED, f"{relative} importa {name}"


def _js_callouts():
    source = (ROOT / "app" / "static" / "js" / "markdown.js").read_text(encoding="utf-8")
    block = re.search(r"export const CALLOUTS = Object\.freeze\(\{(.*?)\}\)", source, re.S)
    assert block, "CALLOUTS não encontrado em markdown.js"
    return dict(re.findall(r'([A-Z]+)\s*:\s*"([^"]+)"', block.group(1)))


def test_lint_aceita_exatamente_os_marcadores_do_renderizador():
    js = _js_callouts()
    assert js and dict(lint.CALLOUTS) == js


def test_lint_aceita_cada_marcador_do_renderizador_e_recusa_outro(tmp_path):
    labs = build_labs(tmp_path)
    content = labs / "lab-01" / "steps" / "step-01" / "content.md"
    original = content.read_text(encoding="utf-8")
    for marker in _js_callouts():
        content.write_text(original + f"\n> [!{marker}]\n> texto\n", encoding="utf-8")
        assert lint.lint_module(labs, "lab-01") == [], marker
    content.write_text(original + "\n> [!NOTE]\n> texto\n", encoding="utf-8")
    assert _rules(lint.lint_module(labs, "lab-01")) == {"DESTAQUE"}


def test_linha_de_violacao_nao_comeca_com_comando_de_workflow():
    violation = lint.Violation("::error::x", 3, "USD", "texto\nsegunda linha")
    linha = violation.format()
    assert not linha.startswith("::")
    assert "\n" not in linha


# ---- lint bloqueante sobre os labs/ reais (Requirements 3.1 a 3.3, 5.5, 6.3) --
def test_labs_reais_nao_tem_violacao_de_lint():
    """Roda o lint nos Módulos 00, 01 e 02 reais; no CI entra no job `tests`.

    Falha com a lista formatada de Violações (inclui QUIZ-EXPLICACAO e QUIZ-VIES).
    Não usa AWS nem rede.
    """
    violations = lint.lint_all(ROOT / "labs", lint.TARGET_MODULES)
    assert not violations, "Violações de conteúdo:\n" + "\n".join(v.format() for v in violations)


# ---- convenção documentada no CONTRIBUTING.md (Requirement 5.4) ----------------
def test_contributing_documenta_correta_e_incorreta_em_como_escrever_um_modulo():
    texto = (ROOT / "CONTRIBUTING.md").read_text(encoding="utf-8")
    inicio = texto.index("## Como escrever um módulo")
    proximo = re.search(r"^## ", texto[inicio + 1:], flags=re.MULTILINE)
    secao = texto[inicio:inicio + 1 + proximo.start()] if proximo else texto[inicio:]
    assert "Correta." in secao
    assert "Incorreta." in secao


# ---- nota inalterada por questão nos quizzes reais (Requirement 6.5) -----------
# Temporário: compara com a release de referência e pode ser removido depois do merge.
REFERENCE = "origin/release/v0.3.0"
REAL_QUIZZES = {
    "lab-00": "labs/lab-00/steps/step-10/quiz.json",
    "lab-01": "labs/lab-01/steps/step-16/quiz.json",
    "lab-02": "labs/lab-02/steps/step-14/quiz.json",
}
def _quiz_na_referencia(relative):
    """Lê o `quiz.json` da referência com `git show`; `skip` se o git ou a referência não existem."""
    try:
        done = subprocess.run(
            ["git", "show", f"{REFERENCE}:{relative}"],
            cwd=ROOT, capture_output=True, text=True, timeout=30,
        )
    except (OSError, subprocess.SubprocessError):
        pytest.skip("git indisponível")
    if done.returncode != 0:
        pytest.skip(f"referência {REFERENCE} indisponível (checkout raso)")
    return json.loads(done.stdout)
def _parse(data, lab_id):
    skills = {s for q in data["questions"] for s in q["skills"]}
    return quiz_module.parse_quiz(data, lab_id, "step", 0.7, skills)
def _texto_selecionado(question, selection):
    return frozenset(o.option_id for o in question.options if o.text in selection)
@pytest.mark.parametrize("lab_id", sorted(REAL_QUIZZES))
def test_quiz_real_reordenado_mantem_a_nota_de_cada_questao(lab_id):
    relative = REAL_QUIZZES[lab_id]
    antes = _quiz_na_referencia(relative)
    depois = json.loads((ROOT / relative).read_text(encoding="utf-8"))
    assert [q["id"] for q in antes["questions"]] == [q["id"] for q in depois["questions"]]
    old_quiz, new_quiz = _parse(antes, lab_id), _parse(depois, lab_id)
    for old_raw, new_raw, old_q, new_q in zip(
        antes["questions"], depois["questions"], old_quiz.questions, new_quiz.questions
    ):
        qid = old_raw["id"]
        # campos fora de `options` (e de `correct`, que é derivado do `id` de cada alternativa)
        assert {k: v for k, v in old_raw.items() if k not in ("options", "correct")} == {
            k: v for k, v in new_raw.items() if k not in ("options", "correct")
        }, f"{lab_id}/{qid}: campo fora de options alterado"
        # texto e explicação de cada alternativa
        old_opts = {o["text"]: o["explanation"] for o in old_raw["options"]}
        new_opts = {o["text"]: o["explanation"] for o in new_raw["options"]}
        assert len(new_raw["options"]) == len(old_raw["options"]) == len(new_opts), f"{lab_id}/{qid}: alternativas repetidas ou perdidas"
        assert old_opts == new_opts, f"{lab_id}/{qid}: texto ou explicação alterado"
        # conjunto de textos corretos
        old_ok = {o.text for o in old_q.options if o.option_id in old_q.correct}
        new_ok = {o.text for o in new_q.options if o.option_id in new_q.correct}
        assert old_ok == new_ok, f"{lab_id}/{qid}: conjunto de textos corretos alterado"
        # mesma seleção (pelo texto) dá o mesmo resultado
        textos = sorted(old_opts)
        for size in range(len(textos) + 1):
            for selection in itertools.combinations(textos, size):
                chosen = frozenset(selection)
                old_right = quiz_module.question_result(old_q, _texto_selecionado(old_q, chosen))["right"]
                new_right = quiz_module.question_result(new_q, _texto_selecionado(new_q, chosen))["right"]
                assert old_right == new_right, f"{lab_id}/{qid}: nota mudou para {selection}"
