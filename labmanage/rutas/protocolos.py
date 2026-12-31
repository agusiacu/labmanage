from flask import Blueprint, abort, flash, g, redirect, render_template, request, url_for

from ..db import obtener_db
from ..seguridad import solo_administrador
from ..servicios import inventario, protocolos
from ..validacion import ErrorDeDatos

bp = Blueprint("protocolos", __name__, url_prefix="/protocolos")

FILAS_LIBRES = 3


def _protocolo_o_404(protocolo_id: int) -> dict:
    return protocolos.obtener(obtener_db(), protocolo_id) or abort(404)


@bp.get("/")
def listar():
    es_admin = g.usuario["rol"] == "administrador"
    return render_template(
        "protocolos/lista.html",
        protocolos=protocolos.listar(obtener_db(), incluir_inactivos=es_admin),
    )


@bp.get("/<int:protocolo_id>")
def ver(protocolo_id):
    return render_template(
        "protocolos/ver.html",
        protocolo=_protocolo_o_404(protocolo_id),
        insumos=inventario.listar(obtener_db(), protocolo_id=protocolo_id),
    )


def _editar(protocolo_id: int | None, datos: dict):
    if request.method == "POST":
        columnas = [request.form.getlist(c) for c in ("etapa", "minima", "maxima")]
        filas = list(zip(*columnas))
        datos = {
            "nombre": request.form.get("nombre", ""),
            "descripcion": request.form.get("descripcion", ""),
            "pasos": request.form.get("pasos", ""),
            "temperaturas": filas,
        }
        try:
            protocolo_id = protocolos.guardar(obtener_db(), protocolo_id, **datos)
        except ErrorDeDatos as error:
            flash(str(error), "error")
        else:
            flash("Protocolo guardado.", "exito")
            return redirect(url_for("protocolos.ver", protocolo_id=protocolo_id))
        datos["temperaturas"] = [fila for fila in filas if any(fila)]
    datos["temperaturas"] += [("", "", "")] * FILAS_LIBRES
    return render_template("protocolos/formulario.html", protocolo_id=protocolo_id, datos=datos)


@bp.route("/nuevo", methods=["GET", "POST"])
@solo_administrador
def nuevo():
    return _editar(None, {"nombre": "", "descripcion": "", "pasos": "", "temperaturas": []})


@bp.route("/<int:protocolo_id>/editar", methods=["GET", "POST"])
@solo_administrador
def editar(protocolo_id):
    protocolo = _protocolo_o_404(protocolo_id)
    return _editar(
        protocolo_id,
        {
            "nombre": protocolo["nombre"],
            "descripcion": protocolo["descripcion"],
            "pasos": "\n".join(protocolo["pasos"]),
            "temperaturas": [
                (t["etapa"], f"{t['minima']:g}", f"{t['maxima']:g}")
                for t in protocolo["temperaturas"]
            ],
        },
    )


@bp.post("/<int:protocolo_id>/estado")
@solo_administrador
def estado(protocolo_id):
    protocolo = _protocolo_o_404(protocolo_id)
    activo = request.form.get("activo") == "1"
    protocolos.cambiar_estado(obtener_db(), protocolo_id, activo)
    flash(f"{protocolo['nombre']} {'se reactivó' if activo else 'se dio de baja'}.", "exito")
    return redirect(url_for("protocolos.listar"))


@bp.route("/<int:protocolo_id>/reponer", methods=["GET", "POST"])
def reponer(protocolo_id):
    protocolo = _protocolo_o_404(protocolo_id)
    if not protocolo["activo"]:
        abort(404)
    con = obtener_db()
    insumos = inventario.listar(con, protocolo_id=protocolo_id)
    if request.method == "POST":
        lineas = [
            (
                insumo["id"],
                request.form.get(f"cantidad_{insumo['id']}", ""),
                request.form.get(f"vencimiento_{insumo['id']}", ""),
            )
            for insumo in insumos
            if not insumo["vencido"]
        ]
        try:
            repuestos = inventario.reponer_protocolo(con, g.usuario["id"], protocolo_id, lineas)
        except ErrorDeDatos as error:
            flash(str(error), "error")
        else:
            flash(f"Stock repuesto en {repuestos} insumo(s).", "exito")
            return redirect(url_for("protocolos.ver", protocolo_id=protocolo_id))
    return render_template("protocolos/reponer.html", protocolo=protocolo, insumos=insumos)
