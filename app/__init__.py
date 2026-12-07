"""Creates the Flask application."""
from flask import Flask

from . import config, db, deadline
from .api import bp as api_blueprint
from .ui import ui as ui_blueprint


def create_app(test_config=None):
    app = Flask(__name__)
    app.config["SECRET_KEY"] = config.FLASK_SECRET_KEY
    app.config["DATABASE_PATH"] = config.DATABASE_PATH
    app.config["MAX_CONTENT_LENGTH"] = 64 * 1024     # refuse request bodies bigger than 64 KB
    app.json.sort_keys = False                       # keep JSON fields in a natural order
    app.config["HOLIDAYS_PATH"] = deadline.HOLIDAYS_FILE        # the clearance calendar (R6); tests point these elsewhere
    app.config["PERIOD_PATH"] = deadline.PERIOD_FILE
    app.config["CLEARANCE_TODAY"] = None                        # tests can pin "today"; normally the real date in the Philippines
    if test_config:
        app.config.update(test_config)

    db.init_db(app.config["DATABASE_PATH"])          # make sure every table exists
    app.register_blueprint(api_blueprint)
    app.register_blueprint(ui_blueprint)
    return app