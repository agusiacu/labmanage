from flask import Blueprint, flash, render_template, request

from ..db import obtener_db
from ..exportar import respuesta_csv
from ..servicios import historial, protocolos, usuarios
from ..validacion import ErrorDeDatos, fecha

bp = Blueprint("movimientos", __name__, url_prefix="/movimientos")


def leer_filtros() -> historial.Filtros:
    filtros = historial.Filtros(
        tipo=request.args.get("tipo", ""),
        protocolo_id=request.args.get("protocolo_id", type=int),
        usuario_id=request.args.get("usuario_id", type=int),
        insumo_id=request.args.get("insumo_id", type=int),
        busqueda=request.args.get("busqueda", ""),
    )
    try:
        filtros.desde = fecha(request.args.get("desde"), "Desde")
        filtros.hasta = fecha(request.args.get("hasta"), "Hasta")
    except ErrorDeDatos as error:
        flash(str(error), "error")
    return filtros


@bp.get("/")
def listar():
    con = obtener_db()
    filtros = leer_filtros()
    total = historial.contar(con, filtros)
    paginas = max(1, -(-total // historial.POR_PAGINA))
    pagina = min(max(request.args.get("pagina", 1, type=int), 1), paginas)
    elegidos = {c: v for c, v in request.args.items() if v and c != "pagina"}
    return render_template(
        "movimientos/lista.html",
        movimientos=historial.listar(con, filtros, pagina=pagina),
        filtros=filtros,
        elegidos=elegidos,
        total=total,
        pagina=pagina,
        paginas=paginas,
        tipos=historial.TIPOS,
        protocolos=protocolos.listar(con, incluir_inactivos=True),
        usuarios=usuarios.listar(con),
    )


@bp.get("/exportar.csv")
def exportar():
    movimientos = historial.listar(obtener_db(), leer_filtros(), por_pagina=None)
    return respuesta_csv(
        "movimientos",
        (
            "Fecha",
            "Tipo",
            "Insumo",
            "Protocolo",
            "Cantidad",
            "Variación",
            "Stock final",
            "Unidad",
            "Usuario",
            "Nota",
        ),
        (
            (
                m["fecha"],
                historial.TIPOS[m["tipo"]],
                m["insumo"],
                m["protocolo"],
                m["cantidad"],
                m["variacion"],
                m["stock_resultante"],
                m["unidad"],
                m["usuario"] or "Sistema",
                m["nota"],
            )
            for m in movimientos
        ),
    )
