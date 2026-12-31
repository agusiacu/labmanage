"""Insumos y movimientos de stock.

Toda modificación de stock pasa por _mover(), que actualiza la cantidad y deja el
movimiento registrado en la misma transacción.
"""

from datetime import date

from .. import tiempo
from ..db import transaccion
from ..validacion import CANTIDAD_MAXIMA, ErrorDeDatos, clave, entero, fecha, sin_acentos, texto

DIAS_DE_AVISO = 30
ESTADOS = {
    "vencido": "Vencidos",
    "por_vencer": f"Vencen en {DIAS_DE_AVISO} días",
    "stock_bajo": "Stock bajo",
}

_CONSULTA = """SELECT i.*, p.nombre AS protocolo, p.activo AS protocolo_activo
               FROM insumos i JOIN protocolos p ON p.id = i.protocolo_id"""


def _con_estado(fila) -> dict:
    """Agrega las alertas que se derivan de la cantidad y del vencimiento."""
    insumo = dict(fila)
    dias = None
    if insumo["vencimiento"]:
        dias = (date.fromisoformat(insumo["vencimiento"]) - tiempo.hoy()).days
    hay_stock = insumo["cantidad"] > 0
    insumo["dias"] = dias
    insumo["vencido"] = hay_stock and dias is not None and dias < 0
    insumo["por_vencer"] = hay_stock and dias is not None and 0 <= dias <= DIAS_DE_AVISO
    insumo["stock_bajo"] = insumo["cantidad"] <= insumo["stock_minimo"]
    insumo["disponible"] = bool(
        insumo["activo"] and insumo["protocolo_activo"] and hay_stock and not insumo["vencido"]
    )
    return insumo


def listar(con, *, protocolo_id=None, busqueda="", estado="", bajas=False) -> list[dict]:
    """Insumos activos o, con bajas=True, los que fueron dados de baja."""
    condiciones = ["i.activo = ?", "p.activo = 1"]
    valores: list = [0 if bajas else 1]
    if protocolo_id:
        condiciones.append("i.protocolo_id = ?")
        valores.append(protocolo_id)
    if busqueda.strip():
        condiciones.append("instr(sin_acentos(i.nombre), ?) > 0")
        valores.append(sin_acentos(busqueda.strip()))
    filas = con.execute(
        f"{_CONSULTA} WHERE {' AND '.join(condiciones)} ORDER BY p.id, i.id", valores
    )
    insumos = [_con_estado(fila) for fila in filas]
    if estado in ESTADOS:
        insumos = [insumo for insumo in insumos if insumo[estado]]
    return insumos


def obtener(con, insumo_id: int) -> dict | None:
    fila = con.execute(f"{_CONSULTA} WHERE i.id = ?", (insumo_id,)).fetchone()
    return _con_estado(fila) if fila else None


def por_vencimiento(con) -> list[dict]:
    """Agrupa los insumos con stock por fecha y marca las comunes a todos los protocolos."""
    grupos: dict[str, list[dict]] = {}
    protocolos = set()
    for insumo in listar(con):
        protocolos.add(insumo["protocolo_id"])
        if insumo["vencimiento"] and insumo["cantidad"] > 0:
            grupos.setdefault(insumo["vencimiento"], []).append(insumo)
    return [
        {
            "fecha": vencimiento,
            "dias": insumos[0]["dias"],
            "insumos": insumos,
            "en_todos": len(protocolos) > 1
            and {insumo["protocolo_id"] for insumo in insumos} == protocolos,
        }
        for vencimiento, insumos in sorted(grupos.items())
    ]


# --- Alta, edición y baja ---------------------------------------------------------


def _verificar_nombre(con, protocolo_id: int, nombre: str, insumo_id: int | None) -> None:
    repetido = con.execute(
        "SELECT activo FROM insumos WHERE protocolo_id = ? AND clave = ? AND id IS NOT ?",
        (protocolo_id, clave(nombre), insumo_id),
    ).fetchone()
    if repetido:
        raise ErrorDeDatos(
            "Ese protocolo ya tiene un insumo con ese nombre."
            if repetido["activo"]
            else "Ese protocolo tiene un insumo dado de baja con ese nombre. Podés reactivarlo."
        )


