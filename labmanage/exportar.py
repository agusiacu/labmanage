"""Exportación a CSV compatible con Excel en español."""

import csv
import io

from flask import Response

from . import tiempo


def _celda(valor):
    # Excel ejecuta como fórmula los textos que empiezan con estos símbolos.
    if isinstance(valor, str) and valor.startswith(("=", "+", "-", "@", "\t", "\r")):
        return f"'{valor}"
    return "" if valor is None else valor


def respuesta_csv(nombre: str, encabezados, filas) -> Response:
    salida = io.StringIO(newline="")
    escritor = csv.writer(salida, delimiter=";")
    escritor.writerow(encabezados)
    escritor.writerows([_celda(valor) for valor in fila] for fila in filas)
    # La marca inicial (BOM) hace que Excel reconozca los acentos.
    return Response(
        salida.getvalue().encode("utf-8-sig"),
        content_type="text/csv; charset=utf-8",
        headers={
            "Content-Disposition": f'attachment; filename="{nombre}-{tiempo.hoy().isoformat()}.csv"'
        },
    )
