import json

import pytest

from servicio.app import crear_app

from conftest import CABECERA, MODELO_REAL, MUESTRA_REAL, fila

CAMPOS_ANALYZE = {"request_id", "probabilidad", "alerta", "umbral", "explicacion", "proveedor", "version",
                  "previas_origen", "previas_destino", "blanqueo_previo_origen", "blanqueo_previo_destino"}


def test_health_ok(client):
    r = client.get("/health")
    assert r.status_code == 200
    body = r.get_json()
    assert body["status"] == "ok"
    assert body["checks"] == {"modelo": "ok", "muestra": "ok", "proveedor": "mock"}
    assert "X-Request-ID" in r.headers


def test_health_degraded_sin_modelo(config, tmp_path):
    config.modelo_path = tmp_path / "no_existe.joblib"
    client = crear_app(config).test_client()
    r = client.get("/health")
    # sin modelo el servicio no sirve, 503 para que Render no de por bueno el deploy
    assert r.status_code == 503
    assert r.get_json()["status"] == "degraded"
    assert r.get_json()["checks"]["modelo"].startswith("falta")


def test_sin_modelo_analyze_da_503(config, tmp_path, blanqueo):
    config.modelo_path = tmp_path / "no_existe.joblib"
    r = crear_app(config).test_client().post("/analyze", json=blanqueo)
    assert r.status_code == 503
    assert r.get_json()["error"]["codigo"] == "no_disponible"


def test_sin_muestra(config, tmp_path):
    config.muestra_path = tmp_path / "no_existe.csv"
    client = crear_app(config).test_client()
    salud = client.get("/health")
    assert salud.status_code == 503
    assert salud.get_json()["status"] == "degraded"
    assert client.get("/muestra").status_code == 503
    assert client.post("/lote").status_code == 503


def test_analyze_contrato_con_alerta(client, blanqueo):
    r = client.post("/analyze", json=blanqueo)
    assert r.status_code == 200
    body = r.get_json()
    assert CAMPOS_ANALYZE <= body.keys()
    assert body["alerta"] is True
    assert body["proveedor"] == "mock"
    assert body["explicacion"]["proveedor"] == "mock"
    assert body["explicacion"]["texto"].startswith("[mock]")
    assert body["explicacion"]["latencia_ms"] >= 0


def test_analyze_sin_alerta_no_explica(client, normal):
    body = client.post("/analyze", json=normal).get_json()
    assert body["alerta"] is False
    assert body["explicacion"] is None


def test_analyze_explicar_false(client, blanqueo):
    blanqueo["explicar"] = False
    body = client.post("/analyze", json=blanqueo).get_json()
    assert body["alerta"] is True
    assert body["explicacion"] is None


@pytest.mark.parametrize("cuerpo", [{}, {"fecha": "2022/09/01 10:00"}])
def test_analyze_entrada_mal(client, cuerpo):
    r = client.post("/analyze", json=cuerpo)
    assert r.status_code == 400
    error = r.get_json()["error"]
    assert error["codigo"] == "entrada_invalida"
    assert error["request_id"]


def test_analyze_sin_json(client):
    r = client.post("/analyze", data="esto no es json", content_type="text/plain")
    assert r.status_code == 400


def test_analyze_explicar_mal(client, blanqueo):
    blanqueo["explicar"] = "si"
    assert client.post("/analyze", json=blanqueo).status_code == 400


def test_varias_con_alerta_y_sin_alerta(client, blanqueo, normal):
    blanqueo["es_blanqueo"] = 1
    normal["es_blanqueo"] = 0
    r = client.post("/analyze/varias", json={"transacciones": [normal, blanqueo], "explicar": 3})
    assert r.status_code == 200
    body = r.get_json()
    assert body["transacciones"] == 2
    assert body["alertas"] == 1
    # se devuelven en el mismo orden en el que se mandan
    assert [x["alerta"] for x in body["resultados"]] == [False, True]
    assert body["resultados"][1]["explicacion"]["texto"].startswith("[mock]")
    assert "explicacion" not in body["resultados"][0]
    assert body["evaluacion"]["blanqueo_detectado"] == 1


def test_varias_sin_etiqueta_no_evalua(client, blanqueo, normal):
    body = client.post("/analyze/varias", json={"transacciones": [blanqueo, normal], "explicar": 0}).get_json()
    assert body["evaluacion"] is None
    assert "explicacion" not in body["resultados"][0]


