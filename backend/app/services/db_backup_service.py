"""
Backup de la base de datos con pg_dump en formato custom (binario y comprimido).
Se descarga como .bak y se restaura con pg_restore, por ejemplo:
    pg_restore --clean --if-exists --no-owner -d <base> backup.bak
"""
import glob
import os
import shutil
import subprocess
import tempfile
from datetime import datetime
from typing import Optional

from app.core.config import settings

PG_DUMP_TIMEOUT_SECONDS = 600


class BackupError(Exception):
    pass


def _version_key(path: str) -> float:
    # C:\Program Files\PostgreSQL\18\bin\pg_dump.exe -> 18
    try:
        return float(os.path.basename(os.path.dirname(os.path.dirname(path))))
    except ValueError:
        return 0.0


def find_pg_dump() -> Optional[str]:
    if settings.PG_DUMP_PATH:
        return settings.PG_DUMP_PATH if os.path.isfile(settings.PG_DUMP_PATH) else None
    found = shutil.which("pg_dump")
    if found:
        return found
    candidates = []
    for base in (os.environ.get("ProgramFiles"), os.environ.get("ProgramFiles(x86)")):
        if base:
            candidates += glob.glob(os.path.join(base, "PostgreSQL", "*", "bin", "pg_dump.exe"))
    # La versión más nueva: pg_dump puede leer servidores de su versión o anteriores
    return max(candidates, key=_version_key) if candidates else None


def backup_filename(now: Optional[datetime] = None) -> str:
    stamp = (now or datetime.now()).strftime("%Y%m%d_%H%M%S")
    return f"backup_{settings.POSTGRES_DB}_{stamp}.bak"


def create_backup_file() -> str:
    """
    Genera el dump en un archivo temporal y devuelve su ruta (quien llama lo borra).
    Es bloqueante: llamarlo desde un thread.
    """
    pg_dump = find_pg_dump()
    if not pg_dump:
        raise BackupError("No se encontró pg_dump. Instalá las herramientas de PostgreSQL o configurá PG_DUMP_PATH en el .env.")

    fd, path = tempfile.mkstemp(prefix="esports_backup_", suffix=".bak")
    os.close(fd)
    env = {**os.environ, "PGPASSWORD": settings.POSTGRES_PASSWORD}
    cmd = [
        pg_dump,
        "--host", settings.POSTGRES_SERVER,
        "--port", str(settings.POSTGRES_PORT),
        "--username", settings.POSTGRES_USER,
        "--dbname", settings.POSTGRES_DB,
        "--format", "custom",
        "--file", path,
    ]
    try:
        result = subprocess.run(cmd, env=env, capture_output=True, text=True, timeout=PG_DUMP_TIMEOUT_SECONDS)
    except subprocess.TimeoutExpired:
        os.remove(path)
        raise BackupError("El backup tardó demasiado y se canceló.")
    except OSError as e:
        os.remove(path)
        raise BackupError(f"No se pudo ejecutar pg_dump: {e}")

    if result.returncode != 0:
        os.remove(path)
        detail = (result.stderr or "").strip().splitlines()
        raise BackupError(f"pg_dump falló: {detail[-1] if detail else 'error desconocido'}")
    return path
