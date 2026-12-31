"""LabManage: gestión de insumos, protocolos y personal de laboratorio."""

import os
from datetime import timedelta
from pathlib import Path

from flask import Flask, render_template
from werkzeug.exceptions import HTTPException, NotFound

from . import db, formato, seguridad
from .rutas import (
    auth,
    estadisticas,
    insumos,
    movimientos,
    panel,
    personal,
    protocolos,
    usuarios,
)

CARPETA_PROYECTO = Path(__file__).resolve().parent.parent

ERRORES = {
    400: "No pudimos procesar el pedido",
    403: "No tenés permiso para entrar acá",
    404: "No encontramos esa página",
    405: "Esa acción no está disponible",
    413: "El formulario es demasiado grande",
}


def carpeta_de_datos() -> Path:
    """Carpeta con la base y la clave secreta. Se puede cambiar con LABMANAGE_DATOS."""
    return Path(os.environ.get("LABMANAGE_DATOS") or CARPETA_PROYECTO / "instance").resolve()


def create_app(carpeta=None, **config) -> Flask:
    carpeta = Path(carpeta).resolve() if carpeta else carpeta_de_datos()
    carpeta.mkdir(parents=True, exist_ok=True)

    app = Flask(__name__, instance_path=str(carpeta))
    app.config.update(
        BASE_DE_DATOS=carpeta / "labmanage.db",
        MAX_CONTENT_LENGTH=1024 * 1024,
        PERMANENT_SESSION_LIFETIME=timedelta(hours=12),
        SESSION_COOKIE_HTTPONLY=True,
        SESSION_COOKIE_SAMESITE="Lax",
    )
    app.config.update(config)

    con = db.conectar(app.config["BASE_DE_DATOS"])
    try:
        db.inicializar(con)
    finally:
        con.close()

    seguridad.registrar(app)
    formato.registrar(app)
    app.teardown_appcontext(db.cerrar_db)
    modulos = (auth, panel, insumos, protocolos, movimientos, estadisticas, personal, usuarios)
    for modulo in modulos:
        app.register_blueprint(modulo.bp)
    app.register_error_handler(HTTPException, _mostrar_error)
    # Un número de la URL demasiado grande para SQLite equivale a un registro inexistente.
    app.register_error_handler(OverflowError, lambda _error: _mostrar_error(NotFound()))
    return app


def _mostrar_error(error: HTTPException):
    if error.code is None or error.code < 400:
        return error
    titulo = ERRORES.get(error.code, "Algo salió mal")
    detalle = error.description if error.code == 400 else ""
    return render_template("error.html", titulo=titulo, detalle=detalle), error.code
