import logging

from servicio.monitor import LogsEnMemoria, Monitor, resumen_latencias


def test_latencias_vacias():
    assert resumen_latencias([]) == {"n": 0, "media_ms": None, "p95_ms": None}


def test_latencias():
    r = resumen_latencias(range(1, 101))
    assert r["n"] == 100
    assert r["media_ms"] == 50.5
    assert r["p95_ms"] == 96


def test_monitor_cuenta():
    m = Monitor("mock")
    m.peticion("/analyze", 200, 10)
    m.peticion("/analyze", 400, 2)
    m.analisis(10, 2)
    m.ia_fallo("ia_timeout")
    r = m.resumen()
    assert r["peticiones"] == {"/analyze": 2}
    assert r["codigos_http"] == {"200": 1, "400": 1}
    assert r["tasa_alertas"] == 0.2
    assert r["ia"]["estado"] == "fallando: ia_timeout"
    m.ia_ok(5)
    assert m.resumen()["ia"]["estado"] == "mock"


def test_logs_en_memoria():
    handler = LogsEnMemoria(maximo=3)
    logger = logging.getLogger("prueba_memoria")
    logger.addHandler(handler)
    logger.setLevel(logging.INFO)
    for i in range(5):
        logger.info("linea %d", i)
    assert handler.ultimas(2) == ["linea 3", "linea 4"]
    assert len(handler.ultimas(10)) == 3
