"""Run a private, persistent local demo. Ctrl+C stops only its child processes and database."""

import argparse
from contextlib import contextmanager
import json
import os
from pathlib import Path
import secrets
import shutil
import socket
import subprocess
import sys
import time
from urllib.parse import quote
import httpx

from backend.config import Settings, load_settings
from backend.database import Database
from pydantic import SecretStr
from scripts.smoke_postgres import _run


ROOT = Path(__file__).resolve().parents[1]
PG_BIN = Path(os.environ.get("CLOUDRCA_PG_BIN") or (r"C:\Program Files\PostgreSQL\17\bin" if os.name == "nt" else "/usr/lib/postgresql/17/bin"))
EXE = ".exe" if os.name == "nt" else ""


def stop_child(process):
    if process.poll() is None:
        if os.name == "nt":
            subprocess.run(["taskkill.exe", "/PID", str(process.pid), "/T", "/F"],
                           stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                           creationflags=subprocess.CREATE_NO_WINDOW, timeout=15)
        else:
            process.terminate()
        process.wait(timeout=15)


@contextmanager
def private_database(root: Path, pg_bin=PG_BIN):
    root = root.resolve()
    if not root.is_relative_to(ROOT / ".local"):
        raise ValueError("Private data must stay in the project .local directory")
    root.mkdir(parents=True, exist_ok=True)
    data, password_file = root / "data", root / "db-password"
    if not password_file.exists():
        password_file.write_text(secrets.token_urlsafe(32), encoding="utf-8")
    password = password_file.read_text(encoding="utf-8")
    env = {k: v for k, v in os.environ.items() if not k.startswith("PG") and k not in {"GROQ_API_KEY", "OPENROUTER_API_KEY", "GEMINI_API_KEY", "GOOGLE_API_KEY"}}
    env["PGPASSWORD"] = password

    def command(name, args):
        result = _run([str(pg_bin / (name + EXE)), *map(str, args)], env=env,
                      timeout=120 if name == "initdb" else 40)
        if result.returncode:
            reason = "restricted_token" if "restricted token" in result.stderr else "private_postgres_command_failed"
            detail = (result.stderr or result.stdout or "").strip().splitlines()[-1:] or [""]
            raise RuntimeError(f"{reason} ({name}): {detail[0][:200]}")
        return result

    if (data / "PG_VERSION").exists():
        status = _run([str(pg_bin / ("pg_ctl" + EXE)), "-D", str(data), "status"], env=env)
        if status.returncode == 0:
            raise RuntimeError("Demo database is already running; stop the existing demo first")
    else:
        command("initdb", ["-D", data, "--username=cloudrca", "--auth=scram-sha-256", "--pwfile", password_file, "--encoding=UTF8", "--locale=C"])
    with socket.socket() as probe:
        probe.bind(("127.0.0.1", 0))
        port = probe.getsockname()[1]
    try:
        command("pg_ctl", ["-D", data, "-l", root / "postgres.log", "-o", f"-h 127.0.0.1 -p {port}", "-w", "-t", "20", "start"])
        yield f"postgresql+psycopg://cloudrca:{quote(password, safe='')}@127.0.0.1:{port}/postgres"
    finally:
        status = _run([str(pg_bin / ("pg_ctl" + EXE)), "-D", str(data), "status"], env=env)
        if status.returncode == 0:
            command("pg_ctl", ["-D", data, "-m", "fast", "-w", "-t", "15", "stop"])
        elif "no server running" not in (status.stdout + status.stderr).lower():
            raise RuntimeError("private_postgres_stop_unverified")


def safe_reason(error):
    """Short failure reason with any secret-looking text removed."""
    text = f"{type(error).__name__}: {error}"[:300]
    for secret_file in (ROOT / ".local/demo/db-password",):
        try:
            secret = secret_file.read_text(encoding="utf-8").strip()
        except OSError:
            continue
        if secret:
            text = text.replace(secret, "***").replace(quote(secret, safe=""), "***")
    if "://" in text:
        text = text.split("://")[0] + "://***"
    return text


