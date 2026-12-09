import os
from dashboard import create_app

app = create_app()
app.add_url_rule("/dashboard", endpoint="dashboard_alias", view_func=app.view_functions["dashboard"])

if __name__ == "__main__":
    app.run(host=os.environ.get("APP_HOST", "127.0.0.1"), port=8080)
