from flask import Blueprint, abort, flash, redirect, render_template, request, url_for

from ..db import obtener_db
from ..seguridad import solo_administrador
from ..servicios import usuarios
from ..validacion import ErrorDeDatos

bp = Blueprint("usuarios", __name__, url_prefix="/usuarios")


def _usuario_o_404(usuario_id: int):
    return usuarios.obtener(obtener_db(), usuario_id) or abort(404)


@bp.get("/")
@solo_administrador
def listar():
    return render_template(
        "usuarios/lista.html", usuarios=usuarios.listar(obtener_db()), roles=usuarios.ROLES
    )


@bp.route("/nuevo", methods=["GET", "POST"])
@solo_administrador
def nuevo():
    if request.method == "POST":
        try:
            usuarios.crear(
                obtener_db(),
                request.form.get("nombre"),
                request.form.get("contrasena"),
                request.form.get("repetida"),
                request.form.get("rol"),
            )
        except ErrorDeDatos as error:
            flash(str(error), "error")
        else:
            flash("Usuario creado.", "exito")
            return redirect(url_for("usuarios.listar"))
    return render_template("usuarios/nuevo.html", roles=usuarios.ROLES)


@bp.route("/<int:usuario_id>", methods=["GET", "POST"])
@solo_administrador
def editar(usuario_id):
    usuario = _usuario_o_404(usuario_id)
    if request.method == "POST":
        try:
            usuarios.actualizar(
                obtener_db(),
                usuario_id,
                rol=request.form.get("rol"),
                activo=request.form.get("activo") == "1",
            )
        except ErrorDeDatos as error:
            flash(str(error), "error")
        else:
            flash("Usuario actualizado.", "exito")
            return redirect(url_for("usuarios.listar"))
    return render_template("usuarios/editar.html", usuario=usuario, roles=usuarios.ROLES)


@bp.post("/<int:usuario_id>/contrasena")
@solo_administrador
def restablecer(usuario_id):
    usuario = _usuario_o_404(usuario_id)
    try:
        usuarios.cambiar_contrasena(
            obtener_db(), usuario_id, request.form.get("contrasena"), request.form.get("repetida")
        )
    except ErrorDeDatos as error:
        flash(str(error), "error")
        return redirect(url_for("usuarios.editar", usuario_id=usuario_id))
    flash(f"Contraseña de {usuario['nombre']} actualizada.", "exito")
    return redirect(url_for("usuarios.listar"))
