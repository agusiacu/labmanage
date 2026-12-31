"""Validación y normalización de los datos que ingresa el usuario."""

import re
import unicodedata
from datetime import date

CANTIDAD_MAXIMA = 1_000_000


class ErrorDeDatos(ValueError):
    """Dato inválido u operación no permitida. El mensaje se muestra al usuario."""


def sin_acentos(valor) -> str:
    """Pasa a minúsculas y quita los acentos, para buscar 'elución' como 'elucion'."""
    descompuesto = unicodedata.normalize("NFD", str(valor or "").casefold())
    return "".join(c for c in descompuesto if not unicodedata.combining(c))


def clave(nombre: str) -> str:
    """Forma normalizada de un nombre, usada para detectar duplicados."""
    return " ".join(nombre.split()).casefold()


def texto(valor, campo: str, *, obligatorio=True, maximo=100) -> str:
    limpio = " ".join((valor or "").split())
    if obligatorio and not limpio:
        raise ErrorDeDatos(f"Completá el campo «{campo}».")
    if len(limpio) > maximo:
        raise ErrorDeDatos(f"«{campo}» admite hasta {maximo} caracteres.")
    return limpio


def entero(valor, campo: str, *, minimo=0, maximo=CANTIDAD_MAXIMA) -> int:
    limpio = str(valor if valor is not None else "").strip()
    if not re.fullmatch(r"[0-9]{1,12}", limpio):
        raise ErrorDeDatos(f"«{campo}» debe ser un número entero, sin signos ni decimales.")
    numero = int(limpio)
    if not minimo <= numero <= maximo:
        raise ErrorDeDatos(f"«{campo}» debe estar entre {minimo} y {maximo}.")
    return numero


def decimal(valor, campo: str, *, minimo: float, maximo: float) -> float:
    limpio = str(valor if valor is not None else "").strip().replace(",", ".")
    if not re.fullmatch(r"-?[0-9]{1,6}(\.[0-9]{1,2})?", limpio):
        raise ErrorDeDatos(f"«{campo}» debe ser un número.")
    numero = float(limpio)
    if not minimo <= numero <= maximo:
        raise ErrorDeDatos(f"«{campo}» debe estar entre {minimo:g} y {maximo:g}.")
    return numero


def fecha(valor, campo: str, *, obligatorio=False) -> date | None:
    limpio = (valor or "").strip()
    if not limpio:
        if obligatorio:
            raise ErrorDeDatos(f"Completá el campo «{campo}».")
        return None
    try:
        if not re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}", limpio):
            raise ValueError
        return date.fromisoformat(limpio)
    except ValueError:
        raise ErrorDeDatos(f"«{campo}» no es una fecha válida.") from None
