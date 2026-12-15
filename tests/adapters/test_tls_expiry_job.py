"""TLS sertifika izleme job'ı (16 Ara 2026 — nginx eski sertifikayı sundu, site 5 gün 526).

Prob gerçek bir yerel TLS sunucusuna bağlanarak test edilir: sertifikalar test
sırasında üretilir (ağa çıkış yok). Döngü testleri asyncio.sleep'i yamalar.
"""

import asyncio
import datetime
import socket
import ssl
import subprocess
import sys
import threading
from unittest.mock import patch

import pytest
from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.x509.oid import NameOID

from src.adapters.api import metrics
from src.adapters.scheduling import tls_expiry_job
from src.adapters.scheduling.tls_expiry_job import (
    INVALID_CERT_DAYS,
    probe_cert_days_remaining,
    run_tls_expiry_job,
)

SERVER_NAME = "nexstream.test"


def _write_cert(tmp_path, name: str, not_after: datetime.datetime, not_before: datetime.datetime):
    """Kendinden imzalı sertifika: CA olarak da güvenilir kılınabilir (cafile)."""
    key = ec.generate_private_key(ec.SECP256R1())
    subject = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, name)])
    cert = (
        x509.CertificateBuilder()
        .subject_name(subject)
        .issuer_name(subject)
        .public_key(key.public_key())
        .serial_number(x509.random_serial_number())
        .not_valid_before(not_before)
        .not_valid_after(not_after)
        .add_extension(x509.SubjectAlternativeName([x509.DNSName(name)]), critical=False)
        .add_extension(x509.BasicConstraints(ca=True, path_length=None), critical=True)
        .sign(key, hashes.SHA256())
    )
    cert_path = tmp_path / f"{name}.pem"
    key_path = tmp_path / f"{name}.key"
    cert_path.write_bytes(cert.public_bytes(serialization.Encoding.PEM))
    key_path.write_bytes(key.private_bytes(
        serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8, serialization.NoEncryption(),
    ))
    return str(cert_path), str(key_path)


class _TlsServer:
    """Tek bağlantı kabul eden yerel TLS sunucusu (nginx yerine)."""

    def __init__(self, cert_path: str, key_path: str):
        self._ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        self._ctx.load_cert_chain(cert_path, key_path)
        self._sock = socket.create_server(("127.0.0.1", 0))
        self.port = self._sock.getsockname()[1]
        self._thread = threading.Thread(target=self._serve, daemon=True)
        self._thread.start()

    def _serve(self):
        conn, _ = self._sock.accept()
        try:
            with self._ctx.wrap_socket(conn, server_side=True) as tls:
                tls.recv(1)
        except (ssl.SSLError, OSError):
            pass  # istemci doğrulamayı reddedince el sıkışma burada düşer

    def close(self):
        self._sock.close()
        self._thread.join(timeout=5)


def _now():
    return datetime.datetime.now(datetime.timezone.utc)


def test_probe_returns_days_until_served_cert_expires(tmp_path):
    cert, key = _write_cert(tmp_path, SERVER_NAME, _now() + datetime.timedelta(days=30), _now() - datetime.timedelta(days=1))
    server = _TlsServer(cert, key)
    try:
        days = probe_cert_days_remaining("127.0.0.1", server.port, SERVER_NAME, 5, cafile=cert)
    finally:
        server.close()
    # Kalan süre saniye hassasiyetinde doğru olmalı (10 sn pay: test süresi +
    # sertifikanın saniyeye yuvarlanan bitişi).
    assert 30.0 - 10 / 86400 < days <= 30.0


