import json
import shutil
import sqlite3

import pytest

from labmanage import db

DATOS = db.CARPETA / "datos_iniciales"


def test_importa_todos_los_insumos_sin_cambiar_valores(con):
    originales = {
        (i["nombre"], i["cantidad"], i["unidad"], i["stock_minimo"], i["vencimiento"])
        for grupo in json.loads((DATOS / "insumos.json").read_text("utf-8")).values()
        for i in grupo.values()
    }
    importados = {
        tuple(f)
        for f in con.execute("SELECT nombre, cantidad, unidad, stock_minimo, vencimiento FROM insumos")
    }
    assert importados == originales
    assert len(importados) == 15


def test_consumo_previo_sale_del_detalle_por_insumo(con):
    filas = con.execute(
        """SELECT p.nombre, SUM(m.cantidad) FROM movimientos m
           JOIN insumos i ON i.id = m.insumo_id JOIN protocolos p ON p.id = i.protocolo_id
           WHERE m.tipo = 'uso_previo' GROUP BY p.id"""
    )
    assert {f[0]: f[1] for f in filas} == {"PCR": 4, "Electroforesis": 5, "Extracción de ADN": 9}


def test_stock_coincide_con_la_suma_de_movimientos(con):
    descuadres = con.execute(
        """SELECT i.nombre FROM insumos i LEFT JOIN movimientos m ON m.insumo_id = i.id
           GROUP BY i.id HAVING i.cantidad != SUM(m.variacion)"""
    ).fetchall()
    assert descuadres == []


def test_protocolos_conservan_pasos_y_temperaturas(con):
    assert con.execute("SELECT COUNT(*) FROM protocolo_pasos").fetchone()[0] == 15
    assert con.execute("SELECT COUNT(*) FROM protocolo_temperaturas").fetchone()[0] == 9


def test_personal_se_importa_sin_inventar_fecha_de_nacimiento(con):
    filas = con.execute("SELECT nombre, estado_civil, fecha_nacimiento FROM personal ORDER BY id")
    assert [tuple(f) for f in filas] == [
        ("Carlos Perez", "Casado/a", None),
        ("Javier Gomez", "Casado/a", None),
        ("Josefina Rodriguez", "Soltero/a", None),
    ]


def test_no_migra_las_cuentas_con_contrasena_debil(con):
    assert con.execute("SELECT COUNT(*) FROM usuarios").fetchone()[0] == 0


def test_inicializar_dos_veces_no_duplica(con):
    db.inicializar(con)
    assert con.execute("SELECT COUNT(*) FROM insumos").fetchone()[0] == 15


def test_si_la_importacion_falla_no_queda_una_base_a_medias(tmp_path):
    carpeta = tmp_path / "datos"
    shutil.copytree(DATOS, carpeta)
    (carpeta / "personal.json").write_text("{ roto", encoding="utf-8")
    con = db.conectar(tmp_path / "x.db")
    with pytest.raises(json.JSONDecodeError):
        db.inicializar(con, carpeta)
    assert con.execute("SELECT COUNT(*) FROM sqlite_master").fetchone()[0] == 0
    con.close()


def test_la_base_rechaza_stock_negativo(con):
    with pytest.raises(sqlite3.IntegrityError):
        con.execute("UPDATE insumos SET cantidad = -1 WHERE id = 1")
