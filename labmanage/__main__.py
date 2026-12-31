"""Punto de entrada: python -m labmanage"""

import argparse
import getpass
import sys
import threading
import webbrowser

from . import create_app, db
from .servicios import usuarios
from .validacion import ErrorDeDatos


def main(argumentos=None) -> int:
    analizador = argparse.ArgumentParser(
        prog="labmanage", description="Gestión de insumos, protocolos y personal de laboratorio."
    )
    analizador.add_argument("--puerto", type=int, default=5000, help="puerto local (5000)")
    analizador.add_argument(
        "--sin-navegador", action="store_true", help="no abrir el navegador al iniciar"
    )
    analizador.add_argument(
        "--restablecer-clave",
        metavar="USUARIO",
        help="cambiar la contraseña de un usuario desde la consola y salir",
    )
    opciones = analizador.parse_args(argumentos)
    app = create_app()

    if opciones.restablecer_clave:
        return _restablecer(app, opciones.restablecer_clave)

    direccion = f"http://127.0.0.1:{opciones.puerto}"
    print(f"LabManage está disponible en {direccion}")
    print("Para cerrarlo, presioná Ctrl+C.")
    if not opciones.sin_navegador:
        temporizador = threading.Timer(1, webbrowser.open, [direccion])
        temporizador.daemon = True
        temporizador.start()
    app.run(host="127.0.0.1", port=opciones.puerto, debug=False)
    return 0


def _restablecer(app, nombre: str) -> int:
    con = db.conectar(app.config["BASE_DE_DATOS"])
    try:
        usuario = usuarios.buscar_por_nombre(con, nombre)
        if usuario is None:
            print(f"No existe el usuario «{nombre}».", file=sys.stderr)
            return 1
        nueva = getpass.getpass("Contraseña nueva: ")
        usuarios.cambiar_contrasena(con, usuario["id"], nueva, getpass.getpass("Repetila: "))
    except ErrorDeDatos as error:
        print(error, file=sys.stderr)
        return 1
    finally:
        con.close()
    print("Contraseña actualizada.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