def test_varias_cuentan_en_metricas(client, blanqueo, normal):
    client.post("/analyze/varias", json={"transacciones": [blanqueo, normal]})
    m = client.get("/metricas").get_json()
    assert m["transacciones_analizadas"] == 2
    assert m["lotes"][0]["origen"] == "selección"
    assert client.get("/alertas").get_json()["alertas"][0]["origen"] == "selección"


@pytest.mark.parametrize("cuerpo", [None, {}, {"transacciones": "hola"}, {"transacciones": []},
                                    {"transacciones": [{}]}, {"transacciones": [{"fecha": "x"}] * 51}])
def test_varias_entrada_mal(client, cuerpo):
    r = client.post("/analyze/varias", json=cuerpo)
    assert r.status_code == 400
    assert r.get_json()["error"]["codigo"] == "entrada_invalida"


def test_varias_dice_cual_esta_mal(client, blanqueo, normal):
    del normal["fecha"]
    r = client.post("/analyze/varias", json={"transacciones": [blanqueo, normal]})
    assert r.get_json()["error"]["mensaje"].startswith("Transacción 2")


def test_lote_con_la_muestra(client):
    r = client.post("/lote", data={"explicar": "2"})
    assert r.status_code == 200
    body = r.get_json()
    assert body["origen"] == "muestra.csv"
    assert body["transacciones"] == 120
    assert body["alertas"] > 0
    assert body["evaluacion"]["f1"] > 0.5
    assert body["error_ia"] is None
    explicadas = [a for a in body["alertas_top"] if "explicacion" in a]
    assert len(explicadas) == 2


def test_lote_con_fichero(client, tmp_path):
    import io

    filas = [",".join(str(v) for v in fila(i, i % 2 == 0)[:-1]) for i in range(10)]
    csv = ",".join(CABECERA[:-1]) + "\n" + "\n".join(filas) + "\n"
    r = client.post("/lote", data={"fichero": (io.BytesIO(csv.encode()), "lote.csv"), "explicar": "0"},
                    content_type="multipart/form-data")
    assert r.status_code == 200
    body = r.get_json()
    assert body["origen"] == "lote.csv"
    assert body["transacciones"] == 10
    # sin la columna Is Laundering no se puede evaluar
    assert body["evaluacion"] is None


@pytest.mark.parametrize("nombre,contenido", [
    ("lote.txt", b"hola"),
    ("lote.csv", b"a,b\n1,2\n"),
    ("lote.csv", b""),
])
def test_lote_fichero_mal(client, nombre, contenido):
    import io

    r = client.post("/lote", data={"fichero": (io.BytesIO(contenido), nombre)},
                    content_type="multipart/form-data")
    assert r.status_code == 400
    assert r.get_json()["error"]["codigo"] == "entrada_invalida"


@pytest.mark.parametrize("explicar", ["-1", "11", "tres"])
def test_lote_explicar_mal(client, explicar):
    assert client.post("/lote", data={"explicar": explicar}).status_code == 400


def test_muestra(client):
    body = client.get("/muestra?n=5&solo_blanqueo=1").get_json()
    assert len(body["transacciones"]) == 5
    assert all(t["es_blanqueo"] == 1 for t in body["transacciones"])


def test_metricas_y_alertas(client, blanqueo, normal):
    client.post("/analyze", json=blanqueo)
    client.post("/analyze", json=normal)
    client.post("/analyze", json={})
    m = client.get("/metricas").get_json()
    assert m["transacciones_analizadas"] == 2
    assert m["alertas"] == 1
    assert m["tasa_alertas"] == 0.5
    assert m["peticiones"]["/analyze"] == 3
    assert m["codigos_http"]["400"] == 1
    assert m["ia"]["llamadas"] == 1
    assert m["ia"]["latencia"]["n"] == 1
    assert m["modelo"]["umbral"] == 0.5
    alertas = client.get("/alertas").get_json()["alertas"]
    assert len(alertas) == 1
    assert alertas[0]["origen"] == "analyze"


def test_logs(client, blanqueo):
    client.post("/analyze", json=blanqueo)
    lineas = client.get("/logs?n=200").get_json()["lineas"]
    assert any("analyze_ok" in linea for linea in lineas)


def test_dashboard(client):
    r = client.get("/")
    assert r.status_code == 200
    assert b"Detector de blanqueo" in r.data
    assert client.get("/static/dashboard.js").status_code == 200


def test_ruta_que_no_existe(client):
    r = client.get("/no_existe")
    assert r.status_code == 404
    assert r.get_json()["error"]["codigo"] == "not_found"


