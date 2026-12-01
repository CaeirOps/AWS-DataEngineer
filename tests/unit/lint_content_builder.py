"""Construtor de módulos de teste para o lint de conteúdo (`scripts/lint_content.py`).

Monta em um diretório temporário os módulos 00, 01 e 02 com a forma real
(o Módulo 00 é teórico, sem infraestrutura) e, opcionalmente, injeta um defeito
que viola exatamente uma regra do lint. Só dados fictícios do cenário AnyCompany.
"""
from __future__ import annotations

import json
from pathlib import Path

LAB_IDS = ("lab-00", "lab-01", "lab-02")

# Defeito injetado -> regra que deve acusá-lo.
DEFECTS = {
    "meta-json-invalido": "META-JSON",
    "meta-arquivo-ausente": "META-ARQUIVO",
    "meta-stack-ausente": "META-ARQUIVO",
    "img-caminho": "IMG-CAMINHO",
    "img-arquivo": "IMG-ARQUIVO",
    "img-alt": "IMG-ALT",
    "preco-host-parecido": "PRECO-LINK",
    "preco-host-arroba": "PRECO-LINK",
    "preco-http": "PRECO-LINK",
    "preco-metadata": "PRECO-LINK",
    "usd-simbolo": "USD",
    "usd-sigla": "USD",
    "usd-palavra": "USD",
    "destaque-invalido": "DESTAQUE",
    "quiz-formato-single": "QUIZ-FORMATO",
    "quiz-formato-multiple": "QUIZ-FORMATO",
    "quiz-explicacao-correta": "QUIZ-EXPLICACAO",
    "quiz-explicacao-incorreta": "QUIZ-EXPLICACAO",
    "quiz-vies": "QUIZ-VIES",
}

SKILLS = ["1.1.1", "1.1.2"]
LETTERS = "abcde"

_SVG = '<svg xmlns="http://www.w3.org/2000/svg" width="10" height="10"><rect width="10" height="10"/></svg>\n'

_STACK = (
    "AWSTemplateFormatVersion: '2010-09-09'\n"
    "Resources:\n"
    "  Bucket:\n"
    "    Type: AWS::S3::Bucket\n"
)

# Texto de conteúdo válido: Destaques permitidos, imagem local, link de preços
# correto e exemplos de sintaxe dentro de código (que o lint deve ignorar).
_CONTENT = (
    "# Conteúdo do módulo\n"
    "\n"
    "Os pedidos da AnyCompany chegam em arquivos CSV.\n"
    "\n"
    "![Diagrama do fluxo de pedidos](assets/diagrama.svg)\n"
    "\n"
    "> [!EXAM]\n"
    "> Na prova, escolha o formato colunar.\n"
    "\n"
    "> [!COST]\n"
    "> Consulte os [preços do Amazon S3](https://aws.amazon.com/s3/pricing/).\n"
    "\n"
    "> [!TIP]\n"
    "> Particione por data.\n"
    "\n"
    "> [!WARNING]\n"
    "> Não use dados reais.\n"
    "\n"
    "Exemplo de sintaxe: `> [!NOTE]` e `![](x.png)`. A sigla USD sozinha não é valor.\n"
    "\n"
    "```\n"
    "> [!NOTE]\n"
    "![](fora.png)\n"
    "echo $1 ${VAR}\n"
    "```\n"
)


def _option(letter: str, text: str, correct: bool) -> dict:
    prefix = "Correta." if correct else "Incorreta."
    return {"id": letter, "text": text, "explanation": f"{prefix} Motivo da alternativa {letter}."}


def _question(qid: str, qtype: str, correct_positions: list) -> dict:
    """Questão com 4 (`single`) ou 5 (`multiple`) alternativas; posições a partir de 1."""
    count = 4 if qtype == "single" else 5
    options = [
        _option(LETTERS[i], f"Alternativa {LETTERS[i]} da questão {qid}", (i + 1) in correct_positions)
        for i in range(count)
    ]
    return {
        "id": qid,
        "type": qtype,
        "domain": "D1",
        "skills": ["1.1.1"],
        "prompt": f"Pergunta {qid} sobre o data lake da AnyCompany?",
        "options": options,
        "correct": [LETTERS[p - 1] for p in correct_positions],
    }


