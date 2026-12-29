"""Standard publish: pack dist and merged public tables, backup origin, import, restart.

Does not upload .env and does not touch LikeShop 8086/8090/8095.
Credentials are read from local secure files documented in howtorunvpsnew.md.

Usage from repo root after pnpm test / typecheck / build:

    python scripts/deploy/publish_ai_lovemoney.py
"""
from __future__ import annotations

import datetime as dt
import os
import re
import shlex
import stat
import subprocess
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts" / "deploy"))

from vps_session import (  # noqa: E402
    BACKUP_DIR,
    WEB_ROOT,
    Session,
    connect,
    load_dotenv,
    load_remote_mysql_password,
)

REMOTE_DIR = "/tmp/ailovemoney-publish"
EXPORT_SCRIPT = ROOT / "scripts" / "export-mysql.ps1"


def validate_dist_public_urls(dist_dir: Path) -> None:
    """Reject local origins baked into prerendered pages and discovery files."""
    client = dist_dir / "client"
    if not client.exists():
        return
    local_url = re.compile(r"http://(?:127\.0\.0\.1|localhost)", re.IGNORECASE)
    for path in client.rglob("*"):
        name = path.name.lower()
        if not (name in {"robots.txt", "llms.txt"} or name.endswith(".html")
                or (name.startswith("sitemap") and name.endswith(".xml"))):
            continue
        if path.is_file() and local_url.search(path.read_text(encoding="utf-8")):
            raise ValueError(f"Local URL in {path.relative_to(dist_dir)}; rebuild with PUBLIC_SITE_URL=https://aigate.live")


def pack_dist(dest: Path) -> None:
    entry = ROOT / "dist" / "server" / "entry.mjs"
    if not entry.exists():
        raise SystemExit("local dist/server/entry.mjs missing; run pnpm run build first")
    validate_dist_public_urls(ROOT / "dist")
    if dest.exists():
        dest.unlink()
    subprocess.run(["tar", "-czf", str(dest), "dist"], cwd=ROOT, check=True)
    print(f"[pack] dist {dest.stat().st_size} bytes", flush=True)


def export_sql(dest: Path) -> None:
    local = load_dotenv(ROOT / ".env")
    if local.get("MYSQL_DATABASE", "ailovemoney") != "ailovemoney":
        raise ValueError("publish requires the local ailovemoney database")
    env = os.environ.copy()
    if local.get("MYSQL_PASSWORD"):
        env["MYSQL_PASSWORD"] = local["MYSQL_PASSWORD"]
        env["MYSQL_PWD"] = local["MYSQL_PASSWORD"]
    for key in ("MYSQL_HOST", "MYSQL_PORT", "MYSQL_USER", "MYSQL_DATABASE"):
        if local.get(key):
            env[key] = local[key]
    subprocess.run(
        [
            "powershell",
            "-NoProfile",
            "-ExecutionPolicy",
            "Bypass",
            "-File",
            str(EXPORT_SCRIPT),
            "-Scope",
            "public-runtime",
            "-OutputPath",
            str(dest),
        ],
        cwd=ROOT,
        env=env,
        check=True,
    )
    raw = dest.read_bytes()
    if raw.startswith(b"\xef\xbb\xbf"):
        dest.write_bytes(raw[3:])
    print(f"[export] sql {dest.stat().st_size} bytes", flush=True)


def prune_backups(client) -> None:
    """Keep one verified-generation backup per kind; never remove unrelated files."""
    with client.open_sftp() as sftp:
        entries = [entry for entry in sftp.listdir_attr(BACKUP_DIR) if stat.S_ISREG(entry.st_mode or 0)]
        patterns = (
            r"ai\.lovemoney\.live-\d{8}-\d{6}\.tar\.gz",
            r"ailovemoney-\d{8}-\d{6}\.sql\.gz",
        )
        for pattern in patterns:
            matches = sorted(
                (entry for entry in entries if re.fullmatch(pattern, entry.filename)),
                key=lambda entry: (entry.st_mtime or 0, entry.filename), reverse=True,
            )
            for entry in matches[1:]:
                sftp.remove(f"{BACKUP_DIR}/{entry.filename}")
        # An older uncompressed backup is redundant only when a compressed one exists.
        if any(re.fullmatch(patterns[1], entry.filename) for entry in entries):
            for entry in entries:
                if re.fullmatch(r"ailovemoney-\d{8}-\d{6}\.sql", entry.filename):
                    sftp.remove(f"{BACKUP_DIR}/{entry.filename}")


def connect_with_retry():
    last_error = None
    for attempt in range(1, 5):
        try:
            print(f"[session] attempt {attempt}", flush=True)
            return connect()
        except Exception as error:
            last_error = error
            print(f"[session] retry after {type(error).__name__}", flush=True)
            time.sleep(4 * attempt)
    raise last_error


def probe_origin(session: Session, label: str, target: str, expected: int, timeout: int = 10) -> None:
    # Do not follow redirects, use a proxy, or inherit insecure options from .curlrc.
    session.run(
        f"code=$(curl -q -sS --noproxy '*' -o /dev/null -w '%{{http_code}}' --max-time {timeout} {target}) "
        f'&& echo "{label} $code" && test "$code" = {expected}'
    )


