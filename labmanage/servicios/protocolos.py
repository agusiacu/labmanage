"""Protocolos de trabajo: datos, pasos y temperaturas."""

from ..db import transaccion
from ..validacion import ErrorDeDatos, clave, decimal, texto

PASOS_MAXIMOS = 50


def listar(con, *, incluir_inactivos=False):
    return con.execute(
        """SELECT p.*, (SELECT COUNT(*) FROM insumos i
                        WHERE i.protocolo_id = p.id AND i.activo = 1) AS insumos
           FROM protocolos p WHERE p.activo = 1 OR ? ORDER BY p.activo DESC, p.id""",
        (incluir_inactivos,),
    ).fetchall()


def obtener(con, protocolo_id: int) -> dict | None:
    fila = con.execute("SELECT * FROM protocolos WHERE id = ?", (protocolo_id,)).fetchone()
    if fila is None:
        return None
    pasos = con.execute(
        "SELECT texto FROM protocolo_pasos WHERE protocolo_id = ? ORDER BY orden", (protocolo_id,)
    )
    temperaturas = con.execute(
        """SELECT etapa, minima, maxima FROM protocolo_temperaturas
           WHERE protocolo_id = ? ORDER BY orden""",
        (protocolo_id,),
    )
    return {
        **fila,
        "pasos": [paso["texto"] for paso in pasos],
        "temperaturas": [dict(t) for t in temperaturas],
    }


def _leer_temperaturas(filas) -> list[tuple[str, float, float]]:
    """Cada fila es (etapa, mínima, máxima). Se ignoran las filas vacías."""
    leidas = []
    for etapa, minima, maxima in filas:
        if not (etapa.strip() or minima.strip() or maxima.strip()):
            continue
        etapa = texto(etapa, "Etapa")
        minima = decimal(minima, f"Mínima de {etapa}", minimo=-273, maximo=1000)
        # Con una sola temperatura, la etapa se realiza a ese valor fijo.
        if maxima.strip():
            maxima = decimal(maxima, f"Máxima de {etapa}", minimo=-273, maximo=1000)
        else:
            maxima = minima
        if minima > maxima:
            raise ErrorDeDatos(f"En «{etapa}» la mínima no puede superar a la máxima.")
        leidas.append((etapa, minima, maxima))
    return leidas


def guardar(con, protocolo_id: int | None, *, nombre, descripcion, pasos: str, temperaturas) -> int:
    """Crea el protocolo (si protocolo_id es None) o reemplaza sus datos."""
    nombre = texto(nombre, "Nombre", maximo=80)
    descripcion = texto(descripcion, "Descripción", obligatorio=False, maximo=300)
    pasos = [
        texto(linea, "Paso", maximo=300) for linea in (pasos or "").splitlines() if linea.strip()
    ]
    if len(pasos) > PASOS_MAXIMOS:
        raise ErrorDeDatos(f"Un protocolo admite hasta {PASOS_MAXIMOS} pasos.")
    temperaturas = _leer_temperaturas(temperaturas)

    with transaccion(con):
        repetido = con.execute(
            "SELECT activo FROM protocolos WHERE clave = ? AND id IS NOT ?",
            (clave(nombre), protocolo_id),
        ).fetchone()
        if repetido:
            raise ErrorDeDatos(
                "Ya existe un protocolo con ese nombre."
                if repetido["activo"]
                else "Ya existe un protocolo dado de baja con ese nombre. Podés reactivarlo."
            )
        if protocolo_id is None:
            protocolo_id = con.execute(
                "INSERT INTO protocolos (nombre, clave, descripcion) VALUES (?, ?, ?)",
                (nombre, clave(nombre), descripcion),
            ).lastrowid
        else:
            con.execute(
                "UPDATE protocolos SET nombre = ?, clave = ?, descripcion = ? WHERE id = ?",
                (nombre, clave(nombre), descripcion, protocolo_id),
            )
        con.execute("DELETE FROM protocolo_pasos WHERE protocolo_id = ?", (protocolo_id,))
        con.execute("DELETE FROM protocolo_temperaturas WHERE protocolo_id = ?", (protocolo_id,))
        con.executemany(
            "INSERT INTO protocolo_pasos VALUES (?, ?, ?)",
            [(protocolo_id, n, paso) for n, paso in enumerate(pasos, start=1)],
        )
        con.executemany(
            "INSERT INTO protocolo_temperaturas VALUES (?, ?, ?, ?, ?)",
            [(protocolo_id, n, *t) for n, t in enumerate(temperaturas, start=1)],
        )
    return protocolo_id


def cambiar_estado(con, protocolo_id: int, activo: bool) -> None:
    con.execute("UPDATE protocolos SET activo = ? WHERE id = ?", (int(activo), protocolo_id))
