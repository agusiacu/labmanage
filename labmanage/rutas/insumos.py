from flask import Blueprint, abort, flash, g, redirect, render_template, request, url_for

from ..db import obtener_db
from ..exportar import respuesta_csv
from ..seguridad import solo_administrador
from ..servicios import historial, inventario, protocolos
from ..validacion import ErrorDeDatos

bp = Blueprint("insumos", __name__, url_prefix="/insumos")


def _insumo_o_404(insumo_id: int) -> dict:
    return inventario.obtener(obtener_db(), insumo_id) or abort(404)


def _formulario(*campos) -> dict:
    return {campo: request.form.get(campo, "") for campo in campos}


def _leer_filtros() -> dict:
    return {
        "busqueda": request.args.get("busqueda", ""),
        "protocolo_id": request.args.get("protocolo_id", type=int),
        "estado": request.args.get("estado", ""),
        "bajas": request.args.get("bajas") == "1" and g.usuario["rol"] == "administrador",
    }


@bp.get("/")
def listar():
    con = obtener_db()
    filtros = _leer_filtros()
    return render_template(
        "insumos/lista.html",
        insumos=inventario.listar(con, **filtros),
        protocolos=protocolos.listar(con),
        estados=inventario.ESTADOS,
        filtros=filtros,
        elegidos={campo: valor for campo, valor in request.args.items() if valor},
    )


@bp.get("/exportar.csv")
def exportar():
    return respuesta_csv(
        "insumos",
        ("Insumo", "Protocolo", "Stock", "Unidad", "Stock mínimo", "Vencimiento", "Alertas"),
        (
            (
                i["nombre"],
                i["protocolo"],
                i["cantidad"],
                i["unidad"],
                i["stock_minimo"],
                i["vencimiento"],
                ", ".join(
                    texto
                    for estado, texto in (
                        ("vencido", "Vencido"),
                        ("por_vencer", "Por vencer"),
                        ("stock_bajo", "Stock bajo"),
                    )
                    if i[estado]
                ),
            )
            for i in inventario.listar(obtener_db(), **_leer_filtros())
        ),
    )


@bp.get("/vencimientos")
def vencimientos():
    return render_template(
        "insumos/vencimientos.html", grupos=inventario.por_vencimiento(obtener_db())
    )


@bp.route("/nuevo", methods=["GET", "POST"])
@solo_administrador
def nuevo():
    con = obtener_db()
    datos = _formulario(
        "protocolo_id", "nombre", "unidad", "cantidad", "stock_minimo", "vencimiento"
    )
    if request.method == "POST":
        try:
            insumo_id = inventario.crear(con, g.usuario["id"], **datos)
        except ErrorDeDatos as error:
            flash(str(error), "error")
        else:
            flash("Insumo creado.", "exito")
            return redirect(url_for("insumos.ver", insumo_id=insumo_id))
    else:
        datos["protocolo_id"] = request.args.get("protocolo_id", "")
    return render_template(
        "insumos/formulario.html", insumo=None, datos=datos, protocolos=protocolos.listar(con)
    )


@bp.get("/<int:insumo_id>")
def ver(insumo_id):
    insumo = _insumo_o_404(insumo_id)
    filtros = historial.Filtros(insumo_id=insumo_id)
    return render_template(
        "insumos/ver.html",
        insumo=insumo,
        movimientos=historial.listar(obtener_db(), filtros, por_pagina=10),
        total=historial.contar(obtener_db(), filtros),
        tipos=historial.TIPOS,
    )


@bp.route("/<int:insumo_id>/editar", methods=["GET", "POST"])
@solo_administrador
def editar(insumo_id):
    insumo = _insumo_o_404(insumo_id)
    datos = insumo
    if request.method == "POST":
        datos = _formulario("nombre", "unidad", "stock_minimo", "vencimiento")
        try:
            inventario.editar(obtener_db(), g.usuario["id"], insumo_id, **datos)
        except ErrorDeDatos as error:
            flash(str(error), "error")
        else:
            flash("Insumo actualizado.", "exito")
            return redirect(url_for("insumos.ver", insumo_id=insumo_id))
    return render_template("insumos/formulario.html", insumo=insumo, datos=datos, protocolos=[])


@bp.post("/<int:insumo_id>/estado")
@solo_administrador
def estado(insumo_id):
    insumo = _insumo_o_404(insumo_id)
    activo = request.form.get("activo") == "1"
    inventario.cambiar_estado(obtener_db(), insumo_id, activo)
    flash(f"{insumo['nombre']} {'se reactivó' if activo else 'se dio de baja'}.", "exito")
    return redirect(url_for("insumos.ver", insumo_id=insumo_id))


def _registrar(insumo_id: int, operacion, exito: str, *campos):
    """Ejecuta un movimiento de stock y vuelve a la ficha del insumo."""
    _insumo_o_404(insumo_id)
    try:
        operacion(obtener_db(), g.usuario["id"], insumo_id, **_formulario(*campos))
    except ErrorDeDatos as error:
        flash(str(error), "error")
    else:
        insumo = _insumo_o_404(insumo_id)
        flash(f"{exito} Quedan {insumo['cantidad']} {insumo['unidad']}.", "exito")
    return redirect(url_for("insumos.ver", insumo_id=insumo_id))


@bp.post("/<int:insumo_id>/uso")
def usar(insumo_id):
    return _registrar(insumo_id, inventario.registrar_uso, "Uso registrado.", "cantidad", "nota")


@bp.post("/<int:insumo_id>/ingreso")
def ingresar(insumo_id):
    return _registrar(
        insumo_id,
        inventario.registrar_ingreso,
        "Ingreso registrado.",
        "cantidad",
        "vencimiento",
        "nota",
    )


@bp.post("/<int:insumo_id>/ajuste")
@solo_administrador
def ajustar(insumo_id):
    return _registrar(
        insumo_id, inventario.ajustar, "Stock corregido.", "cantidad_real", "motivo"
    )


@bp.post("/<int:insumo_id>/descarte")
@solo_administrador
def descartar(insumo_id):
    return _registrar(insumo_id, inventario.descartar, "Descarte registrado.", "cantidad", "motivo")
