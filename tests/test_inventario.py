import pytest

from labmanage import db
from labmanage.servicios import inventario, protocolos
from labmanage.validacion import ErrorDeDatos

# Con la fecha fija en 01/07/2026:
PRIMERS = 1  # 2 unidades, mínimo 1, vence 15/12/2026
POLIMERASA = 3  # 1 frasco, vencido el 01/06/2026
GEL = 7  # 8 frascos, vence 30/11/2026
INTERCALANTE = 9  # 4 frascos, vence 05/07/2026


def _estado(con, insumo_id):
    i = inventario.obtener(con, insumo_id)
    return i["cantidad"], i["vencimiento"]


def _movimientos(con, insumo_id):
    return con.execute("SELECT COUNT(*) FROM movimientos WHERE insumo_id = ?", (insumo_id,)).fetchone()[0]


def test_uso_descuenta_y_registra(con):
    inventario.registrar_uso(con, None, GEL, cantidad="3", nota="Corrida 12")
    assert _estado(con, GEL)[0] == 5
    ultimo = con.execute("SELECT * FROM movimientos ORDER BY id DESC").fetchone()
    assert (ultimo["tipo"], ultimo["cantidad"], ultimo["variacion"]) == ("uso", 3, -3)
    assert (ultimo["stock_resultante"], ultimo["nota"]) == (5, "Corrida 12")


@pytest.mark.parametrize("cantidad", ["0", "-1", "9", "1.5", "", "abc", "1_0", None])
def test_uso_invalido_no_cambia_nada(con, cantidad):
    antes = _movimientos(con, GEL)
    with pytest.raises(ErrorDeDatos):
        inventario.registrar_uso(con, None, GEL, cantidad=cantidad)
    assert _estado(con, GEL)[0] == 8
    assert _movimientos(con, GEL) == antes


def test_uso_de_vencido_se_bloquea(con):
    with pytest.raises(ErrorDeDatos, match="vencido"):
        inventario.registrar_uso(con, None, POLIMERASA, cantidad="1")


def test_el_dia_del_vencimiento_todavia_se_puede_usar(con):
    con.execute("UPDATE insumos SET vencimiento = '2026-07-01' WHERE id = ?", (GEL,))
    assert inventario.registrar_uso(con, None, GEL, cantidad="1")["cantidad"] == 7
    con.execute("UPDATE insumos SET vencimiento = '2026-06-30' WHERE id = ?", (GEL,))
    with pytest.raises(ErrorDeDatos):
        inventario.registrar_uso(con, None, GEL, cantidad="1")


def test_estados_y_filtros(con):
    vencidos = {i["nombre"] for i in inventario.listar(con, estado="vencido")}
    por_vencer = {i["nombre"] for i in inventario.listar(con, estado="por_vencer")}
    bajos = {i["nombre"] for i in inventario.listar(con, estado="stock_bajo")}
    assert vencidos == {"ADN Polimerasa", "Enzimas"}
    assert por_vencer == {"Agente intercalante"}
    assert bajos == {"ADN Polimerasa", "Alcoholes", "Buffer de elucion"}
    assert [i["nombre"] for i in inventario.listar(con, busqueda="ELUCIÓN")] == ["Buffer de elucion"]
    assert inventario.listar(con, busqueda="%") == []


def test_ingreso_conserva_el_vencimiento_mas_proximo(con):
    inventario.registrar_ingreso(con, None, GEL, cantidad="2", vencimiento="2027-05-01")
    assert _estado(con, GEL) == (10, "2026-11-30")
    inventario.registrar_ingreso(con, None, GEL, cantidad="1", vencimiento="2026-08-01")
    assert _estado(con, GEL) == (11, "2026-08-01")
    inventario.registrar_ingreso(con, None, GEL, cantidad="1")
    assert _estado(con, GEL) == (12, "2026-08-01")


def test_stock_vencido_se_descarta_antes_de_reponer(con):
    with pytest.raises(ErrorDeDatos, match="descartar"):
        inventario.registrar_ingreso(con, None, POLIMERASA, cantidad="5", vencimiento="2027-01-01")
    inventario.descartar(con, None, POLIMERASA, cantidad="1", motivo="Vencido")
    with pytest.raises(ErrorDeDatos, match="vencimiento"):
        inventario.registrar_ingreso(con, None, POLIMERASA, cantidad="5")
    inventario.registrar_ingreso(con, None, POLIMERASA, cantidad="5", vencimiento="2027-01-01")
    assert _estado(con, POLIMERASA) == (5, "2027-01-01")


def test_ingreso_rechaza_fecha_pasada_o_invalida(con):
    for vencimiento in ("2026-06-30", "2026-02-30", "mañana", "20270101"):
        with pytest.raises(ErrorDeDatos):
            inventario.registrar_ingreso(con, None, GEL, cantidad="1", vencimiento=vencimiento)
    assert _estado(con, GEL) == (8, "2026-11-30")


