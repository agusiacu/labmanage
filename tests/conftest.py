import shutil
from datetime import date, datetime

import pytest
from werkzeug.security import generate_password_hash

from labmanage import create_app, db, tiempo
from labmanage.servicios import usuarios

HOY = date(2026, 7, 1)
CLAVE = "clave-de-prueba"
METODO_REAL = usuarios.METODO_HASH
METODO_LIVIANO = "scrypt:1024:8:1"
HASH_DE_PRUEBA = generate_password_hash(CLAVE, METODO_LIVIANO)


@pytest.fixture(autouse=True)
def fecha_fija(monkeypatch):
    """Los datos iniciales tienen vencimientos reales: se fija la fecha de los tests."""
    monkeypatch.setattr(tiempo, "hoy", lambda: HOY)
    monkeypatch.setattr(tiempo, "ahora", lambda: datetime(2026, 7, 1, 10, 30))


@pytest.fixture(autouse=True)
def hash_liviano(monkeypatch):
    """El hash real tarda medio segundo; test_seguridad verifica aparte el que usa la app."""
    monkeypatch.setattr(usuarios, "METODO_HASH", METODO_LIVIANO)
    monkeypatch.setattr(usuarios, "_HASH_FICTICIO", HASH_DE_PRUEBA)


@pytest.fixture
def con(tmp_path):
    """Base nueva con los datos originales importados."""
    conexion = db.conectar(tmp_path / "prueba.db")
    db.inicializar(conexion)
    yield conexion
    conexion.close()


class Navegador:
    """Cliente web que envía los formularios con su token, como un navegador."""

    def __init__(self, app):
        self.cliente = app.test_client()

    def get(self, ruta, **kwargs):
        return self.cliente.get(ruta, **kwargs)

    def post(self, ruta, datos=None, **kwargs):
        with self.cliente.session_transaction() as sesion:
            token = sesion.setdefault("csrf", "token-de-prueba")
        return self.cliente.post(ruta, data={"csrf_token": token, **(datos or {})}, **kwargs)

    def ingresar(self, nombre, contrasena=CLAVE):
        return self.post("/ingresar", {"nombre": nombre, "contrasena": contrasena})


@pytest.fixture(scope="session")
def app_compartida(tmp_path_factory):
    """Crear la aplicación es lo más lento: se hace una vez por corrida."""
    carpeta = tmp_path_factory.mktemp("app")
    aplicacion = create_app(carpeta, TESTING=True)
    con = db.conectar(aplicacion.config["BASE_DE_DATOS"])
    for nombre, rol in (("ana", "administrador"), ("beto", "operador")):
        con.execute(
            """INSERT INTO usuarios (nombre, clave, contrasena_hash, rol, creado_en)
               VALUES (?, ?, ?, ?, '2026-01-01 00:00:00')""",
            (nombre, nombre, HASH_DE_PRUEBA, rol),
        )
    con.close()
    return aplicacion, aplicacion.config["BASE_DE_DATOS"]


@pytest.fixture
def app(app_compartida, tmp_path):
    """Aplicación con un administrador (ana) y un operador (beto), y una base propia."""
    aplicacion, plantilla = app_compartida
    aplicacion.config["BASE_DE_DATOS"] = shutil.copy(plantilla, tmp_path / "app.db")
    return aplicacion


@pytest.fixture
def base(app):
    """Conexión directa a la base que usa la aplicación."""
    conexion = db.conectar(app.config["BASE_DE_DATOS"])
    yield conexion
    conexion.close()


@pytest.fixture
def anonimo(app):
    return Navegador(app)


@pytest.fixture
def admin(app):
    navegador = Navegador(app)
    assert navegador.ingresar("ana").status_code == 302
    return navegador


@pytest.fixture
def operador(app):
    navegador = Navegador(app)
    assert navegador.ingresar("beto").status_code == 302
    return navegador