def crear(
    con, usuario_id, *, protocolo_id, nombre, unidad, cantidad, stock_minimo, vencimiento
) -> int:
    nombre = texto(nombre, "Nombre", maximo=80)
    unidad = texto(unidad, "Unidad", maximo=30)
    cantidad = entero(cantidad, "Stock inicial")
    stock_minimo = entero(stock_minimo, "Stock mínimo")
    vencimiento = _vencimiento_vigente(vencimiento)
    with transaccion(con):
        protocolo = con.execute(
            "SELECT id FROM protocolos WHERE id = ? AND activo = 1", (protocolo_id,)
        ).fetchone()
        if protocolo is None:
            raise ErrorDeDatos("Elegí un protocolo.")
        _verificar_nombre(con, protocolo["id"], nombre, None)
        insumo_id = con.execute(
            """INSERT INTO insumos (protocolo_id, nombre, clave, unidad, stock_minimo, vencimiento)
               VALUES (?, ?, ?, ?, ?, ?)""",
            (
                protocolo["id"],
                nombre,
                clave(nombre),
                unidad,
                stock_minimo,
                vencimiento and vencimiento.isoformat(),
            ),
        ).lastrowid
        _mover(con, obtener(con, insumo_id), "inicial", cantidad, usuario_id, "Alta del insumo")
    return insumo_id


def editar(con, usuario_id, insumo_id, *, nombre, unidad, stock_minimo, vencimiento) -> None:
    """Edita los datos. El stock solo cambia mediante movimientos."""
    nombre = texto(nombre, "Nombre", maximo=80)
    unidad = texto(unidad, "Unidad", maximo=30)
    stock_minimo = entero(stock_minimo, "Stock mínimo")
    vencimiento = fecha(vencimiento, "Vencimiento")
    vencimiento = vencimiento and vencimiento.isoformat()
    with transaccion(con):
        insumo = obtener(con, insumo_id)
        _verificar_nombre(con, insumo["protocolo_id"], nombre, insumo_id)
        con.execute(
            """UPDATE insumos SET nombre = ?, clave = ?, unidad = ?, stock_minimo = ?,
               vencimiento = ? WHERE id = ?""",
            (nombre, clave(nombre), unidad, stock_minimo, vencimiento, insumo_id),
        )
        if vencimiento != insumo["vencimiento"]:
            # Corregir un vencimiento puede habilitar un insumo: tiene que quedar registrado.
            antes, despues = insumo["vencimiento"] or "sin fecha", vencimiento or "sin fecha"
            nota = f"Vencimiento corregido: {antes} → {despues}"
            _mover(con, insumo, "ajuste", 0, usuario_id, nota)


def cambiar_estado(con, insumo_id: int, activo: bool) -> None:
    con.execute("UPDATE insumos SET activo = ? WHERE id = ?", (int(activo), insumo_id))


# --- Movimientos de stock ---------------------------------------------------------


def _vencimiento_vigente(valor) -> date | None:
    vencimiento = fecha(valor, "Vencimiento")
    if vencimiento and vencimiento < tiempo.hoy():
        raise ErrorDeDatos("Esa fecha de vencimiento ya pasó.")
    return vencimiento


def _mover(con, insumo: dict, tipo: str, variacion: int, usuario_id, nota: str) -> None:
    resultante = insumo["cantidad"] + variacion
    if resultante > CANTIDAD_MAXIMA:
        raise ErrorDeDatos(f"El stock no puede superar {CANTIDAD_MAXIMA} {insumo['unidad']}.")
    con.execute("UPDATE insumos SET cantidad = ? WHERE id = ?", (resultante, insumo["id"]))
    con.execute(
        """INSERT INTO movimientos
           (insumo_id, usuario_id, tipo, cantidad, variacion, stock_resultante, fecha, nota)
           VALUES (?, ?, ?, ?, ?, ?, ?, ?)""",
        (
            insumo["id"],
            usuario_id,
            tipo,
            abs(variacion),
            variacion,
            resultante,
            tiempo.ahora().isoformat(sep=" "),
            nota,
        ),
    )


def _obtener_activo(con, insumo_id: int) -> dict:
    insumo = obtener(con, insumo_id)
    if insumo is None or not (insumo["activo"] and insumo["protocolo_activo"]):
        raise ErrorDeDatos("El insumo no está disponible.")
    return insumo


