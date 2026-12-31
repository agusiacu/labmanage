"""Importa los datos de la versión de consola (archivos JSON) a la base nueva.

Se ejecuta una sola vez, al crear la base. Los JSON no se modifican.
"""

import json
from pathlib import Path

from . import tiempo
from .validacion import clave

ESTADOS_CIVILES = {
    "solter": "Soltero/a",
    "casad": "Casado/a",
    "divorciad": "Divorciado/a",
    "viud": "Viudo/a",
}


def _leer(ruta: Path):
    return json.loads(ruta.read_text(encoding="utf-8"))


def _normalizar_estado_civil(valor: str) -> str:
    for raiz, opcion in ESTADOS_CIVILES.items():
        if valor.strip().lower().startswith(raiz):
            return opcion
    return ""


def importar_datos_iniciales(con, carpeta: Path) -> None:
    protocolos = _leer(carpeta / "protocolos.json")
    insumos = _leer(carpeta / "insumos.json")
    estadisticas = _leer(carpeta / "estadisticas.json")
    fecha = tiempo.ahora().isoformat(sep=" ")

    for protocolo in protocolos:
        protocolo_id = _importar_protocolo(con, protocolo)
        grupo = protocolo["grupo"]
        for numero, insumo in insumos[grupo].items():
            # Los totales de estadisticas.json no coincidían con el detalle:
            # se toma el consumo de cada insumo, que es el dato más preciso.
            usado = estadisticas.get(grupo, {}).get(numero, {}).get("cantidad_usada", 0)
            _importar_insumo(con, protocolo_id, insumo, usado, fecha)

    for persona in _leer(carpeta / "personal.json").values():
        # La edad en texto ("30 años") no permite deducir la fecha de nacimiento.
        con.execute(
            """INSERT INTO personal
               (nombre, clave, telefono, correo, direccion, obra_social, estado_civil)
               VALUES (?, ?, ?, ?, ?, ?, ?)""",
            (
                persona["Nombre"],
                clave(persona["Nombre"]),
                persona["Telefono"],
                persona["Correo"],
                persona["Direccion"],
                persona["Obra Social"],
                _normalizar_estado_civil(persona["Estado Civil"]),
            ),
        )


def _importar_protocolo(con, protocolo: dict) -> int:
    protocolo_id = con.execute(
        "INSERT INTO protocolos (nombre, clave, descripcion) VALUES (?, ?, ?)",
        (protocolo["nombre"], clave(protocolo["nombre"]), protocolo["descripcion"]),
    ).lastrowid
    con.executemany(
        "INSERT INTO protocolo_pasos VALUES (?, ?, ?)",
        [(protocolo_id, n, paso) for n, paso in enumerate(protocolo["pasos"], start=1)],
    )
    con.executemany(
        "INSERT INTO protocolo_temperaturas VALUES (?, ?, ?, ?, ?)",
        [
            (protocolo_id, n, t["etapa"], t["minima"], t["maxima"])
            for n, t in enumerate(protocolo["temperaturas"], start=1)
        ],
    )
    return protocolo_id


def _importar_insumo(con, protocolo_id: int, insumo: dict, usado: int, fecha: str) -> None:
    cantidad = insumo["cantidad"]
    insumo_id = con.execute(
        """INSERT INTO insumos
           (protocolo_id, nombre, clave, unidad, cantidad, stock_minimo, vencimiento)
           VALUES (?, ?, ?, ?, ?, ?, ?)""",
        (
            protocolo_id,
            insumo["nombre"],
            clave(insumo["nombre"]),
            insumo["unidad"],
            cantidad,
            insumo["stock_minimo"],
            insumo["vencimiento"],
        ),
    ).lastrowid
    alta = """INSERT INTO movimientos
              (insumo_id, tipo, cantidad, variacion, stock_resultante, fecha, nota)
              VALUES (?, ?, ?, ?, ?, ?, ?)"""
    con.execute(
        alta, (insumo_id, "inicial", cantidad, cantidad, cantidad, fecha, "Stock al migrar")
    )
    if usado:
        con.execute(
            alta,
            (insumo_id, "uso_previo", usado, 0, cantidad, fecha, "Consumo anterior a la migración"),
        )
