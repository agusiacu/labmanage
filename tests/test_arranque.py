import pytest
from werkzeug.serving import BaseWSGIServer, make_server

from labmanage import __main__ as arranque
from labmanage import create_app, db
from labmanage.servicios import usuarios


@pytest.fixture(autouse=True)
def datos_temporales(monkeypatch, tmp_path):
    monkeypatch.setenv("LABMANAGE_DATOS", str(tmp_path))

    def cerrar_enseguida(_servidor):
        raise KeyboardInterrupt

    monkeypatch.setattr(BaseWSGIServer, "serve_forever", cerrar_enseguida)


def test_avisa_si_el_puerto_esta_ocupado(app, capsys):
    otro = make_server("127.0.0.1", 0, app, threaded=True)
    argumentos = ["--sin-navegador", "--puerto", str(otro.server_port)]
    try:
        assert arranque.main(argumentos) == 1
        assert "Probá con otro" in capsys.readouterr().err
    finally:
        otro.server_close()
    assert arranque.main(argumentos) == 0
    assert "disponible en" in capsys.readouterr().out


def test_restablecer_clave_desde_la_consola(monkeypatch, tmp_path):
    con = db.conectar(create_app(tmp_path).config["BASE_DE_DATOS"])
    usuarios.crear_primer_administrador(con, "agus", "clave-vieja", "clave-vieja")
    monkeypatch.setattr(arranque.getpass, "getpass", lambda _mensaje: "clave-nueva")
    assert arranque.main(["--restablecer-clave", "AGUS"]) == 0
    assert arranque.main(["--restablecer-clave", "nadie"]) == 1
    assert usuarios.autenticar(con, "agus", "clave-nueva")["nombre"] == "agus"
    con.close()
