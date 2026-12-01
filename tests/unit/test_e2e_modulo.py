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


# ---------------------------------------------------------------------------
# Modo --sem-docker (sem AWS, sem Docker, sem rede, sem servidor real)
# ---------------------------------------------------------------------------

from datetime import datetime, timedelta, timezone  # noqa: E402

AGORA = datetime(2030, 1, 1, 12, 0, 0, tzinfo=timezone.utc)
SEGREDO = "segredo-ficticio-123456"
CHAVE = "chave-ficticia-654321"
TOKEN = "token-ficticio-abcdef"


def _temp(hc, horas=2, token=TOKEN):
    return hc.TempCredentials(
        access_key_id=CHAVE,
        secret_access_key=SEGREDO,
        session_token=token,
        expiration=AGORA + timedelta(hours=horas),
    )


@pytest.fixture
def hc(e2e):
    e2e._ensure_repo_on_path()
    import host_credentials

    return host_credentials


def _env_temp(horas=2):
    return {
        "AWS_ACCESS_KEY_ID": CHAVE,
        "AWS_SECRET_ACCESS_KEY": SEGREDO,
        "AWS_SESSION_TOKEN": TOKEN,
        "AWS_CREDENTIAL_EXPIRATION": (AGORA + timedelta(hours=horas)).strftime("%Y-%m-%dT%H:%M:%SZ"),
    }


def _falha(*_a, **_k):
    raise AssertionError("nenhuma dependência pode ser chamada")


class _Proc:
    def __init__(self, vivo=True, espera_interrompe=False, nao_sai=False):
        self.vivo = vivo
        self.eventos = []
        self.espera_interrompe = espera_interrompe
        self.nao_sai = nao_sai

    def poll(self):
        return None if self.vivo else 1

    def terminate(self):
        self.eventos.append("terminate")
        if not self.nao_sai:
            self.vivo = False

    def kill(self):
        self.eventos.append("kill")
        self.vivo = False

    def wait(self, timeout=None):
        self.eventos.append("wait")
        if self.espera_interrompe:
            self.espera_interrompe = False
            raise KeyboardInterrupt
        if self.vivo:
            import subprocess

            raise subprocess.TimeoutExpired("cmd", timeout)
        return 0


class _Popen:
    def __init__(self, **proc_kwargs):
        self.chamadas = []
        self.procs = []
        self.proc_kwargs = proc_kwargs

    def __call__(self, cmd, **kwargs):
        self.chamadas.append((cmd, kwargs))
        proc = _Proc(**self.proc_kwargs)
        self.procs.append(proc)
        return proc


def _local(e2e, env=None, export=None, popen=None, saudavel=True, agora=AGORA):
    popen = popen or _Popen()
    plat = e2e.LocalPlatform(
        env if env is not None else _env_temp(),
        export=export,
        popen=popen,
        health=lambda _p: saudavel,
        clock=lambda: 0.0,
        sleep=lambda _s: None,
        now=lambda: agora,
        out=lambda _t: None,
    )
    return plat, popen


# (a) argv
@pytest.mark.parametrize(
    "argv",
    [["--sem-docker"], ["01", "02", "--sem-docker"], ["--sem-docker", "--sem-docker", "01"],
     ["--outra", "01"], ["01", "--outra"], ["--sem-docker", "03"], []],
)
def test_sem_docker_argv_invalido_sai_com_2_sem_chamadas(e2e, argv, monkeypatch):
    monkeypatch.setattr(e2e, "build_deps", _falha)
    deps = e2e.Deps(out=_falha, ask=_falha, check_port=_falha, export_credentials=_falha, env={})
    assert e2e.main(argv, deps=deps, env={}) == e2e.EXIT_USAGE


@pytest.mark.parametrize("argv", [["01", "--sem-docker"], ["--sem-docker", "lab-02"]])
def test_sem_docker_com_um_modulo_e_aceito(e2e, argv, monkeypatch):
    recebido = {}

    def fake_build(lab_id, env, sem_docker=False):
        recebido.update(lab=lab_id, sem=sem_docker)
        return e2e.Deps(out=lambda _t: None, check_port=lambda _p: False, env=env)

    monkeypatch.setattr(e2e, "build_deps", fake_build)
    assert e2e.main(argv, env={}) == e2e.EXIT_PRECONDITION
    assert recebido == {"lab": e2e.parse_module(argv[0] if argv[0] != "--sem-docker" else argv[1]), "sem": True}