def registrar_uso(con, usuario_id, insumo_id: int, *, cantidad, nota="") -> dict:
    cantidad = entero(cantidad, "Cantidad", minimo=1)
    nota = texto(nota, "Nota", obligatorio=False, maximo=200)
    with transaccion(con):
        insumo = _obtener_activo(con, insumo_id)
        if insumo["vencido"]:
            raise ErrorDeDatos(f"{insumo['nombre']} está vencido y no se puede usar.")
        if cantidad > insumo["cantidad"]:
            raise ErrorDeDatos(
                f"No alcanza el stock: hay {insumo['cantidad']} {insumo['unidad']}."
            )
        _mover(con, insumo, "uso", -cantidad, usuario_id, nota)
    return obtener(con, insumo_id)


def _ingresar(con, usuario_id, insumo_id: int, cantidad: int, vencimiento, nota: str) -> None:
    insumo = _obtener_activo(con, insumo_id)
    nombre = insumo["nombre"]
    if insumo["vencido"]:
        raise ErrorDeDatos(
            f"{nombre} tiene stock vencido. Un administrador tiene que descartarlo antes de reponer."
        )
    vigente = insumo["vencimiento"]
    if insumo["cantidad"] == 0:
        if vigente and not vencimiento:
            raise ErrorDeDatos(f"Indicá el vencimiento del nuevo stock de {nombre}.")
        final = vencimiento and vencimiento.isoformat()
    else:
        # Con partidas de distinta fecha se conserva la más próxima, que es la más segura.
        fechas = [f for f in (vigente, vencimiento and vencimiento.isoformat()) if f]
        final = min(fechas, default=None)
    con.execute("UPDATE insumos SET vencimiento = ? WHERE id = ?", (final, insumo_id))
    _mover(con, insumo, "ingreso", cantidad, usuario_id, nota)


def registrar_ingreso(con, usuario_id, insumo_id, *, cantidad, vencimiento="", nota="") -> dict:
    cantidad = entero(cantidad, "Cantidad", minimo=1)
    vencimiento = _vencimiento_vigente(vencimiento)
    nota = texto(nota, "Nota", obligatorio=False, maximo=200)
    with transaccion(con):
        _ingresar(con, usuario_id, insumo_id, cantidad, vencimiento, nota)
    return obtener(con, insumo_id)


def reponer_protocolo(con, usuario_id, protocolo_id: int, lineas) -> int:
    """Ingresa stock a varios insumos de un protocolo: se aplican todos o ninguno.

    lineas: tuplas (insumo_id, cantidad, vencimiento). Se ignoran las que no tienen cantidad.
    """
    with transaccion(con):
        propios = {i["id"] for i in listar(con, protocolo_id=protocolo_id)}
        repuestos = 0
        for insumo_id, cantidad, vencimiento in lineas:
            if not cantidad.strip() or cantidad.strip() == "0":
                continue
            if insumo_id not in propios:
                raise ErrorDeDatos("El insumo no pertenece a este protocolo.")
            nombre = obtener(con, insumo_id)["nombre"]
            cantidad = entero(cantidad, f"Cantidad de {nombre}", minimo=1)
            try:
                vencimiento = _vencimiento_vigente(vencimiento)
            except ErrorDeDatos as error:
                raise ErrorDeDatos(f"{nombre}: {error}") from None
            _ingresar(con, usuario_id, insumo_id, cantidad, vencimiento, "Reposición del protocolo")
            repuestos += 1
        if not repuestos:
            raise ErrorDeDatos("Ingresá la cantidad de al menos un insumo.")
    return repuestos


def ajustar(con, usuario_id, insumo_id: int, *, cantidad_real, motivo) -> None:
    """Corrige el stock según un recuento físico."""
    cantidad_real = entero(cantidad_real, "Stock contado")
    motivo = texto(motivo, "Motivo", maximo=200)
    with transaccion(con):
        insumo = _obtener_activo(con, insumo_id)
        if cantidad_real == insumo["cantidad"]:
            raise ErrorDeDatos("El stock contado es igual al registrado.")
        _mover(con, insumo, "ajuste", cantidad_real - insumo["cantidad"], usuario_id, motivo)


def descartar(con, usuario_id, insumo_id: int, *, cantidad, motivo) -> None:
    cantidad = entero(cantidad, "Cantidad a descartar", minimo=1)
    motivo = texto(motivo, "Motivo", maximo=200)
    with transaccion(con):
        insumo = _obtener_activo(con, insumo_id)
        if cantidad > insumo["cantidad"]:
            raise ErrorDeDatos(f"Solo hay {insumo['cantidad']} {insumo['unidad']} para descartar.")
        _mover(con, insumo, "descarte", -cantidad, usuario_id, motivo)
