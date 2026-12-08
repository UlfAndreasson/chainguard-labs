"""Collects runtime, package and registry information for the dashboard."""

from __future__ import annotations

import configparser
import os
import platform
import re
import sys
import tomllib
from importlib import metadata
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
PYPROJECT = PROJECT_ROOT / "pyproject.toml"
DEFAULT_REGISTRY = "https://pypi.org/simple"

_NAME_RE = re.compile(r"^\s*([A-Za-z0-9][A-Za-z0-9._-]*)")


def normalize(name: str) -> str:
    """PEP 503 name normalisation."""
    return re.sub(r"[-_.]+", "-", name).lower()


def _req_name(requirement: str) -> str | None:
    match = _NAME_RE.match(requirement)
    return normalize(match.group(1)) if match else None


def _load_pyproject() -> dict:
    try:
        with PYPROJECT.open("rb") as fh:
            return tomllib.load(fh)
    except (OSError, tomllib.TOMLDecodeError):
        return {}


def runtime_info() -> dict:
    return {
        "python_version": platform.python_version(),
        "python_implementation": platform.python_implementation(),
        "python_executable": sys.executable,
        "os": platform.system(),
        "os_release": platform.release(),
        "platform": platform.platform(),
        "architecture": platform.machine(),
    }


def installed_packages() -> list[dict]:
    seen: dict[str, dict] = {}
    for dist in metadata.distributions():
        name = dist.metadata["Name"]
        if not name:
            continue
        key = normalize(name)
        if key in seen:
            continue
        seen[key] = {
            "name": name,
            "key": key,
            "version": dist.version,
            "summary": dist.metadata.get("Summary") or "",
            "license": dist.metadata.get("License-Expression")
            or dist.metadata.get("License")
            or "",
        }
    return sorted(seen.values(), key=lambda p: p["key"])


def _runtime_requires(dist: metadata.Distribution) -> list[str]:
    """Requirements of a distribution, excluding optional extras."""
    names = []
    for req in dist.requires or []:
        marker = req.split(";", 1)[1] if ";" in req else ""
        if "extra" in marker:
            continue
        name = _req_name(req)
        if name:
            names.append(name)
    return names


def direct_dependency_names() -> list[str]:
    data = _load_pyproject()
    deps = data.get("project", {}).get("dependencies", [])
    return [n for n in (_req_name(d) for d in deps) if n]


def dev_dependency_names() -> list[str]:
    groups = _load_pyproject().get("dependency-groups", {})
    names = []
    for reqs in groups.values():
        for req in reqs:
            if isinstance(req, str) and (name := _req_name(req)):
                names.append(name)
    return names


def dependency_graph() -> dict:
    """Build the dependency tree rooted at the project's direct dependencies."""
    dists = {normalize(d.metadata["Name"]): d for d in metadata.distributions() if d.metadata["Name"]}
    edges = {key: [r for r in _runtime_requires(d)] for key, d in dists.items()}

    def build(key: str, path: tuple[str, ...]) -> dict:
        dist = dists.get(key)
        node = {
            "name": dist.metadata["Name"] if dist else key,
            "version": dist.version if dist else None,
            "installed": dist is not None,
            "children": [],
        }
        if key in path:
            node["cycle"] = True
            return node
        for child in edges.get(key, []):
            node["children"].append(build(child, path + (key,)))
        return node

    direct = direct_dependency_names()
    tree = [build(name, ()) for name in direct]

    transitive: set[str] = set()

    def walk(key: str) -> None:
        for child in edges.get(key, []):
            if child not in transitive and child not in direct:
                transitive.add(child)
                walk(child)

    for name in direct:
        walk(name)

    return {
        "direct": direct,
        "transitive": sorted(transitive),
        "dev": dev_dependency_names(),
        "tree": tree,
    }


def package_registry() -> dict:
    """Determine the package index uv/pip would use, and where it came from."""
    for var in ("UV_DEFAULT_INDEX", "UV_INDEX_URL", "PIP_INDEX_URL"):
        if os.environ.get(var):
            return {"url": os.environ[var], "source": f"environment variable {var}"}

    indexes = _load_pyproject().get("tool", {}).get("uv", {}).get("index", [])
    for index in indexes:
        if index.get("default") and index.get("url"):
            return {"url": index["url"], "source": "pyproject.toml [[tool.uv.index]]"}

    home = Path.home()
    for cfg in (home / ".config/uv/uv.toml", Path("/etc/uv/uv.toml")):
        try:
            with cfg.open("rb") as fh:
                data = tomllib.load(fh)
        except (OSError, tomllib.TOMLDecodeError):
            continue
        for index in data.get("index", []):
            if index.get("default") and index.get("url"):
                return {"url": index["url"], "source": str(cfg)}
        if data.get("index-url"):
            return {"url": data["index-url"], "source": str(cfg)}

    for cfg in (home / ".config/pip/pip.conf", home / ".pip/pip.conf", Path("/etc/pip.conf")):
        parser = configparser.ConfigParser()
        try:
            parser.read(cfg)
        except configparser.Error:
            continue
        if parser.has_option("global", "index-url"):
            return {"url": parser.get("global", "index-url"), "source": str(cfg)}

    return {"url": DEFAULT_REGISTRY, "source": "default (public PyPI)"}
