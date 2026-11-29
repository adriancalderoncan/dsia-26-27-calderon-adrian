"""Punto de entrada para gunicorn (gunicorn --chdir proyecto_iii wsgi:app)."""

from servicio.app import crear_app

app = crear_app()
