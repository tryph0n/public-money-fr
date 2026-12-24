import importlib
import importlib.util
import pkgutil

import pytest

import core

PACKAGES = [
    "core",
    "core.sources",
    "core.fetch",
    "core.parse",
    "core.tables",
    "core.publish",
    "projects.public_finance",
    "projects.security_means",
    "projects.election_2027",
    "web",
    "web.pages",
]

MODULES = ["core.cli"]

CORE_PACKAGES = ["core"] + [
    module.name for module in pkgutil.walk_packages(core.__path__, "core.") if module.ispkg
]


@pytest.mark.parametrize("name", PACKAGES)
def test_package_has_init_file(name: str) -> None:
    spec = importlib.util.find_spec(name)
    assert spec is not None
    assert spec.origin is not None, f"{name} is a namespace package: __init__.py is missing"
    assert spec.origin.endswith("__init__.py")


@pytest.mark.parametrize("name", MODULES)
def test_module_imports(name: str) -> None:
    assert importlib.import_module(name) is not None


@pytest.mark.parametrize("name", CORE_PACKAGES)
def test_core_package_has_a_docstring(name: str) -> None:
    doc = importlib.import_module(name).__doc__
    assert doc and doc.strip(), f"{name}: __init__.py has no docstring, so its API summary is empty"
