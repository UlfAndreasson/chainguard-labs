"""Software Supply Chain Dashboard."""

from __future__ import annotations

import calendar
from datetime import UTC, datetime

from dateutil import parser as date_parser
from flask import Flask, jsonify, render_template, request

from . import inventory

__version__ = "0.1.0"


def validate_date(value: object, fmt: str | None = None, dayfirst: bool = False) -> tuple[dict, int]:
    """Validate a date string. Returns (payload, http_status)."""
    if not isinstance(value, str) or not value.strip():
        return {"valid": False, "error": "Field 'date' is required and must be a non-empty string."}, 400

    value = value.strip()
    try:
        if fmt:
            parsed = datetime.strptime(value, fmt)
        else:
            parsed = date_parser.parse(value, dayfirst=dayfirst)
    except (ValueError, OverflowError, date_parser.ParserError) as exc:
        return {"valid": False, "input": value, "format": fmt, "error": str(exc)}, 200

    return {
        "valid": True,
        "input": value,
        "format": fmt,
        "iso": parsed.isoformat(),
        "date": parsed.date().isoformat(),
        "weekday": calendar.day_name[parsed.weekday()],
        "day_of_year": parsed.timetuple().tm_yday,
        "iso_week": parsed.isocalendar().week,
        "is_leap_year": calendar.isleap(parsed.year),
        "timezone_aware": parsed.tzinfo is not None,
    }, 200


def create_app() -> Flask:
    app = Flask(__name__)
    app.json.sort_keys = False

    @app.get("/")
    def dashboard():
        return render_template(
            "dashboard.html",
            runtime=inventory.runtime_info(),
            packages=inventory.installed_packages(),
            graph=inventory.dependency_graph(),
            registry=inventory.package_registry(),
            version=__version__,
        )

    @app.get("/health")
    def health():
        return jsonify(status="ok", version=__version__, timestamp=datetime.now(UTC).isoformat())

    @app.get("/api/runtime")
    def api_runtime():
        return jsonify(inventory.runtime_info())

    @app.get("/api/packages")
    def api_packages():
        return jsonify(inventory.installed_packages())

    @app.get("/api/dependencies")
    def api_dependencies():
        return jsonify(inventory.dependency_graph())

    @app.get("/api/registry")
    def api_registry():
        return jsonify(inventory.package_registry())

    @app.route("/api/validate-date", methods=["GET", "POST"])
    def api_validate_date():
        if request.method == "POST":
            body = request.get_json(silent=True)
            if not isinstance(body, dict):
                return jsonify(valid=False, error="Request body must be a JSON object."), 400
        else:
            body = request.args
        dayfirst = str(body.get("dayfirst", "")).lower() in ("1", "true", "yes")
        payload, status = validate_date(body.get("date"), body.get("format") or None, dayfirst)
        return jsonify(payload), status

    @app.errorhandler(404)
    def not_found(_):
        return jsonify(error="Not found"), 404

    @app.errorhandler(405)
    def method_not_allowed(_):
        return jsonify(error="Method not allowed"), 405

    return app
