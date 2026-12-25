"""`src/infrastructure` HİÇBİR ZAMAN `src/adapters` import etmez: scheduler fastapi'siz
imajla koşar, aksi açılışta ModuleNotFoundError ile çökertir."""

import subprocess
import sys


def _imports_pull(module: str, forbidden: str) -> bool:
    code = (
        f"import sys; import {module}; "
        f"print(any(m == '{forbidden}' or m.startswith('{forbidden}.') for m in sys.modules))"
    )
    out = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, check=True)
    return out.stdout.strip() == "True"


def test_logger_does_not_import_fastapi():
    assert _imports_pull("src.infrastructure.logging.logger", "fastapi") is False


def test_logger_does_not_import_adapters():
    assert _imports_pull("src.infrastructure.logging.logger", "src.adapters") is False


def test_scheduler_entrypoint_does_not_import_fastapi():
    """Light image'ın gerçek giriş noktası — scheduler_service import edilebilmeli."""
    assert _imports_pull("src.adapters.scheduling.scheduler_service", "fastapi") is False
