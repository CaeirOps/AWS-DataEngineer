#!/usr/bin/env python3
"""Conferência de links externos dos Módulos 00, 01 e 02 (ADR-0014, issue #24).

Uso:
    python scripts/check_links.py [--labs-dir DIR]

Extrai os links `http://` e `https://` dos arquivos `.md`, `metadata.json` e
`.svg` dos módulos alvo e confere cada URL única: `HEAD` primeiro e `GET` quando
o servidor responde 403, 405 ou 501. Segue até 5 redirecionamentos, só para
`https`; sucesso é resposta 2xx alcançada por `https`. Falhas de rede, 5xx e 429
têm até 2 novas tentativas com espera crescente.

Código de saída: 0 sem link quebrado, 1 com ao menos um, 2 para erro inesperado.

Somente biblioteca padrão. A extração e o relatório não usam a rede; a rede
fica em `UrllibTransport`, trocável nos testes.
"""
from __future__ import annotations

import argparse
import re
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path
from urllib.parse import urljoin, urlsplit

_SCRIPTS = Path(__file__).resolve().parent
if str(_SCRIPTS) not in sys.path:
    sys.path.insert(0, str(_SCRIPTS))

import lint_content  # noqa: E402
from lint_content import TARGET_MODULES, content_files, mask_code, sanitize  # noqa: E402

USER_AGENT = "aws-data-engineer-workshop-link-check (+https://github.com/)"
TIMEOUT = 15
MAX_REDIRECTS = 5
MAX_RETRIES = 2
HEAD_FALLBACK_STATUS = (403, 405, 501)
RETRY_STATUS = (429,)

_MD_LINK_RE = re.compile(r"\]\(\s*<?(https?://[^)\s>]+)")
_AUTOLINK_RE = re.compile(r"<(https?://[^>\s]+)>")
_JSON_URL_RE = re.compile(r"\"(https?://[^\"\s]+)\"")
_SVG_HREF_RE = re.compile(r"\bhref\s*=\s*[\"'](https?://[^\"']+)[\"']")
_TRAILING_PUNCT = ".,;:!?"


class TransportError(Exception):
    """Falha de rede (DNS, conexão, tempo esgotado, TLS)."""


# ----------------------------------------------------------------------------
# Extração (sem rede)
# ----------------------------------------------------------------------------


def _clean(url: str) -> str:
    return url.rstrip(_TRAILING_PUNCT)


def extract_from_text(name: str, text: str) -> list:
    """Pares (url, linha) de links externos de um arquivo, pelo nome/sufixo."""
    suffix = Path(name).suffix.lower()
    found = []
    if suffix == ".md":
        for number, line in enumerate(mask_code(text), 1):
            for regex in (_MD_LINK_RE, _AUTOLINK_RE):
                for match in regex.finditer(line):
                    found.append((_clean(match.group(1)), number))
    elif suffix == ".json":
        if Path(name).name != "metadata.json":
            return []
        for number, line in enumerate(text.splitlines(), 1):
            for match in _JSON_URL_RE.finditer(line):
                found.append((_clean(match.group(1)), number))
    elif suffix == ".svg":
        for number, line in enumerate(text.splitlines(), 1):
            for match in _SVG_HREF_RE.finditer(line):
                found.append((_clean(match.group(1)), number))
    return found


def extract_links(labs_dir, modules=TARGET_MODULES) -> dict:
    """Mapa URL para a lista ordenada de origens `(caminho, linha)`."""
    labs_dir = Path(labs_dir)
    links: dict = {}
    for lab_id in modules:
        module_dir = labs_dir / lab_id
        if not module_dir.is_dir() or module_dir.is_symlink():
            continue
        for path in content_files(module_dir):
            try:
                text = path.read_text(encoding="utf-8")
            except (OSError, UnicodeDecodeError):
                continue
            rel = path.relative_to(labs_dir.parent).as_posix()
            for url, line in extract_from_text(path.name, text):
                origins = links.setdefault(url, [])
                if (rel, line) not in origins:
                    origins.append((rel, line))
    return {url: sorted(origins) for url, origins in sorted(links.items())}


# ----------------------------------------------------------------------------
# Conferência (rede por transporte injetável)
# ----------------------------------------------------------------------------


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):  # noqa: D401
        return None


