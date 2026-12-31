from datetime import date, datetime

from labmanage import tiempo
from labmanage.servicios import historial, inventario
from labmanage.servicios.historial import Filtros

GEL = 7


def _usar(con, monkeypatch, fecha, insumo_id, cantidad):
    monkeypatch.setattr(tiempo, "ahora", lambda: fecha)
    inventario.registrar_uso(con, None, insumo_id, cantidad=str(cantidad), nota="Análisis")


def test_filtros_por_fecha_incluyen_todo_el_dia_final(con, monkeypatch):
    _usar(con, monkeypatch, datetime(2026, 3, 10, 0, 0), GEL, 1)
    _usar(con, monkeypatch, datetime(2026, 3, 11, 23, 59), GEL, 1)
    _usar(con, monkeypatch, datetime(2026, 3, 12, 0, 0), GEL, 1)
    rango = Filtros(desde=date(2026, 3, 10), hasta=date(2026, 3, 11))
    assert historial.contar(con, rango) == 2


def test_filtros_combinados_y_busqueda_en_notas(con, monkeypatch):
    _usar(con, monkeypatch, datetime(2026, 3, 10, 9, 0), GEL, 1)
    assert historial.contar(con, Filtros(busqueda="analisis")) == 1
    assert historial.contar(con, Filtros(tipo="uso", protocolo_id=2)) == 1
    assert historial.contar(con, Filtros(tipo="uso", protocolo_id=1)) == 0
    assert historial.contar(con, Filtros(tipo="' OR 1=1 --")) == 0


def test_estadisticas_suman_consumo_previo_y_nuevo(con, monkeypatch):
    _usar(con, monkeypatch, datetime(2026, 6, 2, 9, 0), GEL, 3)
    filas = historial.uso_por_protocolo(con)
    assert {f["nombre"]: f["usado"] for f in filas} == {
        "PCR": 4, "Electroforesis": 8, "Extracción de ADN": 9,
    }
    assert abs(sum(f["parte"] for f in filas) - 100) < 1e-9
    assert historial.uso_por_insumo(con)[0]["usado"] == 8


def test_ingresos_ajustes_y_descartes_no_cuentan_como_consumo(con):
    inventario.registrar_ingreso(con, None, GEL, cantidad="5")
    inventario.ajustar(con, None, GEL, cantidad_real="2", motivo="Recuento")
    inventario.descartar(con, None, GEL, cantidad="1", motivo="Roto")
    assert sum(f["usado"] for f in historial.uso_por_protocolo(con)) == 18


def test_empate_en_el_mayor_consumo(con):
    assert historial.mas_usados(historial.uso_por_protocolo(con)) == ["Extracción de ADN"]
    inventario.registrar_uso(con, None, GEL, cantidad="4")
    empatados = historial.mas_usados(historial.uso_por_protocolo(con))
    assert set(empatados) == {"Electroforesis", "Extracción de ADN"}
    assert historial.mas_usados([{"nombre": "PCR", "usado": 0}]) == []


def test_uso_por_mes_cubre_doce_meses_y_cruza_el_anio(con, monkeypatch):
    _usar(con, monkeypatch, datetime(2025, 7, 31, 9, 0), GEL, 1)  # queda fuera por un mes
    _usar(con, monkeypatch, datetime(2025, 8, 1, 9, 0), GEL, 2)
    _usar(con, monkeypatch, datetime(2026, 7, 1, 9, 0), GEL, 3)
    filas = historial.uso_por_mes(con)
    assert len(filas) == 12
    assert (filas[0]["nombre"], filas[0]["usado"]) == ("ago 25", 2)
    assert (filas[5]["nombre"], filas[-1]["nombre"]) == ("ene 26", "jul 26")
    assert filas[-1]["usado"] == 3


def test_historial_paginado(admin, base):
    base.executemany(
        """INSERT INTO movimientos (insumo_id, tipo, cantidad, variacion, stock_resultante, fecha)
           VALUES (7, 'uso', 1, -1, 8, ?)""",
        [("2026-06-01 10:00:00",)] * 120,
    )
    html = admin.get("/movimientos/?tipo=uso&pagina=2").text
    assert "Página 2 de 3" in html and "tipo=uso" in html
    assert "Página 3 de 3" in admin.get("/movimientos/?tipo=uso&pagina=99").text
    assert "no es una fecha válida" in admin.get("/movimientos/?desde=ayer").text
