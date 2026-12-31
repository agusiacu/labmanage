from flask import Blueprint, render_template

from ..db import obtener_db
from ..servicios import historial

bp = Blueprint("estadisticas", __name__, url_prefix="/estadisticas")


@bp.get("/")
def ver():
    con = obtener_db()
    por_protocolo = historial.uso_por_protocolo(con)
    return render_template(
        "estadisticas/ver.html",
        por_protocolo=por_protocolo,
        total=sum(fila["usado"] for fila in por_protocolo),
        lideres=historial.mas_usados(por_protocolo),
        por_insumo=historial.uso_por_insumo(con),
        por_mes=historial.uso_por_mes(con),
    )