def test_modo_padrao_nao_usa_sem_docker(e2e, monkeypatch):
    recebido = {}

    def fake_build(lab_id, env, sem_docker=False):
        recebido["sem"] = sem_docker
        return e2e.Deps(out=lambda _t: None, check_port=lambda _p: False, env=env)

    monkeypatch.setattr(e2e, "build_deps", fake_build)
    assert e2e.main(["01"], env={}) == e2e.EXIT_PRECONDITION
    assert recebido == {"sem": False}


def test_sem_docker_avisa_que_container_e_gateway_nao_sao_exercitados(e2e, monkeypatch):
    saida = []
    monkeypatch.setattr(
        e2e, "build_deps",
        lambda lab, env, sem_docker=False: e2e.Deps(out=saida.append, check_port=lambda _p: False, env=env),
    )
    e2e.main(["--sem-docker", "01"], env={})
    assert any("ADR-0015" in t and "gateway" in t for t in saida)


def _main_sem_docker(e2e, monkeypatch, env):
    saida = []
    monkeypatch.setattr(
        e2e, "build_deps",
        lambda lab, env, sem_docker=False: e2e.Deps(out=saida.append, check_port=lambda _p: False, env=env),
    )
    e2e.main(["--sem-docker", "01"], env=env)
    return saida


def test_sem_docker_com_chaves_no_ambiente_avisa_na_partida_que_nao_renova(e2e, monkeypatch):
    saida = _main_sem_docker(e2e, monkeypatch, {"AWS_ACCESS_KEY_ID": "AKIAFAKE"})
    assert e2e.NO_REFRESH_NOTICE in saida


def test_sem_docker_sem_chaves_no_ambiente_nao_avisa_de_renovacao(e2e, monkeypatch):
    saida = _main_sem_docker(e2e, monkeypatch, {"AWS_PROFILE": "sso"})
    assert e2e.NO_REFRESH_NOTICE not in saida


# (h) o modo Docker padrão não muda
def test_build_deps_padrao_usa_docker(e2e, monkeypatch):
    e2e._ensure_repo_on_path()
    pytest.importorskip("boto3")
    deps = e2e.build_deps("lab-01", {})
    assert deps.docker_available is e2e.docker_is_available
    assert deps.platform_up.__self__.__class__ is e2e.IsolatedPlatform


def test_build_deps_sem_docker_usa_plataforma_local(e2e):
    pytest.importorskip("boto3")
    deps = e2e.build_deps("lab-01", _env_temp(), sem_docker=True)
    assert deps.docker_available is None
    assert deps.platform_up.__self__.__class__ is e2e.LocalPlatform
    assert deps.platform_down.__self__ is deps.platform_up.__self__


# (b) e (c) pré-condições
def _preconds(e2e, env, check_port=lambda _p: True, export=None, docker=_falha):
    saida = []
    deps = e2e.Deps(
        out=saida.append, check_port=check_port, docker_available=docker,
        export_credentials=export or (lambda prof: e2e.resolve_temporary_credentials(env, prof, now=lambda: AGORA)),
        env=env,
    )
    ctx = e2e.E2EContext(lab_id="lab-01", deps=deps, ledger=e2e.Ledger())
    return e2e.check_preconditions(ctx), "\n".join(saida)


def test_porta_ocupada_recusa_no_modo_novo(e2e):
    codigo, texto = _preconds(e2e, _env_temp(), check_port=lambda _p: False)
    assert codigo == e2e.EXIT_PRECONDITION
    assert "5052" in texto


def test_sem_credenciais_recusa_com_3(e2e, hc):
    def sem(_profile):
        raise hc.CredentialsExportError("falha ao exportar credenciais")

    codigo, _ = _preconds(e2e, {}, export=sem)
    assert codigo == e2e.EXIT_PRECONDITION


def test_modo_novo_nao_consulta_docker(e2e):
    codigo, _ = _preconds(e2e, _env_temp(), docker=None)
    assert codigo == 0