def test_probe_reports_expired_cert_as_invalid(tmp_path):
    """Tam olarak 16 Ara olayı: nginx süresi dolmuş sertifika sunuyor."""
    cert, key = _write_cert(tmp_path, SERVER_NAME, _now() - datetime.timedelta(days=5), _now() - datetime.timedelta(days=95))
    server = _TlsServer(cert, key)
    try:
        days = probe_cert_days_remaining("127.0.0.1", server.port, SERVER_NAME, 5, cafile=cert)
    finally:
        server.close()
    assert days == INVALID_CERT_DAYS
    # Metrik açıklaması ve Grafana alert'i "-1 = geçersiz" sözleşmesine dayanır.
    assert INVALID_CERT_DAYS == -1.0


def test_probe_reports_wrong_hostname_as_invalid(tmp_path):
    cert, key = _write_cert(tmp_path, "other.test", _now() + datetime.timedelta(days=30), _now() - datetime.timedelta(days=1))
    server = _TlsServer(cert, key)
    try:
        days = probe_cert_days_remaining("127.0.0.1", server.port, SERVER_NAME, 5, cafile=cert)
    finally:
        server.close()
    assert days == INVALID_CERT_DAYS


def test_probe_raises_when_nothing_listens():
    """Bağlantı hatası 'sertifika geçersiz' DEĞİL — çağırana fırlatılır."""
    sock = socket.create_server(("127.0.0.1", 0))
    port = sock.getsockname()[1]
    sock.close()
    with pytest.raises(OSError):
        probe_cert_days_remaining("127.0.0.1", port, SERVER_NAME, 2)


# ── Döngü ───────────────────────────────────────────────────────────────────

def _run_job_once(probe_side_effect, sleeps: list):
    async def fake_sleep(seconds):
        sleeps.append(seconds)
        raise asyncio.CancelledError

    with patch.object(tls_expiry_job.settings, "tls_probe_host", "nginx"), \
         patch.object(tls_expiry_job.settings, "frontend_url", "https://nexstream.test"), \
         patch.object(tls_expiry_job, "probe_cert_days_remaining", side_effect=probe_side_effect) as probe, \
         patch.object(tls_expiry_job.asyncio, "sleep", side_effect=fake_sleep):
        asyncio.run(run_tls_expiry_job())
    return probe


def test_job_sets_gauge_and_waits_full_interval():
    sleeps: list = []
    probe = _run_job_once([42.5], sleeps)
    args = probe.call_args.args
    assert args[0] == "nginx" and args[2] == "nexstream.test"  # SNI FRONTEND_URL'den
    assert metrics.tls_cert_days_remaining._value.get() == 42.5
    assert sleeps == [tls_expiry_job.settings.tls_probe_interval_seconds]


def test_job_connection_failure_keeps_gauge_counts_and_retries_soon():
    metrics.tls_cert_days_remaining.set(55.0)
    before = metrics.tls_probe_failures_total._value.get()
    sleeps: list = []
    _run_job_once(ConnectionRefusedError("nginx yok"), sleeps)
    assert metrics.tls_cert_days_remaining._value.get() == 55.0
    assert metrics.tls_probe_failures_total._value.get() == before + 1
    assert sleeps == [tls_expiry_job.settings.tls_probe_retry_seconds]
    assert tls_expiry_job.settings.tls_probe_retry_seconds < tls_expiry_job.settings.tls_probe_interval_seconds


def test_gauge_reports_not_measured_until_first_probe():
    """Deploy sonrası ilk ölçüme kadar (nginx app'ten sonra açılır) metrik 0 değil
    NaN olmalı — 0, "sertifika bitti" diye okunur."""
    # Taze süreç: bu süreçteki gauge'u diğer testler zaten set etti.
    code = (
        "import math; from src.adapters.api import metrics as m; "
        "print(math.isnan(m.tls_cert_days_remaining._value.get()))"
    )
    out = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, check=True)
    assert out.stdout.strip() == "True"


def test_job_disabled_without_probe_host():
    with patch.object(tls_expiry_job.settings, "tls_probe_host", ""), \
         patch.object(tls_expiry_job, "probe_cert_days_remaining") as probe:
        asyncio.run(run_tls_expiry_job())
    probe.assert_not_called()
