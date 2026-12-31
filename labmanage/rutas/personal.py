from flask import Blueprint, abort, flash, g, redirect, render_template, request, url_for

from ..db import obtener_db
from ..exportar import respuesta_csv
from ..seguridad import solo_administrador
from ..servicios import personal
from ..validacion import ErrorDeDatos

bp = Blueprint("personal", __name__, url_prefix="/personal")

CAMPOS = (
    "nombre",
    "telefono",
    "correo",
    "direccion",
    "obra_social",
    "estado_civil",
    "fecha_nacimiento",
)


def _persona_o_404(persona_id: int) -> dict:
    return personal.obtener(obtener_db(), persona_id) or abort(404)


@bp.get("/")
def listar():
    """Todos ven nombre y contacto; los datos personales son solo para administradores."""
    busqueda = request.args.get("busqueda", "")
    es_admin = g.usuario["rol"] == "administrador"
    return render_template(
        "personal/lista.html",
        personas=personal.listar(obtener_db(), busqueda, ver_privados=es_admin),
        busqueda=busqueda,
    )


@bp.get("/exportar.csv")
@solo_administrador
def exportar():
    personas = personal.listar(
        obtener_db(), request.args.get("busqueda", ""), ver_privados=True
    )
    encabezados = (
        "Nombre",
        "Teléfono",
        "Correo",
        "Dirección",
        "Obra social",
        "Estado civil",
        "Fecha de nacimiento",
    )
    return respuesta_csv("personal", encabezados, ([p[c] for c in CAMPOS] for p in personas))


@bp.get("/<int:persona_id>")
@solo_administrador
def ver(persona_id):
    return render_template("personal/ver.html", persona=_persona_o_404(persona_id))


def _editar(persona_id: int | None, datos: dict):
    if request.method == "POST":
        datos = {campo: request.form.get(campo, "") for campo in CAMPOS}
        try:
            persona_id = personal.guardar(obtener_db(), persona_id, datos)
        except ErrorDeDatos as error:
            flash(str(error), "error")
        else:
            flash("Datos guardados.", "exito")
            return redirect(url_for("personal.ver", persona_id=persona_id))
    return render_template(
        "personal/formulario.html",
        persona_id=persona_id,
        datos=datos,
        estados_civiles=personal.ESTADOS_CIVILES,
    )


@bp.route("/nuevo", methods=["GET", "POST"])
@solo_administrador
def nuevo():
    return _editar(None, dict.fromkeys(CAMPOS, ""))


@bp.route("/<int:persona_id>/editar", methods=["GET", "POST"])
@solo_administrador
def editar(persona_id):
    return _editar(persona_id, _persona_o_404(persona_id))


@bp.post("/<int:persona_id>/eliminar")
@solo_administrador
def eliminar(persona_id):
    persona = _persona_o_404(persona_id)
    personal.eliminar(obtener_db(), persona_id)
    flash(f"Se eliminaron los datos de {persona['nombre']}.", "exito")
    return redirect(url_for("personal.listar"))