def demo_environment(url):
    env = os.environ.copy()
    env.update(DATABASE_URL=url, CLOUDRCA_ENV_FILE=str(ROOT / ".env"), PYTHONUNBUFFERED="1",
               LANGSMITH_TRACING="false", LANGCHAIN_TRACING_V2="false", NEXT_TELEMETRY_DISABLED="1")
    return env


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--pg-bin", type=Path, default=PG_BIN)
    parser.add_argument("--stop", action="store_true", help="Ask this demo launcher to stop its own processes")
    args = parser.parse_args()
    stop_file = ROOT / ".local/demo/stop-request"
    if args.stop:
        stop_file.parent.mkdir(parents=True, exist_ok=True)
        stop_file.touch()
        print("Stop requested for the local demo launcher; data will be retained.")
        return
    stop_file.unlink(missing_ok=True)
    processes, files = [], []
    try:
        for port in (3000, 8000):
            with socket.socket() as probe:
                try:
                    probe.bind(("127.0.0.1", port))
                except OSError:
                    raise RuntimeError(f"port_{port}_busy: another program (often an old demo api/web) still uses it") from None
        with private_database(ROOT / ".local/demo", args.pg_bin) as url:
            base = load_settings(ROOT / ".env")
            database = Database(base.model_copy(update={"database_url": SecretStr(url)}))
            try:
                database.initialize()
                login_path = ROOT / ".local/demo/login.json"
                if not login_path.exists():
                    login_path.write_text(json.dumps({"email": "demo@localhost", "password": secrets.token_urlsafe(20)}), encoding="utf-8")
                login = json.loads(login_path.read_text(encoding="utf-8"))
                database.create_user(login["email"], login["password"])
            finally:
                database.engine.dispose()
            env = demo_environment(url)
            commands = [([sys.executable, "-m", "uvicorn", "backend.app:create_app", "--factory", "--host", "127.0.0.1", "--port", "8000"], "api"),
                        ([sys.executable, "-m", "backend.worker"], "worker"),
                        ([shutil.which("node"), str(ROOT / "frontend/node_modules/next/dist/bin/next"), "start", str(ROOT / "frontend"), "--hostname", "127.0.0.1", "--port", "3000"], "web")]
            try:
                for command, name in commands:
                    stream = open(ROOT / f".local/demo/{name}.log", "a", encoding="utf-8")
                    files.append(stream)
                    processes.append(subprocess.Popen(command, cwd=ROOT, env=env, stdout=stream, stderr=stream,
                                                      creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0)))
                print(json.dumps({"demo": "starting", "url": "http://127.0.0.1:3000", "login_file": str(login_path),
                                  "stop": "Ctrl+C in this terminal; PostgreSQL data is retained"}), flush=True)
                started, ready = time.monotonic(), False
                while all(process.poll() is None for process in processes):
                    if stop_file.exists():
                        print("Stopping local demo; data retained.", flush=True)
                        return
                    if not ready:
                        try:
                            health = httpx.get("http://127.0.0.1:8000/api/health", timeout=1, trust_env=False)
                            web = httpx.get("http://127.0.0.1:3000", timeout=1, trust_env=False)
                            ready = health.is_success and health.json().get("status") == "ok" and web.is_success
                            if ready:
                                print(json.dumps({"demo": "ready", "url": "http://127.0.0.1:3000"}), flush=True)
                        except (httpx.HTTPError, ValueError):
                            pass
                        if not ready and time.monotonic() - started > 45:
                            raise RuntimeError("Demo startup timed out; check local logs")
                    time.sleep(1)
                raise RuntimeError("A demo process stopped; check .local/demo logs")
            finally:
                for process in reversed(processes):
                    stop_child(process)
                for stream in files:
                    stream.close()
    except KeyboardInterrupt:
        print("Demo stopped; private data retained.")
    except Exception as error:
        parser.exit(1, "Demo unavailable. Check dependencies, build, ports 3000/8000 and private PostgreSQL. Credentials withheld.\n"
                       f"Reason: {safe_reason(error)}\n")


if __name__ == "__main__":
    main()
