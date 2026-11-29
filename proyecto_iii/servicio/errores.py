"""Errores del servicio. Cada uno lleva su código HTTP y el mensaje que ve el cliente."""


class ErrorServicio(Exception):
    """Error base. El detalle va al log y el mensaje es lo que se devuelve."""

    codigo_http = 500
    codigo = "error_interno"
    mensaje = "Error interno"

    def __init__(self, detalle: str = ""):
        super().__init__(detalle or self.mensaje)
        self.detalle = detalle


class EntradaInvalida(ErrorServicio):
    codigo_http = 400
    codigo = "entrada_invalida"

    def __init__(self, detalle: str):
        super().__init__(detalle)
        # aqui el detalle si se puede ensenar porque dice que esta mal en la peticion
        self.mensaje = detalle


class YaConfirmada(ErrorServicio):
    codigo_http = 409
    codigo = "ya_confirmada"
    mensaje = "Esta transacción ya está etiquetada"


class NoDisponible(ErrorServicio):
    codigo_http = 503
    codigo = "no_disponible"
    mensaje = "El modelo o los datos no están disponibles"


class IAError(ErrorServicio):
    codigo_http = 502
    codigo = "ia_error"
    mensaje = "El proveedor de IA ha devuelto un error"


class IANoDisponible(ErrorServicio):
    codigo_http = 503
    codigo = "ia_no_disponible"
    mensaje = "El proveedor de IA no está disponible"


class IATimeout(ErrorServicio):
    codigo_http = 504
    codigo = "ia_timeout"
    mensaje = "El proveedor de IA no ha respondido a tiempo"
