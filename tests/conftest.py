from datetime import date, datetime

import pytest

from labmanage import db, tiempo

HOY = date(2026, 7, 1)


@pytest.fixture(autouse=True)
def fecha_fija(monkeypatch):
    """Los datos iniciales tienen vencimientos reales: se fija la fecha de los tests."""
    monkeypatch.setattr(tiempo, "hoy", lambda: HOY)
    monkeypatch.setattr(tiempo, "ahora", lambda: datetime(2026, 7, 1, 10, 30))


@pytest.fixture
def con(tmp_path):
    """Base nueva con los datos originales importados."""
    conexion = db.conectar(tmp_path / "prueba.db")
    db.inicializar(conexion)
    yield conexion
    conexion.close()
