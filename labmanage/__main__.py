"""Punto de entrada: python -m labmanage"""

import argparse
import getpass
import logging
import os
import sys
import threading
import webbrowser

from werkzeug.serving import ThreadedWSGIServer, make_server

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

    # Sin el detalle de cada pedido; los errores de la aplicación se siguen mostrando.
    logging.getLogger("werkzeug").setLevel(logging.ERROR)
    if os.name == "nt":
        # Windows dejaría que dos instancias compartan el puerto sin avisar.
        ThreadedWSGIServer.allow_reuse_address = False
    try:
        # Solo escucha en este equipo: no queda expuesto a la red.
        servidor = make_server("127.0.0.1", opciones.puerto, app, threaded=True)
    except (OSError, SystemExit):
        print(
            f"No se pudo usar el puerto {opciones.puerto}. Probá con otro: --puerto 5001",
            file=sys.stderr,
        )
        return 1

    direccion = f"http://127.0.0.1:{opciones.puerto}"
    print(f"LabManage está disponible en {direccion}", flush=True)
    print("Para cerrarlo, presioná Ctrl+C.", flush=True)
    if not opciones.sin_navegador:
        temporizador = threading.Timer(1, webbrowser.open, [direccion])
        temporizador.daemon = True
        temporizador.start()
    try:
        servidor.serve_forever()
    except KeyboardInterrupt:
        print("LabManage se cerró.")
    finally:
        servidor.server_close()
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