def test_chaves_de_longa_duracao_sao_recusadas_sem_vazar_valores(e2e, hc):
    env = {"AWS_ACCESS_KEY_ID": CHAVE, "AWS_SECRET_ACCESS_KEY": SEGREDO}
    with pytest.raises(hc.LongLivedCredentialsError) as exc:
        e2e.resolve_temporary_credentials(env, "default", now=lambda: AGORA)
    assert SEGREDO not in str(exc.value) and CHAVE not in str(exc.value)
    codigo, texto = _preconds(e2e, env)
    assert codigo == e2e.EXIT_PRECONDITION
    assert SEGREDO not in texto and CHAVE not in texto


def test_chaves_com_token_mas_sem_expiracao_sao_recusadas(e2e, hc):
    env = _env_temp()
    del env["AWS_CREDENTIAL_EXPIRATION"]
    with pytest.raises(hc.CredentialsExportError) as exc:
        e2e.resolve_temporary_credentials(env, "default", now=lambda: AGORA)
    assert "AWS_CREDENTIAL_EXPIRATION" in str(exc.value)
    for valor in (SEGREDO, CHAVE, TOKEN):
        assert valor not in str(exc.value)


def test_expiracao_invalida_e_recusada(e2e, hc):
    env = _env_temp()
    env["AWS_CREDENTIAL_EXPIRATION"] = "amanha"
    with pytest.raises(hc.CredentialsExportError):
        e2e.resolve_temporary_credentials(env, "default", now=lambda: AGORA)


def test_provedor_que_devolve_longa_duracao_e_recusado(e2e, hc):
    def longa(_profile):
        raise hc.LongLivedCredentialsError("profile de longa duracao")

    codigo, _ = _preconds(e2e, {}, export=longa)
    assert codigo == e2e.EXIT_PRECONDITION


def test_sem_chaves_no_ambiente_usa_o_provedor_com_o_profile(e2e, hc):
    pedidos = []

    def provedor(profile):
        pedidos.append(profile)
        return _temp(hc)

    creds = e2e.resolve_temporary_credentials({}, "meu-sso", export=provedor, now=lambda: AGORA)
    assert pedidos == ["meu-sso"]
    assert creds.session_token == TOKEN


# (d) expiração
@pytest.mark.parametrize("horas", [1, 5])
def test_expiracao_do_filho_vem_da_expiracao_real_do_ambiente(e2e, horas):
    plat, popen = _local(e2e, env=_env_temp(horas))
    assert plat.up() is True
    esperado = (AGORA + timedelta(hours=horas)).strftime("%Y-%m-%dT%H:%M:%SZ")
    assert popen.chamadas[0][1]["env"]["WORKSHOP_CREDENTIALS_EXPIRATION"] == esperado
    plat.down()


@pytest.mark.parametrize("horas", [3, 7])
def test_expiracao_do_filho_vem_do_provedor(e2e, hc, horas):
    plat, popen = _local(e2e, env={}, export=lambda _p: _temp(hc, horas))
    assert plat.up() is True
    esperado = (AGORA + timedelta(hours=horas)).strftime("%Y-%m-%dT%H:%M:%SZ")
    assert popen.chamadas[0][1]["env"]["WORKSHOP_CREDENTIALS_EXPIRATION"] == esperado
    plat.down()


def test_credencial_expirada_e_recusada_sem_subir_processo(e2e, hc):
    with pytest.raises(hc.CredentialsExportError):
        e2e.resolve_temporary_credentials(_env_temp(horas=-1), "default", now=lambda: AGORA)
    with pytest.raises(hc.CredentialsExportError):
        e2e.resolve_temporary_credentials({}, "p", export=lambda _p: _temp(hc, -1), now=lambda: AGORA)
    plat, popen = _local(e2e, env=_env_temp(horas=-1))
    with pytest.raises(hc.CredentialsExportError):
        plat.up()
    assert popen.chamadas == []