def valid_quiz() -> dict:
    """Quiz sem viés: nenhuma posição passa de 40% das questões (5 questões, máximo 2)."""
    return {
        "questions": [
            _question("q1", "single", [1]),
            _question("q2", "single", [2]),
            _question("q3", "single", [4]),
            _question("q4", "single", [3]),
            _question("q5", "multiple", [3, 5]),
        ]
    }


def _step(step_id: str, title: str, kind: str, **extra) -> dict:
    return {"step_id": step_id, "title": title, "type": kind, **extra}


def _metadata(lab_id: str) -> dict:
    base = {
        "lab_id": lab_id,
        "title": f"Módulo {lab_id[-2:]} de teste",
        "description": "Módulo fictício para os testes do lint.",
        "difficulty": "iniciante",
        "estimated_duration_minutes": 30,
        "dea_domains": ["D1"],
        "dea_tasks": ["1.1"],
        "services": ["Amazon S3"],
        "skills": list(SKILLS),
        "prerequisites": {"hard": [], "recommended": []},
        "residual_resources": [],
    }
    if lab_id == "lab-00":
        base["has_infrastructure"] = False
        base["steps"] = [
            _step("step-01", "Introdução", "info"),
            _step("step-02", "Verificação de conhecimento", "quiz", pass_score=0.7),
            _step("step-03", "Resumo", "completion"),
        ]
        return base
    base["has_infrastructure"] = True
    base["cost_notice"] = {
        "services": [{"name": "Amazon S3", "pricing_url": "https://aws.amazon.com/s3/pricing/"}]
    }
    base["steps"] = [
        _step("step-01", "Introdução", "info"),
        _step("step-02", "Deploy do ambiente", "deploy"),
        _step("step-03", "Prática", "task", hint_threshold=2, paths=["console", "cli"]),
        _step("step-04", "Verificação de conhecimento", "quiz", pass_score=0.7),
        _step("step-05", "Finalizar o módulo", "teardown"),
        _step("step-06", "Resumo", "completion"),
    ]
    return base


class ModuleSpec:
    """Conteúdo de um módulo em memória; os defeitos editam esta estrutura antes de gravar."""

    def __init__(self, lab_id: str):
        self.lab_id = lab_id
        self.metadata = _metadata(lab_id)
        self.quiz = valid_quiz()
        self.quiz_json_text = None  # substitui a serialização do quiz, se definido
        self.metadata_text = None  # substitui a serialização do metadata, se definido
        self.files = {}  # caminho relativo -> texto
        self.skip = set()  # caminhos relativos que não devem ser gravados
        self.has_stack = self.metadata["has_infrastructure"]
        for step in self.metadata["steps"]:
            base = f"steps/{step['step_id']}/"
            if step["type"] in ("info", "deploy", "teardown", "completion"):
                self.files[base + "content.md"] = _CONTENT
            elif step["type"] == "task":
                self.files[base + "scenario.md"] = "# Prática\nOrganize os arquivos de pedidos.\n"
                for trail in step["paths"]:
                    self.files[base + f"{trail}.md"] = f"# Trilha {trail}\n{_CONTENT}"
                    self.files[base + f"hint-{trail}.md"] = f"Dica da trilha {trail}.\n"
        self.files["assets/diagrama.svg"] = _SVG

    @property
    def quiz_step(self) -> str:
        return next(s["step_id"] for s in self.metadata["steps"] if s["type"] == "quiz")

    def content_path(self) -> str:
        return "steps/step-01/content.md"

    def write(self, labs_dir: Path) -> None:
        module_dir = labs_dir / self.lab_id
        module_dir.mkdir(parents=True, exist_ok=True)
        meta_text = self.metadata_text
        if meta_text is None:
            meta_text = json.dumps(self.metadata, ensure_ascii=False, indent=2)
        (module_dir / "metadata.json").write_text(meta_text, encoding="utf-8")
        quiz_text = self.quiz_json_text
        if quiz_text is None:
            quiz_text = json.dumps(self.quiz, ensure_ascii=False, indent=2)
        quiz_file = module_dir / "steps" / self.quiz_step / "quiz.json"
        quiz_file.parent.mkdir(parents=True, exist_ok=True)
        quiz_file.write_text(quiz_text, encoding="utf-8")
        for relative, text in self.files.items():
            if relative in self.skip:
                continue
            target = module_dir / relative
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text(text, encoding="utf-8")
        if self.has_stack:
            stack = module_dir / "cloudformation" / "stack.yaml"
            stack.parent.mkdir(parents=True, exist_ok=True)
            stack.write_text(_STACK, encoding="utf-8")


