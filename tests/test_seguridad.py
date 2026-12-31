from datetime import datetime

import pytest
from conftest import CLAVE, METODO_REAL, Navegador

from labmanage import create_app, tiempo
from labmanage.seguridad import destino_seguro
from labmanage.servicios import usuarios

PUBLICAS = {"static", "auth.ingresar", "auth.configurar"}


def _rutas(app):
    """Una URL y un método de ejemplo por cada ruta registrada."""
    adaptador = app.url_map.bind("localhost")
    for regla in app.url_map.iter_rules():
        if regla.endpoint in PUBLICAS:
            continue
        valores = {argumento: 1 for argumento in regla.arguments}
        for metodo in regla.methods - {"HEAD", "OPTIONS"}:
            yield regla.endpoint, metodo, adaptador.build(regla.endpoint, valores, method=metodo)


def _enviar(navegador, metodo, url):
    return navegador.get(url) if metodo == "GET" else navegador.post(url)


def test_sin_sesion_ninguna_ruta_responde(app, anonimo):
    for endpoint, metodo, url in _rutas(app):
        respuesta = _enviar(anonimo, metodo, url)
        assert respuesta.status_code == 302, (endpoint, metodo)
        assert "/ingresar" in respuesta.location


def test_operador_no_accede_a_rutas_de_administrador(app, operador):
    protegidas = 0
    for endpoint, metodo, url in _rutas(app):
        if getattr(app.view_functions[endpoint], "solo_administrador", False):
            protegidas += 1
            assert _enviar(operador, metodo, url).status_code == 403, (endpoint, metodo)
    assert protegidas >= 6


@pytest.mark.parametrize("nombre", [".*", "(", "a.a", "' OR '1'='1", "", "ana%"])
def test_el_usuario_no_se_interpreta_como_patron(anonimo, nombre):
    respuesta = anonimo.ingresar(nombre)
    assert respuesta.status_code == 200
    assert "incorrectos" in respuesta.text


def test_ingreso_ignora_mayusculas_en_el_usuario(anonimo):
    assert anonimo.ingresar("ANA").status_code == 302
    assert anonimo.get("/").status_code == 200


def test_contrasena_guardada_con_el_hash_real(admin, base, monkeypatch):
    monkeypatch.setattr(usuarios, "METODO_HASH", METODO_REAL)
    datos = {"nombre": "caro", "rol": "operador", "contrasena": CLAVE, "repetida": CLAVE}
    assert admin.post("/usuarios/nuevo", datos).status_code == 302
    guardada = usuarios.buscar_por_nombre(base, "caro")["contrasena_hash"]
    assert guardada.startswith("scrypt:32768:8:1$") and CLAVE not in guardada


def test_bloqueo_tras_cinco_fallos_y_desbloqueo_por_tiempo(anonimo, monkeypatch):
    for _ in range(5):
        assert "incorrectos" in anonimo.ingresar("beto", "equivocada").text
    assert "Demasiados intentos" in anonimo.ingresar("beto").text
    monkeypatch.setattr(tiempo, "ahora", lambda: datetime(2026, 7, 1, 10, 46))
    assert anonimo.ingresar("beto").status_code == 302


def test_formulario_sin_token_se_rechaza(app, admin, base):
    respuesta = admin.cliente.post("/usuarios/nuevo", data={"nombre": "intruso"})
    assert respuesta.status_code == 400
    assert Navegador(app).cliente.post("/ingresar", data={"nombre": "ana"}).status_code == 400


def test_configuracion_inicial_crea_un_unico_administrador(tmp_path):
    navegador = Navegador(create_app(tmp_path / "nueva", TESTING=True))
    assert navegador.get("/").location == "/configuracion-inicial"
    datos = {"nombre": "Agus", "contrasena": "una-clave-larga", "repetida": "una-clave-larga"}
    assert navegador.post("/configuracion-inicial", datos).location == "/"
    assert navegador.get("/usuarios/").status_code == 200

    otro = Navegador(navegador.cliente.application)
    assert otro.post("/configuracion-inicial", datos | {"nombre": "x"}).location == "/ingresar"


@pytest.mark.parametrize(
    "contrasena, repetida",
    [("corta", "corta"), ("12345678", "12345678"), ("clave-larga", "distinta-1"), ("", "")],
)
def test_contrasenas_invalidas(admin, base, contrasena, repetida):
    datos = {"nombre": "caro", "rol": "operador", "contrasena": contrasena, "repetida": repetida}
    assert admin.post("/usuarios/nuevo", datos).status_code == 200
    assert base.execute("SELECT COUNT(*) FROM usuarios").fetchone()[0] == 2


def test_no_admite_usuarios_duplicados(admin):
    datos = {"nombre": " BETO ", "rol": "operador", "contrasena": CLAVE, "repetida": CLAVE}
    assert "Ya existe" in admin.post("/usuarios/nuevo", datos).text


def test_no_se_puede_quitar_al_ultimo_administrador(admin, base):
    for datos in ({"rol": "operador", "activo": "1"}, {"rol": "administrador", "activo": "0"}):
        assert "al menos un administrador" in admin.post("/usuarios/1", datos).text
    fila = base.execute("SELECT rol, activo FROM usuarios WHERE id = 1").fetchone()
    assert tuple(fila) == ("administrador", 1)


def test_desactivar_un_usuario_corta_su_sesion(admin, operador, anonimo):
    assert operador.get("/").status_code == 200
    admin.post("/usuarios/2", {"rol": "operador", "activo": "0"})
    assert operador.get("/").status_code == 302
    admin.post("/usuarios/2", {"rol": "operador", "activo": "1"})
    assert operador.get("/").status_code == 302  # la sesión vieja no revive
    assert anonimo.ingresar("beto").status_code == 302


def test_cambiar_la_contrasena_cierra_las_otras_sesiones(app, operador):
    otra = Navegador(app)
    otra.ingresar("beto")
    datos = {"actual": CLAVE, "contrasena": "clave-renovada", "repetida": "clave-renovada"}
    assert "no es correcta" in operador.post("/mi-cuenta", datos | {"actual": "mala"}).text
    assert operador.post("/mi-cuenta", datos).status_code == 302
    assert operador.get("/").status_code == 200
    assert otra.get("/").status_code == 302


def test_la_redireccion_posterior_al_ingreso_es_interna(app, anonimo):
    assert anonimo.post(
        "/ingresar?siguiente=/usuarios/", {"nombre": "ana", "contrasena": CLAVE}
    ).location == "/usuarios/"
    with app.test_request_context():
        for malo in ("https://malo.com", "//malo.com", "/\\malo.com", "/\t/malo.com", "", None):
            assert destino_seguro(malo) == "/"


def test_cabeceras_y_clave_secreta(app, admin, tmp_path):
    respuesta = admin.get("/")
    assert "default-src 'self'" in respuesta.headers["Content-Security-Policy"]
    assert respuesta.headers["Cache-Control"] == "no-store"
    assert len(app.config["SECRET_KEY"]) == 64
    assert create_app(tmp_path / "datos").config["SECRET_KEY"] == app.config["SECRET_KEY"]