# (e) comando e ambiente do filho
def test_comando_e_ambiente_do_filho(e2e):
    env = dict(_env_temp(), AWS_PROFILE="meu-profile", AWS_DEFAULT_REGION="sa-east-1", PATH="/bin",
               OUTRA_VARIAVEL="nao-deve-passar", HTTPS_PROXY="http://proxy.invalido:3128")
    plat, popen = _local(e2e, env=env)
    assert plat.up() is True
    cmd, kwargs = popen.chamadas[0]
    assert cmd[0] == sys.executable and cmd[1] == "-c"
    assert "127.0.0.1" in cmd[2] and "0.0.0.0" not in cmd[2]
    assert "create_app" in cmd[2] and "make_server" in cmd[2]
    for valor in (CHAVE, SEGREDO, TOKEN):
        assert not any(valor in parte for parte in cmd)
    filho = kwargs["env"]
    assert filho["WORKSHOP_PORT"] == str(e2e.E2E_PORT) == "5052"
    assert "AWS_PROFILE" not in filho and "OUTRA_VARIAVEL" not in filho
    assert filho["AWS_DEFAULT_REGION"] == "sa-east-1"
    assert filho["PATH"] == "/bin" and filho["HTTPS_PROXY"] == "http://proxy.invalido:3128"
    assert filho["AWS_SESSION_TOKEN"] == TOKEN
    assert filho["AWS_EC2_METADATA_DISABLED"] == "true"
    assert filho["AWS_SHARED_CREDENTIALS_FILE"] == filho["AWS_CONFIG_FILE"] == __import__("os").devnull
    assert filho["WORKSHOP_PROGRESS_FILE"].endswith("progress.json")
    assert str(plat.tmpdir) in filho["WORKSHOP_PROGRESS_FILE"]
    assert kwargs["cwd"] == str(e2e.REPO_ROOT)
    if __import__("os").name != "nt":
        assert kwargs["start_new_session"] is True
    plat.down()


def test_regiao_padrao_do_filho(e2e):
    plat, popen = _local(e2e)
    plat.up()
    assert popen.chamadas[0][1]["env"]["AWS_DEFAULT_REGION"] == "us-east-1"
    plat.down()


def test_falha_de_subida_devolve_false_e_para_o_processo(e2e):
    plat, popen = _local(e2e, saudavel=False, popen=_Popen())
    tempo = iter(range(0, 10000, 30))
    plat._clock = lambda: float(next(tempo))
    assert plat.up() is False
    assert popen.procs[0].eventos[0] == "terminate"
    plat.down()
    assert plat.tmpdir is None


def test_processo_que_morre_na_subida_devolve_false(e2e):
    plat, popen = _local(e2e, popen=_Popen(vivo=False))
    assert plat.up() is False
    plat.down()


def test_log_de_falha_e_mascarado(e2e):
    saida = []
    plat, popen = _local(e2e, popen=_Popen(vivo=False))
    plat._out = saida.append
    original = popen.__call__

    def com_log(cmd, **kwargs):
        kwargs["stdout"].write(("erro com %s dentro\n" % SEGREDO).encode())
        return original(cmd, **kwargs)

    plat._popen = com_log
    assert plat.up() is False
    texto = "\n".join(saida)
    assert "erro com" in texto and SEGREDO not in texto
    plat.down()


# (f) encerramento
def test_down_termina_remove_tmp_e_e_idempotente(e2e):
    plat, popen = _local(e2e)
    plat.up()
    tmp = plat.tmpdir
    assert tmp.exists()
    assert plat.down() is True
    assert popen.procs[0].eventos == ["terminate", "wait"]
    assert not tmp.exists()
    assert plat.down() is True
    assert popen.procs[0].eventos == ["terminate", "wait"]


def test_down_usa_kill_se_o_processo_nao_sai(e2e):
    plat, popen = _local(e2e, popen=_Popen(nao_sai=True))
    plat.up()
    plat.down()
    assert "kill" in popen.procs[0].eventos and popen.procs[0].vivo is False


def test_ctrl_c_durante_a_espera_do_terminate_ainda_mata_o_filho(e2e):
    plat, popen = _local(e2e, popen=_Popen(espera_interrompe=True))
    plat.up()
    tmp = plat.tmpdir
    with pytest.raises(KeyboardInterrupt):
        plat.down()
    assert "kill" in popen.procs[0].eventos and popen.procs[0].vivo is False
    assert not tmp.exists()


