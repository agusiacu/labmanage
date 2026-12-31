"""Cuentas, contraseñas y bloqueo por intentos fallidos."""

from datetime import datetime, timedelta

from werkzeug.security import check_password_hash, generate_password_hash

from .. import tiempo
from ..db import transaccion
from ..validacion import ErrorDeDatos, clave, texto

ROLES = {"administrador": "Administrador", "operador": "Operador"}
LARGO_MINIMO = 8
LARGO_MAXIMO = 128
INTENTOS_MAXIMOS = 5
MINUTOS_DE_BLOQUEO = 15
METODO_HASH = "scrypt"  # Lento a propósito, para dificultar los ataques por fuerza bruta.

# Se compara contra este hash cuando el usuario no existe, para que la respuesta
# tarde lo mismo y no revele qué nombres están registrados.
_HASH_FICTICIO = generate_password_hash("usuario-inexistente", METODO_HASH)


def validar_contrasena(contrasena: str, repetida: str, nombre: str) -> str:
    contrasena = contrasena or ""
    if not LARGO_MINIMO <= len(contrasena) <= LARGO_MAXIMO:
        raise ErrorDeDatos(
            f"La contraseña debe tener entre {LARGO_MINIMO} y {LARGO_MAXIMO} caracteres."
        )
    if contrasena.isdigit():
        raise ErrorDeDatos("La contraseña no puede tener solo números.")
    if contrasena.casefold() == nombre.casefold():
        raise ErrorDeDatos("La contraseña no puede ser igual al nombre de usuario.")
    if contrasena != repetida:
        raise ErrorDeDatos("Las contraseñas no coinciden.")
    return contrasena


def _hash(contrasena: str) -> str:
    return generate_password_hash(contrasena, METODO_HASH)


def _validar_rol(rol: str) -> str:
    if rol not in ROLES:
        raise ErrorDeDatos("Elegí un rol válido.")
    return rol


def hay_usuarios(con) -> bool:
    return con.execute("SELECT EXISTS (SELECT 1 FROM usuarios)").fetchone()[0] == 1


def listar(con):
    return con.execute("SELECT * FROM usuarios ORDER BY activo DESC, clave").fetchall()


def obtener(con, usuario_id):
    return con.execute("SELECT * FROM usuarios WHERE id = ?", (usuario_id,)).fetchone()


def buscar_por_nombre(con, nombre: str):
    return con.execute("SELECT * FROM usuarios WHERE clave = ?", (clave(nombre),)).fetchone()


def _insertar(con, nombre: str, contrasena_hash: str, rol: str) -> int:
    if buscar_por_nombre(con, nombre):
        raise ErrorDeDatos("Ya existe un usuario con ese nombre.")
    return con.execute(
        """INSERT INTO usuarios (nombre, clave, contrasena_hash, rol, creado_en)
           VALUES (?, ?, ?, ?, ?)""",
        (nombre, clave(nombre), contrasena_hash, rol, tiempo.ahora().isoformat(sep=" ")),
    ).lastrowid


def crear(con, nombre: str, contrasena: str, repetida: str, rol: str) -> int:
    nombre = texto(nombre, "Usuario", maximo=40)
    contrasena_hash = _hash(validar_contrasena(contrasena, repetida, nombre))
    rol = _validar_rol(rol)
    with transaccion(con):
        return _insertar(con, nombre, contrasena_hash, rol)


def crear_primer_administrador(con, nombre: str, contrasena: str, repetida: str) -> int:
    nombre = texto(nombre, "Usuario", maximo=40)
    contrasena_hash = _hash(validar_contrasena(contrasena, repetida, nombre))
    with transaccion(con):
        if hay_usuarios(con):
            raise ErrorDeDatos("La configuración inicial ya se completó.")
        return _insertar(con, nombre, contrasena_hash, "administrador")


def autenticar(con, nombre: str, contrasena: str):
    """Devuelve el usuario si los datos son correctos; si no, lanza ErrorDeDatos."""
    error = ErrorDeDatos("Usuario o contraseña incorrectos.")
    contrasena = (contrasena or "")[: LARGO_MAXIMO + 1]
    usuario = buscar_por_nombre(con, nombre or "")
    if usuario is None:
        check_password_hash(_HASH_FICTICIO, contrasena)
        raise error

    ahora = tiempo.ahora()
    if usuario["bloqueado_hasta"] and ahora < datetime.fromisoformat(usuario["bloqueado_hasta"]):
        raise ErrorDeDatos(
            f"Demasiados intentos fallidos. Esperá {MINUTOS_DE_BLOQUEO} minutos y volvé a probar."
        )

    if not check_password_hash(usuario["contrasena_hash"], contrasena):
        _registrar_fallo(con, usuario["id"], ahora)
        raise error
    if not usuario["activo"]:
        raise error

    con.execute(
        "UPDATE usuarios SET intentos_fallidos = 0, bloqueado_hasta = NULL WHERE id = ?",
        (usuario["id"],),
    )
    return usuario


def _registrar_fallo(con, usuario_id: int, ahora: datetime) -> None:
    with transaccion(con):
        intentos = obtener(con, usuario_id)["intentos_fallidos"] + 1
        bloqueo = None
        if intentos >= INTENTOS_MAXIMOS:
            bloqueo = (ahora + timedelta(minutes=MINUTOS_DE_BLOQUEO)).isoformat(sep=" ")
            intentos = 0
        con.execute(
            "UPDATE usuarios SET intentos_fallidos = ?, bloqueado_hasta = ? WHERE id = ?",
            (intentos, bloqueo, usuario_id),
        )


def cambiar_contrasena(con, usuario_id: int, contrasena: str, repetida: str) -> None:
    """Cambia la contraseña, quita el bloqueo y cierra las sesiones abiertas."""
    usuario = obtener(con, usuario_id)
    contrasena_hash = _hash(validar_contrasena(contrasena, repetida, usuario["nombre"]))
    con.execute(
        """UPDATE usuarios SET contrasena_hash = ?, intentos_fallidos = 0,
           bloqueado_hasta = NULL, version_sesion = version_sesion + 1 WHERE id = ?""",
        (contrasena_hash, usuario_id),
    )


def cambiar_contrasena_propia(con, usuario_id, actual: str, nueva: str, repetida: str) -> None:
    usuario = obtener(con, usuario_id)
    if not check_password_hash(usuario["contrasena_hash"], (actual or "")[: LARGO_MAXIMO + 1]):
        raise ErrorDeDatos("La contraseña actual no es correcta.")
    cambiar_contrasena(con, usuario_id, nueva, repetida)


def actualizar(con, usuario_id: int, *, rol: str, activo: bool) -> None:
    """Cambia rol y estado, cuidando que siempre quede un administrador activo."""
    rol = _validar_rol(rol)
    with transaccion(con):
        con.execute(
            """UPDATE usuarios SET rol = ?, activo = ?, version_sesion = version_sesion + (? < activo)
               WHERE id = ?""",
            (rol, int(activo), int(activo), usuario_id),
        )
        administradores = con.execute(
            "SELECT COUNT(*) FROM usuarios WHERE rol = 'administrador' AND activo = 1"
        ).fetchone()[0]
        if administradores == 0:
            raise ErrorDeDatos("Tiene que quedar al menos un administrador activo.")