def _first_option_explanation(question: dict, correct: bool) -> dict:
    for option in question["options"]:
        if (option["id"] in question["correct"]) == correct:
            return option
    raise AssertionError("questão sem alternativa do tipo pedido")


def apply_defect(spec: ModuleSpec, defect: str) -> None:
    """Injeta no módulo um defeito que viola só a regra de `DEFECTS[defect]`."""
    content = spec.content_path()
    if defect == "meta-json-invalido":
        spec.metadata_text = '{"lab_id": "x", "steps": [}'
    elif defect == "meta-arquivo-ausente":
        spec.skip.add("steps/step-03/cli.md")
    elif defect == "meta-stack-ausente":
        spec.has_stack = False
    elif defect == "img-caminho":
        spec.files[content] += "\n![Fora do módulo](../outro/diagrama.svg)\n"
    elif defect == "img-arquivo":
        spec.files[content] += "\n![Não existe](assets/inexistente.svg)\n"
    elif defect == "img-alt":
        spec.files[content] += "\n![  ](assets/diagrama.svg)\n"
    elif defect == "preco-host-parecido":
        spec.files[content] += "\n[Preços do S3](https://aws.amazon.com.exemplo.com/s3/pricing/)\n"
    elif defect == "preco-host-arroba":
        spec.files[content] += "\n[Preços do S3](https://aws.amazon.com@exemplo.com/s3/pricing/)\n"
    elif defect == "preco-http":
        spec.files[content] += "\n[Preços do S3](http://aws.amazon.com/s3/pricing/)\n"
    elif defect == "preco-metadata":
        spec.metadata["cost_notice"]["services"][0]["pricing_url"] = "https://aws.amazon.com.exemplo.com/s3/pricing/"
    elif defect == "usd-simbolo":
        spec.files[content] += "\nO armazenamento custa US$ 12 por mês.\n"
    elif defect == "usd-sigla":
        spec.files[content] += "\nO armazenamento custa 12 USD por mês.\n"
    elif defect == "usd-palavra":
        spec.files[content] += "\nO armazenamento custa 10 dólares por mês.\n"
    elif defect == "destaque-invalido":
        spec.files[content] += "\n> [!NOTE]\n> Marcador que o renderizador não conhece.\n"
    elif defect == "quiz-formato-single":
        question = spec.quiz["questions"][0]
        question["correct"] = ["a", "b"]
    elif defect == "quiz-formato-multiple":
        question = spec.quiz["questions"][4]
        question["correct"] = ["c"]
    elif defect == "quiz-explicacao-correta":
        option = _first_option_explanation(spec.quiz["questions"][0], True)
        option["explanation"] = "Esta alternativa atende o requisito."
    elif defect == "quiz-explicacao-incorreta":
        option = _first_option_explanation(spec.quiz["questions"][0], False)
        option["explanation"] = "Esta alternativa não atende o requisito."
    elif defect == "quiz-vies":
        spec.quiz = {
            "questions": [
                _question("q1", "single", [1]),
                _question("q2", "single", [1]),
                _question("q3", "single", [1]),
                _question("q4", "single", [2]),
                _question("q5", "single", [3]),
            ]
        }
    else:
        raise KeyError(f"defeito desconhecido: {defect}")


def build_labs(root: Path, defect: str = None, lab_id: str = "lab-01", modules=LAB_IDS) -> Path:
    """Cria `<root>/labs` com os `modules` e devolve o diretório.

    `defect` (chave de `DEFECTS`) é aplicado só ao módulo `lab_id`. Um módulo fora
    de `modules` não é criado (caso `MODULO-AUSENTE`).
    """
    labs_dir = Path(root) / "labs"
    labs_dir.mkdir(parents=True, exist_ok=True)
    for current in modules:
        spec = ModuleSpec(current)
        if defect is not None and current == lab_id:
            apply_defect(spec, defect)
        spec.write(labs_dir)
    return labs_dir


def quiz_with_positions(positions: list, qtype: str = "single") -> dict:
    """Quiz com uma questão por item de `positions` (cada item é a lista de posições corretas)."""
    return {
        "questions": [
            _question(f"q{i}", qtype if len(p) == 1 else "multiple", p) for i, p in enumerate(positions, 1)
        ]
    }
