"""Sesión, permisos y protección de formularios (CSRF)."""

import hmac
import secrets
from functools import wraps
from pathlib import Path

from flask import abort, g, redirect, request, session, url_for

from .db import obtener_db
from .servicios import usuarios

# Todo lo que no esté en esta lista exige haber iniciado sesión.
RUTAS_PUBLICAS = {"static", "auth.ingresar", "auth.configurar"}


def clave_secreta(carpeta: Path) -> str:
    """Lee la clave que firma las sesiones o la genera la primera vez."""
    ruta = carpeta / "clave_secreta"
    try:
        with ruta.open("x", encoding="ascii") as archivo:
            archivo.write(secrets.token_hex(32))
    except FileExistsError:
        pass
    return ruta.read_text(encoding="ascii").strip()


def iniciar_sesion(usuario) -> None:
    session.clear()
    session.permanent = True
    session["usuario_id"] = usuario["id"]
    session["version"] = usuario["version_sesion"]


def token_csrf() -> str:
    if "csrf" not in session:
        session["csrf"] = secrets.token_urlsafe(32)
    return session["csrf"]


def verificar_pedido():
    """Se ejecuta antes de cada pedido: carga el usuario y valida el acceso."""
    g.usuario = None
    if request.endpoint == "static":
        return None

    usuario_id = session.get("usuario_id")
    if usuario_id is not None:
        usuario = usuarios.obtener(obtener_db(), usuario_id)
        if usuario and usuario["activo"] and usuario["version_sesion"] == session.get("version"):
            g.usuario = usuario
        else:
            session.clear()

    if request.method not in ("GET", "HEAD", "OPTIONS"):
        enviado = request.form.get("csrf_token", "")
        if not hmac.compare_digest(enviado.encode(), session.get("csrf", "").encode()) or not enviado:
            abort(400, "El formulario venció. Volvé a la página anterior, recargala y probá de nuevo.")

    if g.usuario is None and request.endpoint not in RUTAS_PUBLICAS:
        if not usuarios.hay_usuarios(obtener_db()):
            return redirect(url_for("auth.configurar"))
        siguiente = request.full_path.rstrip("?") if request.method == "GET" else None
        return redirect(url_for("auth.ingresar", siguiente=siguiente))
    return None


def solo_administrador(vista):
    @wraps(vista)
    def protegida(*args, **kwargs):
        if g.usuario["rol"] != "administrador":
            abort(403)
        return vista(*args, **kwargs)

    protegida.solo_administrador = True
    return protegida


def destino_seguro(destino: str | None) -> str:
    """Acepta solo rutas internas, para que un enlace no pueda redirigir a otro sitio."""
    if destino and destino.startswith("/") and not destino.startswith("//") and "\\" not in destino:
        if destino.isprintable():
            return destino
    return url_for("panel.inicio")


def agregar_cabeceras(respuesta):
    respuesta.headers["Content-Security-Policy"] = (
        "default-src 'self'; frame-ancestors 'none'; form-action 'self'; base-uri 'none'"
    )
    respuesta.headers["X-Content-Type-Options"] = "nosniff"
    respuesta.headers["Referrer-Policy"] = "same-origin"
    if request.endpoint != "static":
        respuesta.headers["Cache-Control"] = "no-store"
    return respuesta


def registrar(app) -> None:
    app.before_request(verificar_pedido)
    app.after_request(agregar_cabeceras)
    app.jinja_env.globals["token_csrf"] = token_csrf
    if not app.config.get("SECRET_KEY"):
        app.config["SECRET_KEY"] = clave_secreta(Path(app.instance_path))
