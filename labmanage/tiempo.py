"""Fecha y hora del sistema, en un único lugar para poder fijarlas en los tests."""

from datetime import date, datetime


def hoy() -> date:
    return date.today()


def ahora() -> datetime:
    return datetime.now().replace(microsecond=0)
