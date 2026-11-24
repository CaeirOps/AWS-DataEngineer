#!/usr/bin/env python3
"""Lint de conteúdo dos Módulos 00, 01 e 02 (ADR-0014, issue #24, item 1).

Uso:
    python scripts/lint_content.py [--labs-dir DIR]

Regras (cada Violação sai como `caminho:linha: [REGRA] mensagem`):

- MODULO-AUSENTE: o diretório do módulo não existe em `labs/`.
- META-JSON, META-ARQUIVO: `metadata.json` válido e só com arquivos existentes.
- IMG-CAMINHO, IMG-ARQUIVO, IMG-ALT: imagens locais em `assets/` (svg ou png),
  existentes e com texto alternativo.
- PRECO-LINK: links de preços só em `https://aws.amazon.com/`.
- USD: nenhum valor em USD no conteúdo (ADR-0008).
- DESTAQUE: só os marcadores EXAM, COST, TIP e WARNING.
- QUIZ-FORMATO: formato aceito por `app.quiz.parse_quiz`.
- QUIZ-EXPLICACAO: explicação começa com "Correta." ou "Incorreta." conforme o gabarito.
- QUIZ-VIES: no máximo 40% das questões com a resposta correta na mesma posição.

Código de saída: 0 sem Violação, 1 com Violação (inclui módulo ausente), 2 para
argumento desconhecido ou erro inesperado.

Somente biblioteca padrão (mais `app.quiz`, que também só a usa); não chama a
AWS nem a rede.
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from dataclasses import dataclass
from fractions import Fraction
from pathlib import Path
from urllib.parse import urlsplit

_ROOT = Path(__file__).resolve().parents[1]
if str(_ROOT) not in sys.path:
    sys.path.insert(0, str(_ROOT))

from app.quiz import QuizFormatError, parse_quiz  # noqa: E402

TARGET_MODULES = ("lab-00", "lab-01", "lab-02")

# Mesmos marcadores de `CALLOUTS` em app/static/js/markdown.js.
CALLOUTS = {
    "EXAM": "Na prova",
    "COST": "Custo",
    "TIP": "Boas práticas",
    "WARNING": "Atenção",
}

BIAS_LIMIT = Fraction(2, 5)
BIAS_MIN_QUESTIONS = 3
PRICING_HOST = "aws.amazon.com"
CONTENT_SUFFIXES = (".md", ".json", ".svg")

_STEP_ID_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_-]{0,63}$")
_ASSET_PATH_RE = re.compile(r"^assets/([A-Za-z0-9][A-Za-z0-9_-]{0,63}\.(?:svg|png))$")
_IMAGE_RE = re.compile(r"!\[([^\]]*)\]\(([^)\s]+)(?:\s+\"[^\"]*\")?\)")
_LINK_RE = re.compile(r"(?<!!)\[([^\]]*)\]\(([^)\s]+)(?:\s+\"[^\"]*\")?\)")
_CALLOUT_LINE_RE = re.compile(r"^\s{0,3}>\s*\[!([^\]]*)\]")
_FENCE_RE = re.compile(r"^\s{0,3}(```|~~~)")
_INLINE_CODE_RE = re.compile(r"`[^`]*`")
_CONTROL_RE = re.compile(r"[\x00-\x1f\x7f-\x9f\u2028\u2029]")
_LINE_RE = re.compile(r"^(?P<path>.+?)(?::(?P<line>\d+))?: \[(?P<rule>[A-Z-]+)\] (?P<message>.*)$")

# Valores em USD que valem em qualquer trecho (inclusive código).
_USD_ANYWHERE = (
    re.compile(r"US\$\s*\d"),
    re.compile(r"\bUSD\s*\$?\s*\d"),
    re.compile(r"\d[\d.,]*\s*USD\b"),
    re.compile(r"\d[\d.,]*\s*(?:d[óo]lar(?:es)?|dollars?)\b", re.IGNORECASE),
    re.compile(r"\b(?:d[óo]lar(?:es)?|dollars?)\s*\$?\s*\d", re.IGNORECASE),
)
# `$<dígito>` não vale em código, onde `$1` e `${VAR}` são comuns no shell.
_USD_DOLLAR = re.compile(r"\$\s*\d")


def sanitize(value: object) -> str:
    """Troca controle e quebra de linha por espaço; o texto não vira comando do CI."""
    return _CONTROL_RE.sub(" ", str(value))


@dataclass(frozen=True, order=True)
class Violation:
    """Ocorrência que descumpre uma regra; `line` 0 significa sem linha."""

    path: str
    line: int
    rule: str
    message: str

    def format(self) -> str:
        path = sanitize(self.path).lstrip(":") or "-"
        where = f"{path}:{self.line}" if self.line else path
        return f"{where}: [{self.rule}] {sanitize(self.message)}"


def parse_line(text: str) -> Violation:
    """Inverso de `Violation.format`."""
    match = _LINE_RE.match(text)
    if not match:
        raise ValueError(f"linha de Violação inválida: {text!r}")
    return Violation(
        match.group("path"),
        int(match.group("line") or 0),
        match.group("rule"),
        match.group("message"),
    )


# ----------------------------------------------------------------------------
# Apoio: arquivos, blocos de código, linhas
# ----------------------------------------------------------------------------


def mask_code(text: str) -> list:
    """Linhas do texto com blocos de código e código inline trocados por espaços.

    Preserva o número de linhas, para a linha da Violação continuar correta.
    """
    result = []
    in_fence = False
    for line in text.splitlines():
        if _FENCE_RE.match(line):
            in_fence = not in_fence
            result.append(" " * len(line))
        elif in_fence:
            result.append(" " * len(line))
        else:
            result.append(_INLINE_CODE_RE.sub(lambda m: " " * len(m.group(0)), line))
    return result


def _rel(path: Path, labs_dir: Path) -> str:
    try:
        return path.relative_to(labs_dir.parent).as_posix()
    except ValueError:
        return path.as_posix()


def _safe_file(module_dir: Path, relative: str):
    """Arquivo regular dentro do módulo, sem link simbólico; senão `None`."""
    candidate = module_dir / relative
    try:
        if candidate.is_symlink() or not candidate.is_file():
            return None
        resolved = candidate.resolve()
        resolved.relative_to(module_dir.resolve())
    except (OSError, ValueError):
        return None
    for parent in candidate.parents:
        if parent == module_dir:
            break
        if parent.is_symlink():
            return None
    return candidate


def content_files(module_dir: Path) -> list:
    """Arquivos de conteúdo (`.md`, `.json`, `.svg`) do módulo, sem links simbólicos."""
    files = []
    for path in sorted(module_dir.rglob("*")):
        if path.suffix.lower() not in CONTENT_SUFFIXES:
            continue
        if path.is_symlink() or not path.is_file():
            continue
        relative_parents = path.relative_to(module_dir).parents
        if any((module_dir / p).is_symlink() for p in relative_parents if str(p) != "."):
            continue
        files.append(path)
    return files


def _read(path: Path, labs_dir: Path, out: list):
    try:
        return path.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError) as exc:
        out.append(Violation(_rel(path, labs_dir), 0, "META-ARQUIVO", f"arquivo ilegível: {type(exc).__name__}"))
        return None


def _line_of(text: str, pattern: str, start: int = 0) -> int:
    """Primeira linha (1-based, a partir de `start`) que casa com `pattern`; 0 se nenhuma."""
    regex = re.compile(pattern)
    for number, line in enumerate(text.splitlines(), 1):
        if number >= start and regex.search(line):
            return number
    return 0


def _is_pricing_host(url: str) -> bool:
    try:
        parts = urlsplit(url)
        return (
            parts.scheme == "https"
            and parts.hostname == PRICING_HOST
            and parts.username is None
            and parts.password is None
            and parts.port is None
            and "\\" not in url
        )
    except ValueError:
        return False


def _percent(value: Fraction) -> str:
    number = float(value * 100)
    text = f"{number:.1f}".rstrip("0").rstrip(".")
    return text.replace(".", ",")


# ----------------------------------------------------------------------------
# Quiz
# ----------------------------------------------------------------------------


def quiz_bias(questions) -> dict:
    """Mapa posição (1-based) para a fração de questões com alternativa correta nela."""
    questions = list(questions)
    if not questions:
        return {}
    counts: dict = {}
    for question in questions:
        positions = {
            index for index, option in enumerate(question.options, 1) if option.option_id in question.correct
        }
        for position in positions:
            counts[position] = counts.get(position, 0) + 1
    return {position: Fraction(count, len(questions)) for position, count in sorted(counts.items())}


def _lint_quiz(module_dir, labs_dir, lab_id, metadata, step, out) -> list:
    """Regras do quiz de um step; devolve as questões parseadas (vazio se inválido)."""
    step_id = step["step_id"]
    file = _safe_file(module_dir, f"steps/{step_id}/quiz.json")
    if file is None:
        return []
    rel = _rel(file, labs_dir)
    text = _read(file, labs_dir, out)
    if text is None:
        return []
    try:
        data = json.loads(text)
    except ValueError as exc:
        out.append(Violation(rel, getattr(exc, "lineno", 0) or 0, "QUIZ-FORMATO", f"JSON inválido: {exc}"))
        return []
    skills = metadata.get("skills")
    skills = [s for s in skills if isinstance(s, str)] if isinstance(skills, list) else []
    pass_score = step.get("pass_score", 0.7)
    if isinstance(pass_score, bool) or not isinstance(pass_score, (int, float)):
        pass_score = 0.7
    try:
        quiz = parse_quiz(data, lab_id, step_id, pass_score, skills)
    except QuizFormatError as exc:
        out.append(Violation(rel, 0, "QUIZ-FORMATO", str(exc)))
        return []
    for question in quiz.questions:
        qline = _line_of(text, r'"id"\s*:\s*"' + re.escape(question.question_id) + r'"')
        for option in question.options:
            is_correct = option.option_id in question.correct
            prefix = "Correta." if is_correct else "Incorreta."
            if not option.explanation.startswith(prefix):
                oline = _line_of(text, r'"id"\s*:\s*"' + re.escape(option.option_id) + r'"', qline) or qline
                out.append(
                    Violation(
                        rel,
                        oline,
                        "QUIZ-EXPLICACAO",
                        f"{lab_id}: questão '{question.question_id}', alternativa "
                        f"'{option.option_id}': a explicação deve começar com \"{prefix}\"",
                    )
                )
    return [(rel, q) for q in quiz.questions]


# ----------------------------------------------------------------------------
# Módulo
# ----------------------------------------------------------------------------


def _expected_files(step: dict) -> list:
    base = f"steps/{step['step_id']}/"
    kind = step.get("type")
    if kind in ("info", "deploy", "teardown", "completion"):
        return [base + "content.md"]
    if kind == "quiz":
        return [base + "quiz.json"]
    if kind == "task":
        paths = step.get("paths")
        trails = [p for p in paths if isinstance(p, str)] if isinstance(paths, list) and paths else ["console", "cli"]
        files = [base + "scenario.md"]
        for trail in trails:
            if not _STEP_ID_RE.match(trail):
                continue
            files += [base + f"{trail}.md", base + f"hint-{trail}.md"]
        return files
    return []


def _lint_metadata(module_dir, labs_dir, lab_id, out):
    """Regra (a); devolve o metadata, ou `None` se não der para seguir."""
    meta_path = module_dir / "metadata.json"
    rel = _rel(meta_path, labs_dir)
    file = _safe_file(module_dir, "metadata.json")
    if file is None:
        out.append(Violation(rel, 0, "META-JSON", "metadata.json não existe"))
        return None
    text = _read(file, labs_dir, out)
    if text is None:
        return None
    try:
        metadata = json.loads(text)
    except ValueError as exc:
        out.append(Violation(rel, getattr(exc, "lineno", 0) or 0, "META-JSON", f"JSON inválido: {exc}"))
        return None
    steps = metadata.get("steps") if isinstance(metadata, dict) else None
    if not isinstance(steps, list) or not steps or not all(isinstance(s, dict) for s in steps):
        out.append(Violation(rel, 0, "META-JSON", "'steps' deve ser uma lista não vazia de objetos"))
        return None
    valid_steps = []
    for step in steps:
        step_id = step.get("step_id")
        if not isinstance(step_id, str) or not _STEP_ID_RE.match(step_id):
            out.append(Violation(rel, 0, "META-JSON", f"step_id inválido ou inseguro: {step_id!r}"))
            continue
        if step.get("type") not in ("info", "deploy", "task", "quiz", "teardown", "completion"):
            out.append(Violation(rel, 0, "META-JSON", f"step '{step_id}': type desconhecido: {step.get('type')!r}"))
            continue
        valid_steps.append(step)
        for expected in _expected_files(step):
            if _safe_file(module_dir, expected) is None:
                line = _line_of(text, r'"step_id"\s*:\s*"' + re.escape(step_id) + r'"')
                out.append(Violation(rel, line, "META-ARQUIVO", f"arquivo ausente: {expected}"))
    if metadata.get("has_infrastructure") is True and _safe_file(module_dir, "cloudformation/stack.yaml") is None:
        out.append(Violation(rel, 0, "META-ARQUIVO", "arquivo ausente: cloudformation/stack.yaml"))
    metadata = dict(metadata)
    metadata["steps"] = valid_steps
    # Preços declarados no metadata (regra c).
    notice = metadata.get("cost_notice")
    services = notice.get("services") if isinstance(notice, dict) else None
    if isinstance(services, list):
        for service in services:
            url = service.get("pricing_url") if isinstance(service, dict) else None
            if url is not None and (not isinstance(url, str) or not _is_pricing_host(url)):
                line = _line_of(text, re.escape(json.dumps(url)[1:-1])) if isinstance(url, str) else 0
                out.append(
                    Violation(rel, line, "PRECO-LINK", f"pricing_url deve usar https://{PRICING_HOST}/: {sanitize(url)}")
                )
    return metadata


def _lint_text_rules(path: Path, text: str, module_dir: Path, labs_dir: Path, out: list) -> None:
    rel = _rel(path, labs_dir)
    suffix = path.suffix.lower()
    masked = mask_code(text) if suffix == ".md" else text.splitlines()
    raw_lines = text.splitlines()
    # USD (regra d): padrões gerais em todo o texto, `$<dígito>` só fora de código.
    for number, line in enumerate(raw_lines, 1):
        if any(p.search(line) for p in _USD_ANYWHERE) or _USD_DOLLAR.search(masked[number - 1] if number <= len(masked) else line):
            out.append(Violation(rel, number, "USD", "valor em USD no conteúdo (ADR-0008)"))
    if suffix != ".md":
        return
    for number, line in enumerate(masked, 1):
        callout = _CALLOUT_LINE_RE.match(line)
        if callout and callout.group(1) not in CALLOUTS:
            out.append(
                Violation(
                    rel,
                    number,
                    "DESTAQUE",
                    f"marcador de Destaque não permitido: [!{callout.group(1)}]; use "
                    + ", ".join(f"[!{k}] ({v})" for k, v in CALLOUTS.items()),
                )
            )
        for image in _IMAGE_RE.finditer(line):
            alt, target = image.group(1), image.group(2)
            if not alt.strip():
                out.append(Violation(rel, number, "IMG-ALT", "imagem sem texto alternativo"))
            match = _ASSET_PATH_RE.match(target)
            if not match:
                out.append(
                    Violation(rel, number, "IMG-CAMINHO", f"imagem deve apontar para assets/<nome>.svg ou .png: {target}")
                )
            elif _safe_file(module_dir, f"assets/{match.group(1)}") is None:
                out.append(Violation(rel, number, "IMG-ARQUIVO", f"imagem não existe no módulo: {target}"))
        for link in _LINK_RE.finditer(line):
            label, target = link.group(1), link.group(2)
            if "/pricing" in target.lower() or "preço" in label.lower() or "preco" in label.lower():
                if not _is_pricing_host(target):
                    out.append(
                        Violation(rel, number, "PRECO-LINK", f"link de preços deve usar https://{PRICING_HOST}/: {target}")
                    )


def lint_module(labs_dir, lab_id: str) -> list:
    """Violações de um módulo, ordenadas."""
    labs_dir = Path(labs_dir)
    module_dir = labs_dir / lab_id
    out: list = []
    if not module_dir.is_dir() or module_dir.is_symlink():
        return [Violation(_rel(module_dir, labs_dir), 0, "MODULO-AUSENTE", f"módulo ausente em labs/: {lab_id}")]
    metadata = _lint_metadata(module_dir, labs_dir, lab_id, out)
    for path in content_files(module_dir):
        text = _read(path, labs_dir, out)
        if text is not None:
            _lint_text_rules(path, text, module_dir, labs_dir, out)
    if metadata is not None:
        quiz_questions = []
        first_quiz_path = ""
        for step in metadata["steps"]:
            if step.get("type") == "quiz":
                found = _lint_quiz(module_dir, labs_dir, lab_id, metadata, step, out)
                if found and not first_quiz_path:
                    first_quiz_path = found[0][0]
                quiz_questions.extend(q for _, q in found)
        if len(quiz_questions) >= BIAS_MIN_QUESTIONS:
            total = len(quiz_questions)
            for position, fraction in quiz_bias(quiz_questions).items():
                if fraction > BIAS_LIMIT:
                    count = int(fraction * total)
                    out.append(
                        Violation(
                            first_quiz_path,
                            0,
                            "QUIZ-VIES",
                            f"{lab_id}: {_percent(fraction)}% das questões ({count} de {total}) têm "
                            f"alternativa correta na posição {position}; limite {_percent(BIAS_LIMIT)}%",
                        )
                    )
    return sorted(set(out))


def lint_all(labs_dir, modules=TARGET_MODULES) -> list:
    """Violações dos módulos alvo, ordenadas por (`path`, `line`, `rule`)."""
    result = []
    for lab_id in modules:
        result.extend(lint_module(labs_dir, lab_id))
    return sorted(result, key=lambda v: (v.path, v.line, v.rule, v.message))


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description="Lint de conteúdo dos Módulos 00, 01 e 02.")
    parser.add_argument("--labs-dir", default=str(_ROOT / "labs"), help="diretório labs/ (padrão: o do repositório)")
    try:
        args = parser.parse_args(argv)
    except SystemExit as exc:
        return exc.code if isinstance(exc.code, int) else 2
    try:
        violations = lint_all(Path(args.labs_dir))
    except Exception as exc:  # noqa: BLE001 - nunca terminar com 0 por engano
        print(f"Erro inesperado no lint: {type(exc).__name__}: {sanitize(exc)}", file=sys.stderr)
        return 2
    for violation in violations:
        print(violation.format())
    if violations:
        files = len({v.path for v in violations})
        print(f"Lint de conteúdo: {len(violations)} violações em {files} arquivos.")
        return 1
    print(f"Lint de conteúdo: nenhuma violação em {len(TARGET_MODULES)} módulos.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
