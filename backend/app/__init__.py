"""Flask application factory for the Smart Computer Lab Digital Twin."""
import logging

from flask import Flask, jsonify
from flask_cors import CORS

from .config import Config


def create_app(config_class=Config):
    app = Flask(__name__)
    app.config.from_object(config_class)
    if not app.config.get("SECRET_KEY"):
        raise RuntimeError("SECRET_KEY is not set. Copy backend/.env.example to backend/.env and fill it in.")
    if not app.config.get("SQLALCHEMY_DATABASE_URI"):
        raise RuntimeError("DATABASE_URL is not set. Copy backend/.env.example to backend/.env and fill it in.")

    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    logging.getLogger("alembic").setLevel(logging.WARNING)

    from . import models  # noqa: F401  (register tables for Alembic)
    from .errors import register_error_handlers
    from .extensions import db, limiter, migrate

    db.init_app(app)
    migrate.init_app(app, db)
    limiter.init_app(app)
    if app.config["CORS_ORIGINS"]:
        CORS(app, resources={r"/api/*": {"origins": app.config["CORS_ORIGINS"]}}, supports_credentials=True)
    register_error_handlers(app)

    from .routes import agents, analytics, auth, computers, dashboard, sensors

    for module in (auth, computers, agents, sensors, dashboard, analytics):
        app.register_blueprint(module.bp)

    @app.get("/api/health")
    def health():
        """Liveness check for Nginx/systemd; also confirms the database answers."""
        db.session.execute(db.text("SELECT 1"))
        return jsonify({"status": "ok"})

    from .cli import register_cli

    register_cli(app)
    return app
