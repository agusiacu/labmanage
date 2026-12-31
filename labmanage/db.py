"""Conexión a SQLite, transacciones y creación inicial de la base."""

import sqlite3
from contextlib import contextmanager
from pathlib import Path

from flask import current_app, g

from .migracion import importar_datos_iniciales
from .validacion import sin_acentos

VERSION_ESQUEMA = 1
CARPETA = Path(__file__).parent


def conectar(ruta) -> sqlite3.Connection:
    con = sqlite3.connect(ruta, isolation_level=None, timeout=10)
    con.row_factory = sqlite3.Row
    con.execute("PRAGMA foreign_keys = ON")
    con.create_function("sin_acentos", 1, sin_acentos, deterministic=True)
    return con


@contextmanager
def transaccion(con: sqlite3.Connection):
    """Aplica todos los cambios del bloque o ninguno.

    BEGIN IMMEDIATE reserva la escritura desde el comienzo: así el stock que se lee
    dentro del bloque no puede cambiar antes de actualizarlo.
    """
    con.execute("BEGIN IMMEDIATE")
    try:
        yield con
    except BaseException:
        con.execute("ROLLBACK")
        raise
    con.execute("COMMIT")


def inicializar(con: sqlite3.Connection, carpeta_datos=CARPETA / "datos_iniciales") -> None:
    """Crea las tablas e importa los datos originales la primera vez."""
    with transaccion(con):
        version = con.execute("PRAGMA user_version").fetchone()[0]
        if version == VERSION_ESQUEMA:
            return
        if version != 0:
            raise RuntimeError(
                f"La base tiene la versión {version} y esta aplicación usa la {VERSION_ESQUEMA}."
            )
        # executescript() cerraría la transacción, por eso se ejecuta por sentencias.
        esquema = (CARPETA / "esquema.sql").read_text(encoding="utf-8")
        for sentencia in esquema.split(";"):
            con.execute(sentencia)
        if carpeta_datos is not None:
            importar_datos_iniciales(con, Path(carpeta_datos))
        con.execute(f"PRAGMA user_version = {VERSION_ESQUEMA}")


def obtener_db() -> sqlite3.Connection:
    """Devuelve la conexión del pedido web actual."""
    if "db" not in g:
        g.db = conectar(current_app.config["BASE_DE_DATOS"])
    return g.db


def cerrar_db(_error=None) -> None:
    con = g.pop("db", None)
    if con is not None:
        con.close()
