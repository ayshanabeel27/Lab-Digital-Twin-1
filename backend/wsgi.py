"""Entry point for Gunicorn and the flask CLI:
    gunicorn --workers 2 --bind 127.0.0.1:5000 wsgi:app
    flask --app wsgi run --debug
"""
from app import create_app

app = create_app()
