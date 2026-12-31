from flask import Blueprint, flash, g, redirect, render_template, request, session, url_for

from ..db import obtener_db
from ..seguridad import destino_seguro, iniciar_sesion
from ..servicios import usuarios
from ..validacion import ErrorDeDatos

bp = Blueprint("auth", __name__)


@bp.route("/configuracion-inicial", methods=["GET", "POST"])
def configurar():
    """Crea el primer administrador. Deja de estar disponible cuando ya hay usuarios."""
    con = obtener_db()
    if usuarios.hay_usuarios(con):
        return redirect(url_for("auth.ingresar"))
    if request.method == "POST":
        try:
            usuario_id = usuarios.crear_primer_administrador(
                con,
                request.form.get("nombre"),
                request.form.get("contrasena"),
                request.form.get("repetida"),
            )
        except ErrorDeDatos as error:
            flash(str(error), "error")
        else:
            iniciar_sesion(usuarios.obtener(con, usuario_id))
            flash("Listo, tu cuenta de administrador está creada.", "exito")
            return redirect(url_for("panel.inicio"))
    return render_template("auth/configurar.html")


@bp.route("/ingresar", methods=["GET", "POST"])
def ingresar():
    con = obtener_db()
    if not usuarios.hay_usuarios(con):
        return redirect(url_for("auth.configurar"))
    if g.usuario:
        return redirect(url_for("panel.inicio"))
    if request.method == "POST":
        try:
            usuario = usuarios.autenticar(
                con, request.form.get("nombre"), request.form.get("contrasena")
            )
        except ErrorDeDatos as error:
            flash(str(error), "error")
        else:
            iniciar_sesion(usuario)
            return redirect(destino_seguro(request.args.get("siguiente")))
    return render_template("auth/ingresar.html")


@bp.post("/salir")
def salir():
    session.clear()
    return redirect(url_for("auth.ingresar"))


@bp.route("/mi-cuenta", methods=["GET", "POST"])
def mi_cuenta():
    if request.method == "POST":
        con = obtener_db()
        try:
            usuarios.cambiar_contrasena_propia(
                con,
                g.usuario["id"],
                request.form.get("actual"),
                request.form.get("contrasena"),
                request.form.get("repetida"),
            )
        except ErrorDeDatos as error:
            flash(str(error), "error")
        else:
            iniciar_sesion(usuarios.obtener(con, g.usuario["id"]))
            flash("Contraseña actualizada.", "exito")
            return redirect(url_for("auth.mi_cuenta"))
    return render_template("auth/mi_cuenta.html")
