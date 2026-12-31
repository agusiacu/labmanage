import csv
import io


def _leer(respuesta):
    assert respuesta.status_code == 200 and respuesta.data.startswith(b"\xef\xbb\xbf")
    return list(csv.reader(io.StringIO(respuesta.data.decode("utf-8-sig")), delimiter=";"))


def test_exporta_insumos_con_los_filtros_de_la_pantalla(operador):
    respuesta = operador.get("/insumos/exportar.csv?estado=vencido")
    filas = _leer(respuesta)
    assert [f[0] for f in filas] == ["Insumo", "ADN Polimerasa", "Enzimas"]
    assert filas[1][-1] == "Vencido, Stock bajo"
    assert 'filename="insumos-2026-07-01.csv"' in respuesta.headers["Content-Disposition"]


def test_exporta_todos_los_movimientos_y_neutraliza_formulas(operador, base):
    base.executemany(
        """INSERT INTO movimientos (insumo_id, tipo, cantidad, variacion, stock_resultante, fecha)
           VALUES (7, 'uso', 1, -1, 8, '2026-06-01 10:00:00')""",
        [()] * 60,
    )
    operador.post("/insumos/7/uso", {"cantidad": "2", "nota": '=HYPERLINK("http://x")'})
    filas = _leer(operador.get("/movimientos/exportar.csv?tipo=uso"))
    assert len(filas) == 62
    assert filas[1][-1] == '\'=HYPERLINK("http://x")'
    assert filas[1][5] == "-2"  # los números se mantienen como números


def test_solo_el_administrador_exporta_personal(admin, operador):
    assert operador.get("/personal/exportar.csv").status_code == 403
    filas = _leer(admin.get("/personal/exportar.csv?busqueda=osde"))
    assert [f[0] for f in filas] == ["Nombre", "Carlos Perez", "Josefina Rodriguez"]


def test_panel_resume_las_alertas(operador):
    html = operador.get("/").text
    assert "ADN Polimerasa" in html and "Agente intercalante" in html
    assert html.index("ADN Polimerasa") < html.index("Agente intercalante") < html.index("Alcoholes")
