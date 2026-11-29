from types import SimpleNamespace

import huggingface_hub
import pytest

from aml import hf_client
from aml.hf_client import ErrorTransitorio, HFClientError, crear_prompt, explicar, explicar_con_reintentos


class ClienteFalso:
    """Hace de InferenceClient para no llamar a internet."""

    def __init__(self, api_key, provider, timeout):
        self.api_key = api_key

    def chat_completion(self, messages, model, max_tokens):
        mensaje = SimpleNamespace(content=f" respuesta de {model} ")
        return SimpleNamespace(choices=[SimpleNamespace(message=mensaje)])


class ClienteQueFalla(ClienteFalso):
    def chat_completion(self, messages, model, max_tokens):
        raise TimeoutError("tarda demasiado")


def test_mock_devuelve_explicacion():
    respuesta = explicar("mock", "Hola DSIA")
    assert respuesta.proveedor == "mock"
    assert respuesta.modelo is None
    assert respuesta.texto.startswith("[mock] Hola")


def test_proveedor_desconocido():
    with pytest.raises(HFClientError, match="no soportado"):
        explicar("otro", "hola")


def test_hf_sin_token(monkeypatch):
    monkeypatch.delenv("HF_TOKEN", raising=False)
    with pytest.raises(HFClientError, match="HF_TOKEN"):
        explicar("hf", "hola")


def test_hf_con_cliente_falso(monkeypatch):
    monkeypatch.setenv("HF_TOKEN", "hf_falso")
    monkeypatch.delenv("HF_MODEL", raising=False)
    monkeypatch.setattr(huggingface_hub, "InferenceClient", ClienteFalso)

    respuesta = explicar("hf", "hola")

    assert respuesta.proveedor == "hf"
    assert respuesta.modelo == hf_client.MODELO_HF
    assert respuesta.texto == f"respuesta de {hf_client.MODELO_HF}"


def test_hf_timeout_es_transitorio(monkeypatch):
    monkeypatch.setenv("HF_TOKEN", "hf_falso")
    monkeypatch.setattr(huggingface_hub, "InferenceClient", ClienteQueFalla)
    with pytest.raises(ErrorTransitorio):
        explicar("hf", "hola")


@pytest.mark.parametrize("codigo, mensaje", [(400, "modelo"), (401, "token"), (402, "credito"), (404, "modelo")])
def test_hf_errores_que_no_se_reintentan(monkeypatch, codigo, mensaje):
    class ClienteConError(ClienteFalso):
        def chat_completion(self, messages, model, max_tokens):
            error = RuntimeError("fallo")
            error.response = SimpleNamespace(status_code=codigo)
            raise error

    monkeypatch.setenv("HF_TOKEN", "hf_falso")
    monkeypatch.setattr(huggingface_hub, "InferenceClient", ClienteConError)
    with pytest.raises(HFClientError, match=mensaje) as error:
        explicar("hf", "hola")
    assert not isinstance(error.value, ErrorTransitorio)


def test_reintenta_y_recupera(monkeypatch):
    llamadas = []

    def falla_una_vez(proveedor, prompt, modelo=None):
        llamadas.append(1)
        if len(llamadas) == 1:
            raise ErrorTransitorio("fallo de prueba")
        return hf_client.Explicacion("mock", None, "ok")

    monkeypatch.setattr(hf_client, "explicar", falla_una_vez)
    monkeypatch.setattr(hf_client, "ESPERA_SEGUNDOS", 0)

    assert explicar_con_reintentos("mock", "hola").texto == "ok"
    assert len(llamadas) == 2


def test_no_reintenta_errores_de_configuracion(monkeypatch):
    monkeypatch.delenv("HF_TOKEN", raising=False)
    with pytest.raises(HFClientError):
        explicar_con_reintentos("hf", "hola")


def test_agota_los_reintentos(monkeypatch):
    monkeypatch.setenv("HF_TOKEN", "hf_falso")
    monkeypatch.setattr(huggingface_hub, "InferenceClient", ClienteQueFalla)
    monkeypatch.setattr(hf_client, "ESPERA_SEGUNDOS", 0)
    with pytest.raises(ErrorTransitorio):
        explicar_con_reintentos("hf", "hola")


def test_crear_prompt_no_lleva_las_cuentas(transacciones):
    fila = transacciones.iloc[0]
    prompt = crear_prompt(fila, 0.87)

    assert "0.87" in prompt
    assert "ACH" in prompt
    assert fila["cuenta_origen"] not in prompt


def test_crear_prompt_con_blanqueo_previo(transacciones):
    fila = transacciones.iloc[0].copy()
    fila["blanqueo_previo_origen"] = 3

    assert "cuenta de origen 3" in crear_prompt(fila, 0.5)


def test_main_mock(capsys):
    assert hf_client.main(["--proveedor", "mock", "--prompt", "hola"]) == 0
    assert "[mock]" in capsys.readouterr().out


def test_main_hf_sin_token(monkeypatch, capsys):
    monkeypatch.delenv("HF_TOKEN", raising=False)
    assert hf_client.main(["--proveedor", "hf", "--prompt", "hola"]) == 1
    assert "ERROR" in capsys.readouterr().out
