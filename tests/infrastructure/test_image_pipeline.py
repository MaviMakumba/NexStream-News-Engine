"""CI'da build → GHCR → sunucuda pull hattının parçaları senkron kalmalı: compose'daki imaj
adları, workflow matrisi ve deploy betiği."""
import re
import shutil
import subprocess
from pathlib import Path

import pytest
import yaml

pytestmark = pytest.mark.drift

ROOT = Path(__file__).resolve().parents[2]
PREFIX = "ghcr.io/mavimakumba/nexstream-"


def _compose():
    return yaml.safe_load((ROOT / "docker-compose.prod.yml").read_text(encoding="utf-8"))["services"]


def _workflow():
    return yaml.safe_load((ROOT / ".github/workflows/tests.yml").read_text(encoding="utf-8"))


def _built_services() -> dict:
    return {name: svc for name, svc in _compose().items() if "build" in svc}


def test_every_built_prod_service_has_a_ghcr_image():
    for name, svc in _built_services().items():
        assert svc.get("image", "").startswith(PREFIX), f"{name}: image: {PREFIX}... yok"


def test_workflow_matrix_builds_exactly_the_images_compose_uses():
    compose_images = {svc["image"].split(":")[0].removeprefix(PREFIX) for svc in _built_services().values()}
    matrix = _workflow()["jobs"]["build-images"]["strategy"]["matrix"]["include"]
    assert {m["name"] for m in matrix} == compose_images


def test_matrix_dockerfiles_match_compose_build_definitions():
    matrix = {m["name"]: m for m in _workflow()["jobs"]["build-images"]["strategy"]["matrix"]["include"]}
    for name, svc in _built_services().items():
        image_name = svc["image"].split(":")[0].removeprefix(PREFIX)
        build = svc["build"]
        context = build if isinstance(build, str) else build.get("context", ".")
        dockerfile = "Dockerfile" if isinstance(build, str) else build.get("dockerfile", "Dockerfile")
        m = matrix[image_name]
        assert Path(m["context"]).as_posix().strip("./") == Path(context).as_posix().strip("./"), (name, m, build)
        assert Path(m["file"]).name == dockerfile, (name, m, build)


def test_deploy_script_pulls_every_service_that_has_a_built_image():
    script = (ROOT / "infra/scripts/deploy_images.sh").read_text(encoding="utf-8")
    declared = set(re.search(r'SERVICES="([^"]+)"', script).group(1).split())
    assert declared == set(_built_services())


def test_deploy_never_builds_on_the_server():
    script = (ROOT / "infra/scripts/deploy_images.sh").read_text(encoding="utf-8")
    code = "\n".join(line for line in script.splitlines() if not line.lstrip().startswith("#"))
    assert "--no-build" in code
    assert not re.search(r"\bup\s+[^\n]*--build", code)
    workflow = (ROOT / ".github/workflows/tests.yml").read_text(encoding="utf-8")
    assert "up --build" not in workflow.split("name: Deploy to production")[1]


def test_deploy_job_waits_for_image_build():
    assert "build-images" in _workflow()["jobs"]["deploy"]["needs"]


def test_builds_are_deterministic_so_unchanged_services_are_not_recreated():
    """Aynı içerik = aynı digest: aksi halde her deploy TÜM servisleri (özellikle RAM-ağır
    embedder'ı) yeniden yaratır."""
    steps = _workflow()["jobs"]["build-images"]["steps"]
    build = next(s for s in steps if "build-push-action" in s.get("uses", ""))["with"]
    assert "SOURCE_DATE_EPOCH=" in build["build-args"]
    assert "rewrite-timestamp=true" in build["outputs"]


def test_pr_check_builds_on_the_same_architecture_as_production():
    """Farklı runner = PR'da yeşil, main'de (ARM) kırık build."""
    check = yaml.safe_load((ROOT / ".github/workflows/images-check.yml").read_text(encoding="utf-8"))
    assert check["jobs"]["build"]["runs-on"] == _workflow()["jobs"]["build-images"]["runs-on"]


def test_jobs_that_need_a_server_are_skipped_when_none_is_configured():
    uptime = yaml.safe_load((ROOT / ".github/workflows/uptime.yml").read_text(encoding="utf-8"))
    assert "vars.DEPLOY_ENABLED == 'true'" in _workflow()["jobs"]["deploy"]["if"]
    assert "vars.DEPLOY_ENABLED == 'true'" in uptime["jobs"]["check"]["if"]


def test_monitoring_never_uses_the_deploy_key():
    """Izleme anahtari sunucuda yalniz check_server.sh calistirabilir; deploy anahtari tam yetkili."""
    text = (ROOT / ".github/workflows/uptime.yml").read_text(encoding="utf-8")
    assert "DEPLOY_SSH_KEY" not in text
    assert yaml.safe_load(text)["jobs"]["check"]["environment"] == "monitoring"
    assert _workflow()["jobs"]["deploy"]["environment"] == "production"


def test_ssh_host_key_is_pinned_and_server_address_stays_out_of_public_logs():
    """Actions logları herkese açık; repo değişkenleri orada maskelenmez, secret'lar maskelenir."""
    for name in ("tests.yml", "uptime.yml"):
        text = (ROOT / ".github/workflows" / name).read_text(encoding="utf-8")
        assert "vars.DEPLOY_HOST" not in text and "vars.DEPLOY_KNOWN_HOSTS" not in text, name
        assert "DEPLOY_KNOWN_HOSTS" in text, name
        assert "StrictHostKeyChecking=no" not in text, name


def test_server_check_covers_every_long_running_app_container():
    """Yeni servis eklenip denetime unutulursa çöküşü sessiz kalır (13 Eyl scheduler)."""
    script = (ROOT / "infra/scripts/check_server.sh").read_text(encoding="utf-8")
    checked = set(re.search(r"for name in ([^;]+);", script).group(1).split())
    monitoring = {"prometheus", "grafana", "loki", "promtail"}
    containers = {svc["container_name"].removeprefix("nexstream_") for svc in _compose().values()}
    assert checked == containers - monitoring


SHELL_SCRIPTS = sorted(p.relative_to(ROOT).as_posix() for p in (ROOT / "infra").rglob("*.sh"))


@pytest.mark.skipif(shutil.which("bash") is None, reason="bash yok")
@pytest.mark.parametrize("script", SHELL_SCRIPTS)
def test_shell_scripts_have_valid_syntax(script):
    result = subprocess.run(["bash", "-n", str(ROOT / script)], capture_output=True)
    if result.returncode == 127:  # Windows'ta `bash` = çalışmayan WSL kabuğu; CI (Linux) gerçek denetimi yapar
        pytest.skip("bash çalıştırılamadı")
    assert result.returncode == 0, result.stderr
