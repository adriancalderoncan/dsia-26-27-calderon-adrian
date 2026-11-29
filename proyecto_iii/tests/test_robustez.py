"""Fallos provocados con el mock, sin red ni token."""

import pytest

from servicio import analisis, ia
from servicio.app import crear_app
from servicio.config import Config, comprobar_config


@pytest.mark.parametrize("fallo,status,codigo", [
    ("caido", 503, "ia_no_disponible"),
    ("error", 502, "ia_error"),
    ("lento", 504, "ia_timeout"),
])
def test_fallos_del_proveedor(client, monkeypatch, blanqueo, fallo, status, codigo):
    monkeypatch.setenv("MOCK_FALLO", fallo)
    r = client.post("/analyze", json=blanqueo)
    assert r.status_code == status
    error = r.get_json()["error"]
    assert error["codigo"] == codigo
    assert error["request_id"]
    assert "Traceback" not in r.get_data(as_text=True)

    # health lo refleja sin llamar a la IA
    salud = client.get("/health").get_json()
    assert salud["status"] == "degraded"
    assert salud["checks"]["proveedor"] == f"fallando: {codigo}"
    assert client.get("/metricas").get_json()["ia"]["errores"] == {codigo: 1}


def test_el_proveedor_se_recupera(client, monkeypatch, blanqueo):
    monkeypatch.setenv("MOCK_FALLO", "caido")
    client.post("/analyze", json=blanqueo)
    monkeypatch.delenv("MOCK_FALLO")
    assert client.post("/analyze", json=blanqueo).status_code == 200
    assert client.get("/health").get_json()["status"] == "ok"


def test_sin_alerta_no_depende_del_proveedor(client, monkeypatch, normal):
    monkeypatch.setenv("MOCK_FALLO", "caido")
    assert client.post("/analyze", json=normal).status_code == 200


def test_lote_sigue_sin_explicaciones(client, monkeypatch):
    monkeypatch.setenv("MOCK_FALLO", "caido")
    r = client.post("/lote", data={"explicar": "3"})
    assert r.status_code == 200
    body = r.get_json()
    assert body["error_ia"] == "ia_no_disponible"
    assert body["alertas"] > 0
    assert not any("explicacion" in a for a in body["alertas_top"])


def test_error_inesperado_da_500_generico(client, monkeypatch, blanqueo):
    def roto(*args):
        raise KeyError("columna_secreta")

    monkeypatch.setattr(analisis, "analizar", roto)
    r = client.post("/analyze", json=blanqueo)
    assert r.status_code == 500
    error = r.get_json()["error"]
    assert error == {"codigo": "error_interno", "mensaje": "Error interno", "request_id": error["request_id"]}
    assert "columna_secreta" not in r.get_data(as_text=True)


def test_logs_sin_cuentas(client, caplog, blanqueo):
    blanqueo["cuenta_origen"] = "CUENTA-SECRETA-123"
    with caplog.at_level("INFO"):
        r = client.post("/analyze", json=blanqueo)
    assert r.status_code == 200
    request_id = r.get_json()["request_id"]
    assert f"request_id={request_id}" in caplog.text
    assert "CUENTA-SECRETA-123" not in caplog.text


def test_timeout_real_del_borde(monkeypatch, blanqueo):
    """El borde deja de esperar aunque la llamada siga."""
    import pandas as pd

    from servicio.errores import IATimeout

    monkeypatch.setenv("MOCK_FALLO", "lento")
    fila = pd.Series({**blanqueo, "blanqueo_previo_origen": 0, "blanqueo_previo_destino": 0})
    with pytest.raises(IATimeout):
        ia.explicar_alerta("mock", fila, 0.9, timeout=0.05)


def test_config_por_defecto(monkeypatch):
    for variable in ["PROVEEDOR_IA", "TIMEOUT_IA", "LOG_LEVEL"]:
        monkeypatch.delenv(variable, raising=False)
    # vacia como queda si se copia el .env.example sin rellenar
    monkeypatch.setenv("MODELO_PATH", "")
    from servicio.config import leer_config

    config = leer_config()
    assert config.proveedor == "mock"
    assert config.modelo_path.name == "modelo.joblib"


def test_config_hf_sin_token_falla_al_arrancar(monkeypatch):
    monkeypatch.delenv("HF_TOKEN", raising=False)
    with pytest.raises(RuntimeError, match="HF_TOKEN"):
        comprobar_config(Config(proveedor="hf"))


@pytest.mark.parametrize("config", [Config(proveedor="openai"), Config(timeout_ia=0), Config(log_level="MUCHO")])
def test_config_mal(config):
    with pytest.raises(RuntimeError):
        comprobar_config(config)


def test_leer_config_de_entorno(monkeypatch):
    monkeypatch.setenv("PROVEEDOR_IA", "HF")
    monkeypatch.setenv("HF_TOKEN", "token-de-prueba")
    monkeypatch.setenv("TIMEOUT_IA", "5")
    from servicio.config import leer_config

    config = leer_config()
    assert config.proveedor == "hf"
    assert config.timeout_ia == 5.0


def test_crear_app_hf_sin_token(monkeypatch):
    monkeypatch.setenv("PROVEEDOR_IA", "hf")
    monkeypatch.delenv("HF_TOKEN", raising=False)
    with pytest.raises(RuntimeError):
        crear_app()


def test_varias_siguen_sin_explicaciones(client, monkeypatch, blanqueo, normal):
    monkeypatch.setenv("MOCK_FALLO", "caido")
    r = client.post("/analyze/varias", json={"transacciones": [blanqueo, normal]})
    # la prediccion vale aunque el LLM este caido
    assert r.status_code == 200
    body = r.get_json()
    assert body["alertas"] == 1
    assert body["error_ia"] == "ia_no_disponible"
