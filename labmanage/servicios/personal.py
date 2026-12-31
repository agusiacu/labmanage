"""Datos del personal del laboratorio."""

import re
from datetime import date

from .. import tiempo
from ..db import transaccion
from ..validacion import ErrorDeDatos, clave, fecha, sin_acentos, texto

ESTADOS_CIVILES = ("Soltero/a", "Casado/a", "Unión convivencial", "Divorciado/a", "Viudo/a")
EDAD_MINIMA, EDAD_MAXIMA = 16, 100

_COLUMNAS_PUBLICAS = "nombre || ' ' || telefono || ' ' || correo"
_COLUMNAS_PRIVADAS = "direccion || ' ' || obra_social || ' ' || estado_civil"


def edad(nacimiento: date) -> int:
    hoy = tiempo.hoy()
    return hoy.year - nacimiento.year - ((hoy.month, hoy.day) < (nacimiento.month, nacimiento.day))


def _con_edad(fila) -> dict:
    persona = dict(fila)
    nacimiento = persona["fecha_nacimiento"]
    persona["edad"] = edad(date.fromisoformat(nacimiento)) if nacimiento else None
    return persona


def listar(con, busqueda="", *, ver_privados=False) -> list[dict]:
    """La búsqueda solo revisa los datos que quien consulta tiene permitido ver."""
    columnas = _COLUMNAS_PUBLICAS
    if ver_privados:
        columnas += f" || ' ' || {_COLUMNAS_PRIVADAS}"
    filas = con.execute(
        f"""SELECT * FROM personal WHERE instr(sin_acentos({columnas}), ?) > 0 OR ? = ''
            ORDER BY sin_acentos(nombre)""",
        [sin_acentos(busqueda.strip())] * 2,
    )
    return [_con_edad(fila) for fila in filas]


def obtener(con, persona_id: int) -> dict | None:
    fila = con.execute("SELECT * FROM personal WHERE id = ?", (persona_id,)).fetchone()
    return _con_edad(fila) if fila else None


def _validar(datos: dict) -> dict:
    telefono = texto(datos["telefono"], "Teléfono", maximo=30)
    if not re.fullmatch(r"\+?[0-9 ()\-]+", telefono) or not 6 <= len(re.sub(r"\D", "", telefono)) <= 15:
        raise ErrorDeDatos("Ingresá un teléfono válido, de 6 a 15 números.")
    correo = texto(datos["correo"], "Correo", maximo=120)
    if not re.fullmatch(r"[^@\s]+@[^@\s.]+(\.[^@\s.]+)+", correo):
        raise ErrorDeDatos("Ingresá un correo válido.")
    estado_civil = datos["estado_civil"] or ""
    if estado_civil and estado_civil not in ESTADOS_CIVILES:
        raise ErrorDeDatos("Elegí un estado civil de la lista.")
    nacimiento = fecha(datos["fecha_nacimiento"], "Fecha de nacimiento")
    if nacimiento and not EDAD_MINIMA <= edad(nacimiento) <= EDAD_MAXIMA:
        raise ErrorDeDatos(f"La edad tiene que estar entre {EDAD_MINIMA} y {EDAD_MAXIMA} años.")
    nombre = texto(datos["nombre"], "Nombre")
    return {
        "nombre": nombre,
        "clave": clave(nombre),
        "telefono": telefono,
        "correo": correo,
        "direccion": texto(datos["direccion"], "Dirección", obligatorio=False, maximo=150),
        "obra_social": texto(datos["obra_social"], "Obra social", obligatorio=False),
        "estado_civil": estado_civil,
        "fecha_nacimiento": nacimiento and nacimiento.isoformat(),
    }


def guardar(con, persona_id: int | None, datos: dict) -> int:
    """Agrega a una persona (si persona_id es None) o actualiza sus datos."""
    valores = _validar(datos)
    with transaccion(con):
        repetida = con.execute(
            "SELECT 1 FROM personal WHERE clave = ? AND id IS NOT ?", (valores["clave"], persona_id)
        ).fetchone()
        if repetida:
            raise ErrorDeDatos("Ya existe una persona con ese nombre.")
        if persona_id is None:
            return con.execute(
                """INSERT INTO personal (nombre, clave, telefono, correo, direccion, obra_social,
                                         estado_civil, fecha_nacimiento)
                   VALUES (:nombre, :clave, :telefono, :correo, :direccion, :obra_social,
                           :estado_civil, :fecha_nacimiento)""",
                valores,
            ).lastrowid
        con.execute(
            """UPDATE personal SET nombre = :nombre, clave = :clave, telefono = :telefono,
                      correo = :correo, direccion = :direccion, obra_social = :obra_social,
                      estado_civil = :estado_civil, fecha_nacimiento = :fecha_nacimiento
               WHERE id = :id""",
            {**valores, "id": persona_id},
        )
        return persona_id


def eliminar(con, persona_id: int) -> None:
    con.execute("DELETE FROM personal WHERE id = ?", (persona_id,))