def _deps_locais(e2e, reg, plat, **extra):
    primeiro = e2e.task_step_ids("lab-01")[0]
    solver = SimpleNamespace(act=lambda _c: reg._ponto("act"), wrong=None)
    quedas = []
    original = plat.down

    def down():
        quedas.append(1)
        return original()

    dados = dict(
        out=lambda _t: None, ask=lambda _p: "sim", check_port=lambda _p: True,
        export_credentials=lambda prof: e2e.resolve_temporary_credentials(plat.env, prof, now=lambda: AGORA),
        docker_available=None, caller_identity=lambda: "conta-ficticia",
        platform_up=plat.up, platform_down=down, platform_refresh=plat.refresh,
        api=reg, aws=reg, solvers={primeiro: solver}, clock=reg.clock, sleep=reg.sleep, env=plat.env,
    )
    dados.update(extra)
    return e2e.Deps(**dados), quedas


@pytest.mark.parametrize("ponto", ["deploy", "validate", "act"])
def test_run_e2e_com_ctrl_c_derruba_o_filho_uma_vez(e2e, ponto):
    reg = _Registro(ponto)
    plat, popen = _local(e2e)
    deps, quedas = _deps_locais(e2e, reg, plat)
    assert e2e.run_e2e("lab-01", deps) == e2e.EXIT_INTERRUPTED
    assert quedas == [1]
    assert popen.procs[0].vivo is False and popen.procs[0].eventos[0] == "terminate"
    assert plat.tmpdir is None


def test_run_e2e_com_deploy_falhando_derruba_o_filho(e2e):
    reg = _Registro(None)

    def deploy_quebra(_lab):
        raise RuntimeError("deploy quebrou")

    reg.deploy = deploy_quebra
    plat, popen = _local(e2e)
    deps, quedas = _deps_locais(e2e, reg, plat)
    assert e2e.run_e2e("lab-01", deps) == e2e.EXIT_FAILED
    assert quedas == [1]
    assert popen.procs[0].vivo is False


def test_run_e2e_com_falha_de_subida_derruba_o_filho(e2e):
    reg = _Registro(None)
    plat, popen = _local(e2e, saudavel=False)
    tempo = iter(range(0, 10000, 30))
    plat._clock = lambda: float(next(tempo))
    deps, quedas = _deps_locais(e2e, reg, plat)
    assert e2e.run_e2e("lab-01", deps) == e2e.EXIT_PRECONDITION
    assert quedas == [1]
    assert popen.procs[0].vivo is False
    assert plat.tmpdir is None
    assert "deploy" not in reg.eventos


def test_run_e2e_credencial_de_longa_duracao_nao_cria_nada(e2e, hc):
    reg = _Registro(None)
    env = {"AWS_ACCESS_KEY_ID": CHAVE, "AWS_SECRET_ACCESS_KEY": SEGREDO}
    plat, popen = _local(e2e, env=env)
    deps, quedas = _deps_locais(e2e, reg, plat)
    assert e2e.run_e2e("lab-01", deps) == e2e.EXIT_PRECONDITION
    assert popen.chamadas == [] and quedas == [] and reg.eventos == []


# (g) refresh
def test_refresh_sobe_de_novo_com_credenciais_novas(e2e, hc):
    atuais = [_temp(hc, 1)]
    plat, popen = _local(e2e, env={}, export=lambda _p: atuais[0])
    plat.up()
    atuais[0] = _temp(hc, 6)
    assert plat.refresh() is True
    assert len(popen.chamadas) == 2
    assert popen.procs[0].vivo is False and popen.procs[1].vivo is True
    esperado = (AGORA + timedelta(hours=6)).strftime("%Y-%m-%dT%H:%M:%SZ")
    assert popen.chamadas[1][1]["env"]["WORKSHOP_CREDENTIALS_EXPIRATION"] == esperado
    assert popen.chamadas[0][1]["env"]["WORKSHOP_PROGRESS_FILE"] == popen.chamadas[1][1]["env"]["WORKSHOP_PROGRESS_FILE"]
    plat.down()
    assert popen.procs[1].vivo is False


