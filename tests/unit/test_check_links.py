"""Testes de `scripts/check_links.py` com transporte falso (sem rede)."""
import importlib.util
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]


@pytest.fixture(scope="module")
def cl():
    spec = importlib.util.spec_from_file_location("check_links", ROOT / "scripts" / "check_links.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class FakeTransport:
    """Respostas por (método, url); lista consumida em ordem. Registra as chamadas."""

    def __init__(self, responses):
        self.responses = {k: list(v) for k, v in responses.items()}
        self.calls = []

    def request(self, method, url):
        self.calls.append((method, url))
        item = self.responses[(method, url)].pop(0)
        if isinstance(item, Exception):
            raise item
        return item


def _labs(tmp_path):
    module = tmp_path / "labs" / "lab-00"
    (module / "steps" / "step-01").mkdir(parents=True)
    (module / "assets").mkdir()
    (module / "steps" / "step-01" / "content.md").write_text(
        "Veja [doc](https://docs.aws.amazon.com/a) e <https://aws.amazon.com/b>.\n"
        "```\n[x](https://exemplo.invalid/codigo)\n```\n"
        "Inline `[y](https://exemplo.invalid/inline)` e [rel](../x.md) e [ancora](#a)\n",
        encoding="utf-8",
    )
    (module / "metadata.json").write_text(
        '{\n  "pricing_url": "https://aws.amazon.com/b"\n}\n', encoding="utf-8"
    )
    (module / "assets" / "d.svg").write_text(
        '<svg xmlns="http://www.w3.org/2000/svg">\n<a href="https://docs.aws.amazon.com/svg">x</a></svg>\n',
        encoding="utf-8",
    )
    return tmp_path / "labs"


def test_extracao_ignora_codigo_relativos_e_namespace(cl, tmp_path):
    links = cl.extract_links(_labs(tmp_path), ("lab-00",))
    assert set(links) == {
        "https://docs.aws.amazon.com/a",
        "https://aws.amazon.com/b",
        "https://docs.aws.amazon.com/svg",
    }
    assert links["https://aws.amazon.com/b"] == [
        ("labs/lab-00/metadata.json", 2),
        ("labs/lab-00/steps/step-01/content.md", 1),
    ]


def test_redirecionamento_para_http_falha(cl):
    t = FakeTransport({("HEAD", "https://a.example/x"): [(301, "http://a.example/y")]})
    assert "não https" in cl.check_url("https://a.example/x", t, sleep=lambda s: None)


def test_head_recusado_usa_get(cl):
    t = FakeTransport({("HEAD", "https://a.example/x"): [(405, None)], ("GET", "https://a.example/x"): [(200, None)]})
    assert cl.check_url("https://a.example/x", t, sleep=lambda s: None) is None


def test_redirect_https_e_retry_em_5xx(cl):
    t = FakeTransport(
        {
            ("HEAD", "https://a.example/x"): [(503, None), (302, "/y")],
            ("HEAD", "https://a.example/y"): [(200, None)],
        }
    )
    waits = []
    assert cl.check_url("https://a.example/x", t, sleep=waits.append) is None
    assert waits == [2]


def test_erro_de_rede_esgota_tentativas(cl):
    err = cl.TransportError("URLError")
    t = FakeTransport({("HEAD", "https://a.example/x"): [err, err, err]})
    assert "erro de rede" in cl.check_url("https://a.example/x", t, sleep=lambda s: None)
    assert len(t.calls) == 3


def test_http_sem_redirecionamento_falha(cl):
    t = FakeTransport({("HEAD", "http://a.example/x"): [(200, None)]})
    assert "http sem redirecionamento" in cl.check_url("http://a.example/x", t, sleep=lambda s: None)


def test_main_codigos_e_relatorio_saneado(cl, tmp_path, capsys):
    labs = _labs(tmp_path)
    ok = FakeTransport({("HEAD", u): [(200, None)] for u in (
        "https://docs.aws.amazon.com/a", "https://aws.amazon.com/b", "https://docs.aws.amazon.com/svg")})
    assert cl.main(["--labs-dir", str(labs)], transport=ok, sleep=lambda s: None) == 0
    bad = FakeTransport({("HEAD", u): [(404, None)] for u in (
        "https://docs.aws.amazon.com/a", "https://aws.amazon.com/b", "https://docs.aws.amazon.com/svg")})
    assert cl.main(["--labs-dir", str(labs)], transport=bad, sleep=lambda s: None) == 1
    out = capsys.readouterr().out
    assert "https://docs.aws.amazon.com/a: HTTP 404" in out
    assert "origem: labs/lab-00/steps/step-01/content.md:1" in out


def test_relatorio_sanea_controle(cl):
    lines = cl.format_report({"https://a.example/\x1b[x": [("p\n.md", 1)]}, {"https://a.example/\x1b[x": "HTTP 404"})
    assert all("\x1b" not in l and "\n" not in l for l in lines)
