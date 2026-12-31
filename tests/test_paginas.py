"""Recorre las pantallas como lo haría una persona desde el navegador."""

import pytest


def _errores_de_marcado(html):
    return [marca for marca in ("{{", "{%", "None</", "Undefined") if marca in html]


@pytest.mark.parametrize("rol", ["admin", "operador"])
def test_todas_las_pantallas_cargan(app, request, rol):
    navegador = request.getfixturevalue(rol)
    adaptador = app.url_map.bind("localhost")
    for regla in app.url_map.iter_rules():
        if "GET" not in regla.methods or regla.endpoint in {"static", "auth.ingresar", "auth.configurar"}:
            continue
        vista = app.view_functions[regla.endpoint]
        reservada = rol == "operador" and getattr(vista, "solo_administrador", False)
        url = adaptador.build(regla.endpoint, {a: 1 for a in regla.arguments})
        respuesta = navegador.get(url)
        assert respuesta.status_code == (403 if reservada else 200), url
        if respuesta.mimetype == "text/html":
            assert not _errores_de_marcado(respuesta.text), url


@pytest.mark.parametrize("url", ["/insumos/999", "/protocolos/999", "/usuarios/999", "/nada", f"/insumos/{10**30}"])
def test_lo_inexistente_devuelve_404(admin, url):
    assert admin.get(url).status_code == 404


def test_uso_desde_la_ficha_queda_a_nombre_del_usuario(operador, base):
    respuesta = operador.post("/insumos/7/uso", {"cantidad": "3"}, follow_redirects=True)
    assert "Quedan 5 frascos" in respuesta.text
    fila = base.execute(
        """SELECT u.nombre, m.cantidad FROM movimientos m
           JOIN usuarios u ON u.id = m.usuario_id ORDER BY m.id DESC"""
    ).fetchone()
    assert tuple(fila) == ("beto", 3)


def test_insumo_vencido_no_ofrece_uso_ni_ingreso(operador):
    html = operador.get("/insumos/3").text
    assert "vencido y no se puede usar" in html
    assert "Registrar uso" not in html and "Ingresar stock" not in html
    respuesta = operador.post("/insumos/3/uso", {"cantidad": "1"}, follow_redirects=True)
    assert "está vencido" in respuesta.text


def test_alta_de_insumo_conserva_lo_escrito_si_hay_un_error(admin, base):
    datos = {
        "protocolo_id": "2", "nombre": "Peine <b>", "unidad": "cajas", "cantidad": "x",
        "stock_minimo": "1", "vencimiento": "",
    }
    html = admin.post("/insumos/nuevo", datos).text
    assert "número entero" in html and "Peine &lt;b&gt;" in html
    assert admin.post("/insumos/nuevo", datos | {"cantidad": "3"}).status_code == 302
    assert base.execute("SELECT cantidad FROM insumos WHERE nombre = 'Peine <b>'").fetchone()[0] == 3


def test_filtros_del_listado(operador):
    html = operador.get("/insumos/?busqueda=buffer&protocolo_id=3").text
    assert "Buffer de lisis" in html and "Buffer de PCR" not in html
    assert "No hay insumos que coincidan" in operador.get("/insumos/?busqueda=zzz").text


def test_crear_editar_y_dar_de_baja_un_protocolo(admin, operador):
    datos = {
        "nombre": "ELISA", "pasos": "Sensibilizar\nBloquear",
        "etapa": ["Incubación", ""], "minima": ["37", ""], "maxima": ["", ""],
    }
    url = admin.post("/protocolos/nuevo", datos).location
    html = operador.get(url).text
    assert "Sensibilizar" in html and "37 °C" in html
    assert "37" in admin.get(f"{url}/editar").text
    admin.post(f"{url}/estado", {"activo": "0"})
    assert "ELISA" not in operador.get("/protocolos/").text
    assert "ELISA" in admin.get("/protocolos/").text


def test_reponer_protocolo(operador, base):
    assert "al menos un insumo" in operador.post("/protocolos/2/reponer").text
    datos = {"cantidad_7": "2", "cantidad_8": "3", "vencimiento_8": "2027-01-01"}
    assert operador.post("/protocolos/2/reponer", datos).status_code == 302
    filas = base.execute("SELECT cantidad, vencimiento FROM insumos WHERE id IN (7, 8)").fetchall()
    assert [tuple(f) for f in filas] == [(10, "2026-11-30"), (9, "2026-10-12")]
