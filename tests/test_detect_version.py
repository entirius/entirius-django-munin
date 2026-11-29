# This Source Code Form is subject to the terms of the Mozilla Public
# License, v. 2.0. If a copy of the MPL was not distributed with this
# file, You can obtain one at https://mozilla.org/MPL/2.0/.

"""detect_version against distributions laid out on disk: regular, unrelated name, editable, none."""

import importlib
import importlib.metadata
import json
import sys
from pathlib import Path

import pytest
from django.apps import AppConfig

from django_munin import introspection
from django_munin.introspection import detect_version


def _clear_caches() -> None:
    introspection._distributions_by_package.cache_clear()
    introspection._editable_roots.cache_clear()


def _install(site: Path, dist: str, version: str, files: list[str], direct_url: dict | None = None) -> None:
    """Write the dist-info an installer leaves behind: METADATA, RECORD and, for an editable install, direct_url.json."""
    info = site / f"{dist.replace('-', '_')}-{version}.dist-info"
    info.mkdir(parents=True)
    (info / "METADATA").write_text(f"Metadata-Version: 2.1\nName: {dist}\nVersion: {version}\n")
    (info / "RECORD").write_text("".join(f"{path},,\n" for path in files))
    if direct_url:
        (info / "direct_url.json").write_text(json.dumps(direct_url))


def _package(root: Path, name: str, body: str = "") -> None:
    (root / name).mkdir(parents=True)
    (root / name / "__init__.py").write_text(body)


def _app(name: str) -> AppConfig:
    return AppConfig(name, importlib.import_module(name))


@pytest.fixture
def site(tmp_path, monkeypatch):
    """A site directory on sys.path; probe modules and metadata caches are dropped afterwards."""
    site_dir = tmp_path / "site-packages"
    site_dir.mkdir()
    monkeypatch.syspath_prepend(str(site_dir))
    _clear_caches()
    yield site_dir
    _clear_caches()
    for name in [mod for mod in sys.modules if mod.startswith("munin_probe_")]:
        del sys.modules[name]


def test_version_attribute_wins_over_metadata(site):
    """A module that sets __version__ reports it, also when its distribution says otherwise (a mounted clone)."""
    _package(site, "munin_probe_attr", '__version__ = "9.9.9"\n')
    _install(site, "entirius-munin-probe-attr", "1.0.0", ["munin_probe_attr/__init__.py"])

    assert detect_version(_app("munin_probe_attr")) == "9.9.9"


def test_platform_distribution_name(site):
    """No __version__, distribution `entirius-<import name>`: the version comes from its metadata."""
    _package(site, "munin_probe_pim")
    _install(site, "entirius-munin-probe-pim", "3.10.0", ["munin_probe_pim/__init__.py"])

    assert detect_version(_app("munin_probe_pim")) == "3.10.0"


def test_unrelated_distribution_name(site):
    """The distribution name follows no pattern of the import name."""
    _package(site, "munin_probe_lookup")
    _install(site, "acme-matching-toolkit", "0.4.1", ["munin_probe_lookup/__init__.py"])

    assert detect_version(_app("munin_probe_lookup")) == "0.4.1"


def test_no_distribution_is_empty(site):
    """A source tree that was never installed: empty string, no exception."""
    _package(site, "munin_probe_orphan")

    assert detect_version(_app("munin_probe_orphan")) == ""


def test_editable_install(site, tmp_path, monkeypatch):
    """Editable install: RECORD lists only the .pth, direct_url.json points at the project directory."""
    project = tmp_path / "clones" / "entirius-munin-probe-dp"
    _package(project / "src", "munin_probe_dp")
    monkeypatch.syspath_prepend(str(project / "src"))  # what the .pth does at interpreter start
    _install(
        site,
        "entirius-munin-probe-dp",
        "2.2.0",
        ["_entirius_munin_probe_dp.pth"],
        direct_url={"url": project.as_uri(), "dir_info": {"editable": True}},
    )

    assert detect_version(_app("munin_probe_dp")) == "2.2.0"


def test_editable_install_most_specific_project_wins(site, tmp_path, monkeypatch):
    """An editable project inside another editable project's directory owns its own modules."""
    outer = tmp_path / "service"
    inner = outer / "repos" / "entirius-munin-probe-inner"
    _package(inner / "src", "munin_probe_inner")
    monkeypatch.syspath_prepend(str(inner / "src"))
    for dist, version, root in (
        ("entirius-service-probe", "4.0.0", outer),
        ("entirius-munin-probe-inner", "0.3.0", inner),
    ):
        _install(
            site, dist, version, [f"_{dist}.pth"], direct_url={"url": root.as_uri(), "dir_info": {"editable": True}}
        )

    assert detect_version(_app("munin_probe_inner")) == "0.3.0"


def test_metadata_scanned_once_per_process(site, monkeypatch):
    """Detection of many modules reads the installed distributions once, not once per module."""
    calls = []
    scan = importlib.metadata.packages_distributions
    monkeypatch.setattr(
        "django_munin.introspection.importlib.metadata.packages_distributions", lambda: calls.append(1) or scan()
    )
    for name in ("munin_probe_one", "munin_probe_two"):
        _package(site, name)
        _install(site, f"entirius-{name.replace('_', '-')}", "1.0.0", [f"{name}/__init__.py"])

    assert [detect_version(_app(name)) for name in ("munin_probe_one", "munin_probe_two")] == ["1.0.0", "1.0.0"]
    assert len(calls) == 1