def test_reposicion_es_todo_o_nada(con):
    lineas = [(GEL, "5", ""), (8, "5", ""), (INTERCALANTE, "x", "")]
    with pytest.raises(ErrorDeDatos):
        inventario.reponer_protocolo(con, None, 2, lineas)
    assert _estado(con, GEL)[0] == 8
    assert inventario.reponer_protocolo(con, None, 2, [(GEL, "5", ""), (8, "", "")]) == 1
    assert _estado(con, GEL)[0] == 13
    with pytest.raises(ErrorDeDatos, match="no pertenece"):
        inventario.reponer_protocolo(con, None, 2, [(PRIMERS, "5", "")])


def test_ajuste_por_recuento(con):
    inventario.ajustar(con, None, GEL, cantidad_real="6", motivo="Recuento")
    assert _estado(con, GEL)[0] == 6
    for datos in ({"cantidad_real": "6", "motivo": "x"}, {"cantidad_real": "5", "motivo": " "}):
        with pytest.raises(ErrorDeDatos):
            inventario.ajustar(con, None, GEL, **datos)


def test_alta_edicion_y_baja(con):
    datos = {"nombre": "Pipetas", "unidad": "cajas", "stock_minimo": "1", "vencimiento": ""}
    nuevo = inventario.crear(con, None, protocolo_id="1", cantidad="4", **datos)
    assert _estado(con, nuevo) == (4, None)
    with pytest.raises(ErrorDeDatos, match="ya tiene"):
        inventario.crear(con, None, protocolo_id="1", cantidad="4", **datos | {"nombre": " PIPETAS "})
    with pytest.raises(ErrorDeDatos, match="protocolo"):
        inventario.crear(con, None, protocolo_id="99", cantidad="4", **datos)

    inventario.editar(con, None, nuevo, **datos | {"vencimiento": "2027-01-01"})
    nota = con.execute("SELECT nota FROM movimientos ORDER BY id DESC").fetchone()[0]
    assert nota == "Vencimiento corregido: sin fecha → 2027-01-01"

    inventario.cambiar_estado(con, nuevo, False)
    assert nuevo not in {i["id"] for i in inventario.listar(con)}
    assert nuevo in {i["id"] for i in inventario.listar(con, bajas=True)}
    with pytest.raises(ErrorDeDatos):
        inventario.registrar_uso(con, None, nuevo, cantidad="1")


def test_stock_siempre_igual_a_la_suma_de_movimientos(con):
    inventario.registrar_uso(con, None, GEL, cantidad="2")
    inventario.registrar_ingreso(con, None, GEL, cantidad="7")
    inventario.ajustar(con, None, GEL, cantidad_real="4", motivo="Recuento")
    inventario.descartar(con, None, GEL, cantidad="1", motivo="Roto")
    suma = con.execute("SELECT SUM(variacion) FROM movimientos WHERE insumo_id = ?", (GEL,))
    assert suma.fetchone()[0] == _estado(con, GEL)[0] == 3


def test_dos_conexiones_no_consumen_el_mismo_stock(con, tmp_path):
    otra = db.conectar(tmp_path / "prueba.db")
    inventario.registrar_uso(con, None, PRIMERS, cantidad="2")
    with pytest.raises(ErrorDeDatos, match="No alcanza"):
        inventario.registrar_uso(otra, None, PRIMERS, cantidad="2")
    otra.close()


def test_vencimientos_comunes_a_todos_los_protocolos(con):
    comunes = [g for g in inventario.por_vencimiento(con) if g["en_todos"]]
    assert [g["fecha"] for g in comunes] == ["2026-11-30"]
    assert {i["nombre"] for i in comunes[0]["insumos"]} == {
        "Buffer de PCR", "Gel de agarosa", "Buffer de lisis",
    }


def test_protocolo_nuevo_y_edicion(con):
    datos = {
        "nombre": "Western Blot",
        "descripcion": "",
        "pasos": "Preparar\r\n\r\n  Transferir  \n",
        "temperaturas": [("Bloqueo", "4", ""), ("", "", ""), ("Incubación", "-2,5", "37")],
    }
    nuevo = protocolos.guardar(con, None, **datos)
    guardado = protocolos.obtener(con, nuevo)
    assert guardado["pasos"] == ["Preparar", "Transferir"]
    assert [(t["minima"], t["maxima"]) for t in guardado["temperaturas"]] == [(4, 4), (-2.5, 37)]

    with pytest.raises(ErrorDeDatos, match="Ya existe"):
        protocolos.guardar(con, None, **datos)
    with pytest.raises(ErrorDeDatos, match="superar"):
        protocolos.guardar(con, nuevo, **datos | {"temperaturas": [("X", "10", "5")]})
    protocolos.guardar(con, nuevo, **datos | {"pasos": "Único"})
    assert protocolos.obtener(con, nuevo)["pasos"] == ["Único"]


def test_protocolo_de_baja_oculta_y_bloquea_sus_insumos(con):
    protocolos.cambiar_estado(con, 2, False)
    assert {i["protocolo_id"] for i in inventario.listar(con)} == {1, 3}
    with pytest.raises(ErrorDeDatos):
        inventario.registrar_uso(con, None, GEL, cantidad="1")
