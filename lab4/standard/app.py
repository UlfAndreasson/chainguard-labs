"""Entry point: `uv run app.py`."""

import os

from dashboard import create_app

app = create_app()

if __name__ == "__main__":
    host = os.environ.get("APP_HOST", "127.0.0.1")
    app.run(host=host, port=8080)
