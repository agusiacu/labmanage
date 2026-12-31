from flask import Blueprint, render_template

from ..db import obtener_db
from ..servicios import historial, inventario

bp = Blueprint("panel", __name__)


@bp.get("/")
def inicio():
    con = obtener_db()
    insumos = inventario.listar(con)
    return render_template(
        "panel.html",
        total=len(insumos),
        cantidades={e: sum(i[e] for i in insumos) for e in inventario.ESTADOS},
        # Primero lo vencido, después lo que está por vencer y por último el stock bajo.
        alertas=sorted(
            (i for i in insumos if i["vencido"] or i["por_vencer"] or i["stock_bajo"]),
            key=lambda i: (not i["vencido"], not i["por_vencer"], i["cantidad"]),
        ),
        por_protocolo=historial.uso_por_protocolo(con),
        movimientos=historial.listar(con, historial.Filtros(), por_pagina=6),
        tipos=historial.TIPOS,
    )