def test_etiqueta_actualiza_historial(client, config, normal):
    antes = client.post("/analyze", json=normal).get_json()
    assert antes["blanqueo_previo_origen"] == 0
    r = client.post("/etiquetas", json={**normal, "es_blanqueo": 1})
    assert r.status_code == 200
    assert r.get_json()["blanqueo_previo_origen"] == 1
    despues = client.post("/analyze", json=normal).get_json()
    assert despues["blanqueo_previo_origen"] == 1
    assert despues["previas_origen"] == antes["previas_origen"] + 1
    assert client.get("/metricas").get_json()["etiquetas_confirmadas"] == 1

    # se guarda en el jsonl y al reiniciar se vuelve a cargar
    lineas = config.etiquetas_path.read_text(encoding="utf-8").splitlines()
    assert json.loads(lineas[0])["es_blanqueo"] == 1
    otra = crear_app(config).test_client()
    assert otra.post("/analyze", json=normal).get_json()["blanqueo_previo_origen"] == 1


def test_etiqueta_no_blanqueo(client, normal):
    body = client.post("/etiquetas", json={**normal, "es_blanqueo": 0}).get_json()
    assert body["blanqueo_previo_origen"] == 0
    assert body["previas_origen"] == 1


def test_etiqueta_repetida_da_409(client, config, normal):
    assert client.post("/etiquetas", json={**normal, "es_blanqueo": 1}).status_code == 200
    # ni la misma ni la contraria, el historial solo suma una vez
    for valor in [1, 0]:
        r = client.post("/etiquetas", json={**normal, "es_blanqueo": valor})
        assert r.status_code == 409
        assert r.get_json()["error"]["codigo"] == "ya_confirmada"
    assert client.post("/analyze", json=normal).get_json()["blanqueo_previo_origen"] == 1
    assert len(config.etiquetas_path.read_text(encoding="utf-8").splitlines()) == 1


def test_alertas_dicen_si_estan_confirmadas(client, blanqueo):
    client.post("/analyze", json=blanqueo)
    assert client.get("/alertas").get_json()["alertas"][0]["confirmada"] is False
    client.post("/etiquetas", json={**blanqueo, "es_blanqueo": 1})
    assert client.get("/alertas").get_json()["alertas"][0]["confirmada"] is True


def test_etiquetas_repetidas_en_el_fichero_cuentan_una_vez(config, normal):
    config.etiquetas_path.parent.mkdir(parents=True)
    linea = json.dumps({**normal, "es_blanqueo": 1})
    config.etiquetas_path.write_text(linea + "\n" + linea + "\n", encoding="utf-8")
    client = crear_app(config).test_client()
    assert client.post("/analyze", json=normal).get_json()["blanqueo_previo_origen"] == 1


@pytest.mark.parametrize("valor", [None, 2, "1", 1.0])
def test_etiqueta_mal(client, normal, valor):
    datos = {**normal, "es_blanqueo": valor}
    assert client.post("/etiquetas", json=datos).status_code == 400


def test_etiquetas_guardadas_mal_se_saltan(config, normal):
    config.etiquetas_path.parent.mkdir(parents=True)
    linea_buena = json.dumps({**normal, "es_blanqueo": 1})
    config.etiquetas_path.write_text("esto no es json\n{}\n" + linea_buena + "\n", encoding="utf-8")
    client = crear_app(config).test_client()
    assert client.post("/analyze", json=normal).get_json()["blanqueo_previo_origen"] == 1


@pytest.mark.integration
@pytest.mark.skipif(not MODELO_REAL.exists(), reason="falta el modelo del Proyecto II")
def test_modelo_real_con_la_muestra(monkeypatch, tmp_path):
    """La API con el modelo y la muestra de verdad da lo mismo que el pipeline del Proyecto II."""
    monkeypatch.delenv("MOCK_FALLO", raising=False)
    from servicio.config import Config

    client = crear_app(Config(modelo_path=MODELO_REAL, muestra_path=MUESTRA_REAL,
                              etiquetas_path=tmp_path / "etiquetas.jsonl")).test_client()
    assert client.get("/health").get_json()["status"] == "ok"
    body = client.post("/lote", data={"explicar": "1"}).get_json()
    assert body["transacciones"] == 5000
    assert body["alertas"] == 78
    assert body["evaluacion"]["blanqueo_detectado"] == 74
    transaccion = client.get("/muestra?n=1").get_json()["transacciones"][0]
    assert 0 <= client.post("/analyze", json=transaccion).get_json()["probabilidad"] <= 1
