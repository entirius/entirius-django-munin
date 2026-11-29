# This Source Code Form is subject to the terms of the Mozilla Public
# License, v. 2.0. If a copy of the MPL was not distributed with this
# file, You can obtain one at https://mozilla.org/MPL/2.0/.

"""Module structure introspection — pure functions that detect capabilities from AppConfig."""

import functools
import importlib
import importlib.metadata
import json
import pkgutil
from pathlib import Path
from urllib.parse import urlparse
from urllib.request import url2pathname

from django.apps import AppConfig
from django.contrib import admin
from django.db import models


def detect_has_models(app: AppConfig) -> bool:
    return len(list(app.get_models())) > 0


def detect_has_api(app: AppConfig) -> bool:
    try:
        urls_module = importlib.import_module(f"{app.name}.urls")
        return bool(getattr(urls_module, "urlpatterns", []))
    except (ImportError, Exception):
        return False


def detect_has_admin_api(app: AppConfig) -> bool:
    for suffix in ("api.v2.urls", "api.admin.urls"):
        try:
            urls_module = importlib.import_module(f"{app.name}.{suffix}")
            if getattr(urls_module, "urlpatterns", []):
                return True
        except (ImportError, Exception):
            continue
    return False


def detect_has_admin(app: AppConfig) -> bool:
    try:
        importlib.import_module(f"{app.name}.admin")
    except (ImportError, Exception):
        return False
    return any(model._meta.app_label == app.label for model in admin.site._registry)


def detect_has_management_commands(app: AppConfig) -> bool:
    try:
        commands_pkg = importlib.import_module(f"{app.name}.management.commands")
        return any(True for _ in pkgutil.iter_modules(commands_pkg.__path__))
    except (ImportError, Exception):
        return False


def detect_has_channels(app: AppConfig) -> bool:
    for model in app.get_models():
        has_idx = False
        has_language_rel = False
        for field in model._meta.get_fields():
            if isinstance(field, models.CharField) and field.name == "idx":
                has_idx = True
            if field.name in ("languages", "default_language"):
                has_language_rel = True
        if has_idx and has_language_rel:
            return True
    return False


def detect_has_translations(app: AppConfig) -> bool:
    for model in app.get_models():
        # Check for _t9n JSONField (PIM pattern)
        for field in model._meta.get_fields():
            if isinstance(field, models.JSONField) and field.name.endswith("_t9n"):
                return True
        # Check for T9N model pattern (separate model with FK to parent + FK to Language)
        model_name = model.__name__
        if model_name.upper().endswith("T9N") or model_name.endswith("T9n"):
            fk_fields = [f for f in model._meta.get_fields() if isinstance(f, models.ForeignKey)]
            has_parent_fk = any(f.related_model._meta.app_label == app.label for f in fk_fields if f.related_model)
            has_language_fk = any(f.related_model and f.related_model.__name__ == "Language" for f in fk_fields)
            if has_parent_fk and has_language_fk:
                return True
    return False


def detect_has_fixtures(app: AppConfig) -> bool:
    fixtures_dir = Path(app.path) / "fixtures"
    if not fixtures_dir.is_dir():
        return False
    return any(fixtures_dir.glob("*.yaml")) or any(fixtures_dir.glob("*.json"))


def detect_version(app: AppConfig) -> str:
    """The module's `__version__`, else the version of the installed distribution that ships it, else ""."""
    try:
        mod = importlib.import_module(app.name)
        version = getattr(mod, "__version__", None)
        if version:
            return str(version)
    except (ImportError, Exception):
        pass
    try:
        dist_name = _distribution_name(app)
        # version() returns None when dist-info METADATA has no Version field
        return (importlib.metadata.version(dist_name) or "") if dist_name else ""
    except Exception:  # unknown stays empty: a broken dist-info must not stop discovery
        return ""


def _distribution_name(app: AppConfig) -> str | None:
    """The distribution that installed the app's top-level package: from its RECORD, else an editable project."""
    names = set(_distributions_by_package().get(app.name.partition(".")[0], []))
    if len(names) == 1:
        return names.pop()
    app_path = Path(app.path).resolve()
    return next((name for root, name in _editable_roots() if app_path.is_relative_to(root)), None)


@functools.cache
def _distributions_by_package() -> dict[str, list[str]]:
    # One metadata scan per process: detection runs at discovery (post_migrate, discover_modules), never per request.
    return importlib.metadata.packages_distributions()


@functools.cache
def _editable_roots() -> tuple[tuple[Path, str], ...]:
    """(project directory, distribution name) of every editable install, the most specific directory first."""
    roots = [
        (root, dist.metadata["Name"]) for dist in importlib.metadata.distributions() if (root := _editable_root(dist))
    ]
    return tuple(sorted(roots, key=lambda entry: len(entry[0].parts), reverse=True))


def _editable_root(dist: importlib.metadata.Distribution) -> Path | None:
    """The project directory of an editable install (PEP 610 `direct_url.json`), None for any other install."""
    try:
        direct_url = json.loads(dist.read_text("direct_url.json") or "{}")
    except ValueError:
        return None
    url = urlparse(direct_url.get("url", ""))
    if not direct_url.get("dir_info", {}).get("editable") or url.scheme != "file":
        return None
    return Path(url2pathname(url.path)).resolve()


def introspect_module(app: AppConfig) -> dict:
    """Run all detectors on an AppConfig, return a dict of capabilities."""
    return {
        "label": getattr(app, "verbose_name", app.label),
        "version": detect_version(app),
        "has_models": detect_has_models(app),
        "has_api": detect_has_api(app),
        "has_admin_api": detect_has_admin_api(app),
        "has_admin": detect_has_admin(app),
        "has_management_commands": detect_has_management_commands(app),
        "has_urls": detect_has_api(app),
        "has_channels": detect_has_channels(app),
        "has_translations": detect_has_translations(app),
        "has_fixtures": detect_has_fixtures(app),
    }
