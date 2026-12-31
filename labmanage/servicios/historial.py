"""Consulta de movimientos y estadísticas de consumo."""

from dataclasses import dataclass
from datetime import date

from .. import tiempo
from ..validacion import sin_acentos

TIPOS = {
    "inicial": "Stock inicial",
    "uso_previo": "Consumo previo",
    "ingreso": "Ingreso",
    "uso": "Uso",
    "ajuste": "Corrección",
    "descarte": "Descarte",
}
POR_PAGINA = 50
MESES = ("ene", "feb", "mar", "abr", "may", "jun", "jul", "ago", "sep", "oct", "nov", "dic")

_ORIGEN = """FROM movimientos m
             JOIN insumos i ON i.id = m.insumo_id
             JOIN protocolos p ON p.id = i.protocolo_id
             LEFT JOIN usuarios u ON u.id = m.usuario_id"""


@dataclass
class Filtros:
    desde: date | None = None
    hasta: date | None = None
    tipo: str = ""
    protocolo_id: int | None = None
    usuario_id: int | None = None
    insumo_id: int | None = None
    busqueda: str = ""

    def condicion(self) -> tuple[str, list]:
        partes = ["1 = 1"]
        valores: list = []
        for sql, valor in (
            ("m.fecha >= ?", self.desde and self.desde.isoformat()),
            # Se compara solo el día para incluir los movimientos de la fecha final.
            ("substr(m.fecha, 1, 10) <= ?", self.hasta and self.hasta.isoformat()),
            ("m.tipo = ?", self.tipo),
            ("i.protocolo_id = ?", self.protocolo_id),
            ("m.usuario_id = ?", self.usuario_id),
            ("m.insumo_id = ?", self.insumo_id),
            (
                "instr(sin_acentos(i.nombre || ' ' || m.nota), ?) > 0",
                sin_acentos(self.busqueda.strip()),
            ),
        ):
            if valor:
                partes.append(sql)
                valores.append(valor)
        return " AND ".join(partes), valores


def contar(con, filtros: Filtros) -> int:
    condicion, valores = filtros.condicion()
    return con.execute(f"SELECT COUNT(*) {_ORIGEN} WHERE {condicion}", valores).fetchone()[0]


def listar(con, filtros: Filtros, *, pagina=1, por_pagina: int | None = POR_PAGINA):
    """Movimientos del más nuevo al más viejo. Con por_pagina=None devuelve todos."""
    condicion, valores = filtros.condicion()
    limite = -1 if por_pagina is None else por_pagina
    salto = 0 if por_pagina is None else (pagina - 1) * por_pagina
    return con.execute(
        f"""SELECT m.*, i.nombre AS insumo, i.unidad, p.nombre AS protocolo, u.nombre AS usuario
            {_ORIGEN} WHERE {condicion} ORDER BY m.id DESC LIMIT ? OFFSET ?""",
        [*valores, limite, salto],
    ).fetchall()


def _con_porcentaje(filas) -> list[dict]:
    """Agrega la parte del total (parte) y el largo relativo al mayor (largo)."""
    filas = [dict(fila) for fila in filas]
    total = sum(fila["usado"] for fila in filas)
    mayor = max((fila["usado"] for fila in filas), default=0)
    for fila in filas:
        fila["parte"] = 100 * fila["usado"] / total if total else 0
        fila["largo"] = 100 * fila["usado"] / mayor if mayor else 0
    return filas


def uso_por_protocolo(con) -> list[dict]:
    return _con_porcentaje(
        con.execute(
            """SELECT p.id, p.nombre, COALESCE(SUM(m.cantidad), 0) AS usado
               FROM protocolos p
               LEFT JOIN insumos i ON i.protocolo_id = p.id
               LEFT JOIN movimientos m
                    ON m.insumo_id = i.id AND m.tipo IN ('uso', 'uso_previo')
               GROUP BY p.id HAVING p.activo = 1 OR usado > 0
               ORDER BY usado DESC, p.id"""
        )
    )


def uso_por_insumo(con) -> list[dict]:
    return _con_porcentaje(
        con.execute(
            """SELECT i.id, i.nombre, i.unidad, p.nombre AS protocolo, SUM(m.cantidad) AS usado
               FROM movimientos m
               JOIN insumos i ON i.id = m.insumo_id
               JOIN protocolos p ON p.id = i.protocolo_id
               WHERE m.tipo IN ('uso', 'uso_previo')
               GROUP BY i.id ORDER BY usado DESC, i.nombre"""
        )
    )


def uso_por_mes(con, meses=12) -> list[dict]:
    """Consumo de los últimos meses. No incluye el consumo previo, que no tiene fecha real."""
    usados = {
        fila["mes"]: fila["usado"]
        for fila in con.execute(
            """SELECT substr(fecha, 1, 7) AS mes, SUM(cantidad) AS usado
               FROM movimientos WHERE tipo = 'uso' GROUP BY mes"""
        )
    }
    hoy = tiempo.hoy()
    filas = []
    for atras in range(meses - 1, -1, -1):
        anio, mes = divmod(hoy.year * 12 + hoy.month - 1 - atras, 12)
        usado = usados.get(f"{anio}-{mes + 1:02d}", 0)
        filas.append({"nombre": f"{MESES[mes]} {anio % 100:02d}", "usado": usado})
    return _con_porcentaje(filas)


def mas_usados(filas: list[dict]) -> list[str]:
    """Nombres que comparten el mayor consumo; más de uno si hay empate."""
    mayor = max((fila["usado"] for fila in filas), default=0)
    return [fila["nombre"] for fila in filas if fila["usado"] == mayor and mayor > 0]
