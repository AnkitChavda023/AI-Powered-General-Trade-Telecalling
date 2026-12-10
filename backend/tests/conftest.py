import shutil
import sqlite3
import tempfile
from pathlib import Path

import pytest

from app import config, db, repository
from app.agent.session import SESSIONS

_tmp = Path(tempfile.mkdtemp(prefix="marico-tests-"))
config.RUNTIME_DIR = _tmp
config.DB_PATH = _tmp / "test.db"
config.OUTPUTS_DIR = _tmp / "outputs"
TEMPLATE_DB = _tmp / "template.db"


@pytest.fixture(scope="session", autouse=True)
def template_db():
    db.load_workbook()
    conn = sqlite3.connect(config.DB_PATH)
    conn.execute("PRAGMA wal_checkpoint(TRUNCATE)")
    conn.close()
    shutil.copy(config.DB_PATH, TEMPLATE_DB)


@pytest.fixture(autouse=True)
def fresh_db(template_db):
    shutil.copy(TEMPLATE_DB, config.DB_PATH)
    repository.clear_caches()
    SESSIONS.clear()
    yield