class UrllibTransport:
    """Transporte real: sem cookies, sem credenciais, sem seguir redirecionamento."""

    def __init__(self, timeout: float = TIMEOUT) -> None:
        self.timeout = timeout
        self._opener = urllib.request.build_opener(_NoRedirect())

    def request(self, method: str, url: str):
        """Devolve `(status, location)`; levanta `TransportError` em falha de rede."""
        req = urllib.request.Request(url, method=method, headers={"User-Agent": USER_AGENT})
        try:
            with self._opener.open(req, timeout=self.timeout) as response:
                return response.status, response.headers.get("Location")
        except urllib.error.HTTPError as exc:
            return exc.code, exc.headers.get("Location") if exc.headers else None
        except (urllib.error.URLError, OSError, ValueError) as exc:
            raise TransportError(type(exc).__name__) from exc


def _request_with_retry(transport, method: str, url: str, sleep):
    """Uma requisição com novas tentativas; devolve `(status, location)` ou levanta `TransportError`."""
    attempt = 0
    while True:
        try:
            status, location = transport.request(method, url)
        except TransportError:
            if attempt >= MAX_RETRIES:
                raise
        else:
            if not (status >= 500 or status in RETRY_STATUS) or attempt >= MAX_RETRIES:
                return status, location
        attempt += 1
        sleep(2 ** attempt)


def _fetch(transport, url: str, sleep):
    status, location = _request_with_retry(transport, "HEAD", url, sleep)
    if status in HEAD_FALLBACK_STATUS:
        status, location = _request_with_retry(transport, "GET", url, sleep)
    return status, location


def check_url(url: str, transport, sleep=time.sleep):
    """Confere uma URL. Devolve `None` se estiver boa, ou o motivo da falha."""
    current = url
    for _ in range(MAX_REDIRECTS + 1):
        try:
            status, location = _fetch(transport, current, sleep)
        except TransportError as exc:
            return f"erro de rede ({exc})"
        if 200 <= status < 300:
            if urlsplit(current).scheme != "https":
                return "http sem redirecionamento para https"
            return None
        if status in (301, 302, 303, 307, 308) and location:
            target = urljoin(current, location)
            if urlsplit(target).scheme != "https":
                return f"redireciona para endereço não https (HTTP {status})"
            current = target
            continue
        return f"HTTP {status}"
    return f"mais de {MAX_REDIRECTS} redirecionamentos"


def check_links(links: dict, transport, sleep=time.sleep) -> dict:
    """Mapa URL quebrada para o motivo, na ordem das URLs."""
    broken = {}
    for url in links:
        reason = check_url(url, transport, sleep)
        if reason is not None:
            broken[url] = reason
    return broken


# ----------------------------------------------------------------------------
# Relatório
# ----------------------------------------------------------------------------


def format_report(links: dict, broken: dict) -> list:
    """Linhas do relatório: uma por link quebrado, com origens, e o resumo."""
    lines = []
    for url, reason in broken.items():
        lines.append(f"{sanitize(url)}: {sanitize(reason)}")
        for path, line in links.get(url, []):
            lines.append(f"  origem: {sanitize(path)}:{line}")
    if broken:
        lines.append(f"Links externos: {len(broken)} quebrados de {len(links)} conferidos.")
    else:
        lines.append(f"Links externos: nenhum link quebrado em {len(links)} conferidos.")
    return lines


def main(argv=None, transport=None, sleep=time.sleep) -> int:
    parser = argparse.ArgumentParser(description="Confere os links externos dos Módulos 00, 01 e 02.")
    parser.add_argument(
        "--labs-dir", default=str(_SCRIPTS.parent / "labs"), help="diretório labs/ (padrão: o do repositório)"
    )
    try:
        args = parser.parse_args(argv)
    except SystemExit as exc:
        return exc.code if isinstance(exc.code, int) else 2
    try:
        links = extract_links(Path(args.labs_dir))
        broken = check_links(links, transport or UrllibTransport(), sleep)
    except Exception as exc:  # noqa: BLE001 - nunca terminar com 0 por engano
        print(f"Erro inesperado na conferência de links: {type(exc).__name__}: {sanitize(exc)}", file=sys.stderr)
        return 2
    for line in format_report(links, broken):
        print(line)
    return 1 if broken else 0


if __name__ == "__main__":
    sys.exit(main())
