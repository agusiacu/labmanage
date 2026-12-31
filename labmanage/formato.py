"""Filtros para mostrar datos en las plantillas."""

from datetime import date, datetime


def fecha(valor) -> str:
    """'2026-12-31' o '2026-12-31 10:30:00' -> '31/12/2026'."""
    return date.fromisoformat(str(valor)[:10]).strftime("%d/%m/%Y") if valor else ""


def fecha_hora(valor) -> str:
    return datetime.fromisoformat(valor).strftime("%d/%m/%Y %H:%M") if valor else ""


def registrar(app) -> None:
    app.jinja_env.filters.update(fecha=fecha, fecha_hora=fecha_hora)