def main() -> int:
    stamp = dt.datetime.now().strftime("%Y%m%d-%H%M%S")
    site_backup = f"{BACKUP_DIR}/ai.lovemoney.live-{stamp}.tar.gz"
    db_backup = f"{BACKUP_DIR}/ailovemoney-{stamp}.sql.gz"
    mysql_password = load_remote_mysql_password()
    with tempfile.TemporaryDirectory(prefix="ailovemoney-publish-") as tmp:
        dist_tar = Path(tmp) / "dist.tar.gz"
        sql_path = Path(tmp) / "ailovemoney.sql"
        remote_dir = f"{REMOTE_DIR}-{Path(tmp).name}"
        pack_dist(dist_tar)
        export_sql(sql_path)
        client = connect_with_retry()
        session = Session(client, mysql_password)
        try:
            session.run(f"mkdir -p {remote_dir} {BACKUP_DIR}")
            with client.open_sftp() as sftp:
                sftp.put(str(dist_tar), f"{remote_dir}/dist.tar.gz")
                sftp.put(str(sql_path), f"{remote_dir}/ailovemoney.sql")
                print("[sftp] uploaded dist and sql", flush=True)
            session.run(f"tar -C /www/wwwroot -czf {site_backup} ai.lovemoney.live", timeout=180)
            backup_command = (
                "mysqldump --host=127.0.0.1 --port=3306 --user=root --single-transaction --routines --events "
                f"--default-character-set=utf8mb4 --databases ailovemoney | gzip -9 > {db_backup}"
            )
            session.run(
                f"bash -o pipefail -c {shlex.quote(backup_command)}",
                timeout=300,
                env={"MYSQL_PWD": mysql_password},
                hide=mysql_password,
            )
            session.run(f"gzip -t {db_backup}", timeout=120)
            # Remove obsolete build paths (for example deleted locale pages), not .env.
            session.run(f"tar --recursive-unlink -xzf {remote_dir}/dist.tar.gz -C {WEB_ROOT}", timeout=120)
            session.run(f"test -f {WEB_ROOT}/dist/server/entry.mjs && echo dist_ok")
            session.run(f"test -f {WEB_ROOT}/.env && echo env_kept")
            session.run(
                "mysql --host=127.0.0.1 --port=3306 --user=root --default-character-set=utf8mb4 "
                f"ailovemoney < {remote_dir}/ailovemoney.sql",
                timeout=300,
                env={"MYSQL_PWD": mysql_password},
                hide=mysql_password,
            )
            session.run(
                "mysql --host=127.0.0.1 --port=3306 --user=root -N -e "
                "\"SELECT COUNT(*) FROM ailovemoney.public_snapshot_entries; "
                "SELECT COUNT(*) FROM ailovemoney.gateway_sites; "
                "SELECT COUNT(*) FROM ailovemoney.gateway_model_prices;\"",
                env={"MYSQL_PWD": mysql_password},
                hide=mysql_password,
            )
            session.run(f"chown -R www-data:www-data {WEB_ROOT}")
            session.run("systemctl restart ai-lovemoney; sleep 2; systemctl is-active apache2 ai-lovemoney")
            session.run("ss -lntp | grep -E ':80|:443|:3101|:8086|:8090|:8095' || true")
            session.run("ps aux | grep -E 'collection|collect.py|crawlee' | grep -v grep || echo no_collector")
            session.run("systemctl list-timers --all | grep -Ei 'collect|crawlee' || echo no_collect_timer")
            probe_origin(session, "aigate_http80", "-H 'Host: aigate.live' http://127.0.0.1/", 200)
            probe_origin(session, "aigate_https443", "--resolve aigate.live:443:127.0.0.1 https://aigate.live/", 200)
            probe_origin(session, "http80", "-H 'Host: ai.lovemoney.live' http://127.0.0.1/", 308)
            probe_origin(session, "https443", "--resolve ai.lovemoney.live:443:127.0.0.1 https://ai.lovemoney.live/", 308)
            # Keep per-path diagnostics: standalone may serve prerendered files before middleware.
            for path in ("/shops", "/llm-gateway", "/official-price", "/model-leaderboard", "/guide"):
                session.run(
                    f"curl -q -sS --noproxy '*' -o /dev/null -w '{path} %{{http_code}} %{{size_download}}\\n' --max-time 20 "
                    f"--resolve ai.lovemoney.live:443:127.0.0.1 https://ai.lovemoney.live{path}"
                )
            for port, path in ((8086, "shop"), (8090, "mobile"), (8095, "admin")):
                probe_origin(session, f"{path}_{port}",
                             f"-H 'Host: dtch.yg2022.top' http://127.0.0.1:{port}/{path}/", 200, 8)
            prune_backups(client)
        finally:
            failed = sys.exc_info()[0] is not None
            try:
                session.run(f"rm -rf -- {shlex.quote(remote_dir)}")
            except Exception as error:
                if not failed:
                    raise
                print(f"[cleanup] failed after publish error: {type(error).__name__}", file=sys.stderr)
            finally:
                client.close()
        print(f"[done] site_backup={site_backup}", flush=True)
        print(f"[done] db_backup={db_backup}", flush=True)
        return 0


if __name__ == "__main__":
    sys.exit(main())
