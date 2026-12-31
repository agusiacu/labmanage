from datetime import date

import pytest

from labmanage.servicios import personal
from labmanage.validacion import ErrorDeDatos

DATOS = {
    "nombre": "Lucía Ñáñez", "telefono": "+54 11 5555-1234", "correo": "lucia@lab.com.ar",
    "direccion": "", "obra_social": "OSDE", "estado_civil": "", "fecha_nacimiento": "1990-07-02",
}


def test_alta_y_edad_calculada(con):
    persona = personal.obtener(con, personal.guardar(con, None, DATOS))
    assert persona["edad"] == 35  # cumple años el 02/07 y hoy es 01/07
    assert personal.edad(date(1990, 7, 1)) == 36


@pytest.mark.parametrize("cambio", [
    {"nombre": "  "}, {"telefono": ""}, {"telefono": "abc"}, {"telefono": "123"},
    {"correo": "sin-arroba"}, {"correo": "a@b"}, {"correo": "a@b..com"},
    {"estado_civil": "Otro"}, {"fecha_nacimiento": "2020-01-01"},
    {"fecha_nacimiento": "1800-01-01"}, {"nombre": "CARLOS  perez"},
])
def test_datos_invalidos(con, cambio):
    with pytest.raises(ErrorDeDatos):
        personal.guardar(con, None, DATOS | cambio)
    assert len(personal.listar(con)) == 3


def test_no_se_puede_renombrar_con_el_nombre_de_otra_persona(con):
    persona_id = personal.guardar(con, None, DATOS)
    with pytest.raises(ErrorDeDatos, match="Ya existe"):
        personal.guardar(con, persona_id, DATOS | {"nombre": "Javier Gomez"})
    personal.guardar(con, persona_id, DATOS | {"obra_social": "Galeno"})
    assert personal.obtener(con, persona_id)["obra_social"] == "Galeno"


def test_busqueda_respeta_los_permisos(con):
    nombres = [p["nombre"] for p in personal.listar(con, "osde", ver_privados=True)]
    assert nombres == ["Carlos Perez", "Josefina Rodriguez"]
    assert personal.listar(con, "osde") == []
    assert len(personal.listar(con, "PÉREZ")) == 1


def test_operador_solo_ve_datos_de_contacto(operador):
    html = operador.get("/personal/").text
    assert "carlos.perez@email.com" in html and "OSDE" not in html
    assert operador.get("/personal/1").status_code == 403


def test_alta_edicion_y_baja_desde_el_navegador(admin):
    url = admin.post("/personal/nuevo", DATOS).location
    assert "02/07/1990 (35 años)" in admin.get(url).text
    assert "correo válido" in admin.post(f"{url}/editar", DATOS | {"correo": "x"}).text
    assert admin.post(f"{url}/eliminar").status_code == 302
    assert admin.get(url).status_code == 404