def test_refresh_com_credenciais_expiradas_nao_derruba_o_servidor(e2e, hc):
    atuais = [_temp(hc, 1)]
    plat, popen = _local(e2e, env={}, export=lambda _p: atuais[0])
    plat.up()
    atuais[0] = _temp(hc, -1)
    assert plat.refresh() is False
    assert len(popen.chamadas) == 1 and popen.procs[0].vivo is True
    plat.down()


def test_refresh_sem_subir_devolve_false(e2e):
    plat, popen = _local(e2e)
    assert plat.refresh() is False and popen.chamadas == []


# Revisão: fonte única de credenciais no modo --sem-docker
def test_host_usa_as_chaves_validadas_e_ignora_aws_profile(e2e, monkeypatch):
    boto3 = pytest.importorskip("boto3")
    criadas = []
    monkeypatch.setattr(boto3, "Session", lambda **kw: criadas.append(kw) or MagicMock())
    env = dict(_env_temp(), AWS_PROFILE="profile-longa-duracao")
    deps = e2e.build_deps("lab-01", env, sem_docker=True)
    deps.aws.client("sts")
    assert len(criadas) == 1
    assert criadas[0]["aws_access_key_id"] == CHAVE
    assert criadas[0]["aws_session_token"] == TOKEN
    assert "profile_name" not in criadas[0]


def test_host_sem_chaves_no_ambiente_usa_o_profile(e2e, monkeypatch):
    boto3 = pytest.importorskip("boto3")
    criadas = []
    monkeypatch.setattr(boto3, "Session", lambda **kw: criadas.append(kw) or MagicMock())
    deps = e2e.build_deps("lab-01", {"AWS_PROFILE": "sso"}, sem_docker=True)
    deps.aws.client("sts")
    assert criadas[0]["profile_name"] == "sso"


def test_refresh_com_chaves_no_ambiente_avisa_e_nao_reinicia(e2e):
    saida = []
    popen = _Popen()
    plat = e2e.LocalPlatform(
        _env_temp(), popen=popen, health=lambda _p: True, clock=lambda: 0.0,
        sleep=lambda _s: None, now=lambda: AGORA, out=saida.append,
    )
    plat.up()
    assert plat.refresh() is False
    assert len(popen.chamadas) == 1 and popen.procs[0].vivo is True
    texto = "\n".join(saida)
    assert "validade das chaves" in texto and "SSO" in texto
    plat.down()


# Requirement 9: o e2e lista o que cria e pede confirmacao, sem custo nem links de precos.
@pytest.mark.parametrize("lab_id", MODULOS)
def test_lista_de_recursos_nao_mostra_custo_nem_precos(e2e, lab_id):
    texto = e2e.format_resource_plan(lab_id, "us-east-1", e2e.cost_notice_for(lab_id))
    assert "workshop-%s" % lab_id in texto and "us-east-1" in texto
    assert "Servicos:" in texto
    assert not re.search(r"https?://|pricing|preco|custo|USD|\$", texto, re.IGNORECASE)


def test_lista_de_recursos_do_modulo_02_cita_crawlers_e_residuo(e2e):
    texto = e2e.format_resource_plan("lab-02", "us-east-1", e2e.cost_notice_for("lab-02"))
    for nome in ("workshop-lab-02-pedidos", "workshop-lab-02-fontes", "/aws-glue/crawlers"):
        assert nome in texto


@pytest.mark.parametrize("resposta,esperado", [("sim", True), (" SIM ", True), ("", False), ("s", False)])
def test_confirmacao_so_aceita_sim(e2e, resposta, esperado):
    saida = []
    deps = e2e.Deps(out=saida.append, ask=lambda _p: resposta)
    ctx = e2e.E2EContext(lab_id="lab-01", deps=deps, ledger=e2e.Ledger())
    assert e2e.confirm_creation(ctx) is esperado
    assert not re.search(r"https?://|custo|USD", "\n".join(saida), re.IGNORECASE)


def test_confirmacao_com_eof_recusa(e2e):
    def ask(_p):
        raise EOFError

    ctx = e2e.E2EContext(lab_id="lab-01", deps=e2e.Deps(out=lambda _t: None, ask=ask), ledger=e2e.Ledger())
    assert e2e.confirm_creation(ctx) is False
