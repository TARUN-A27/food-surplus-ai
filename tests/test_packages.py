import importlib

import pytest


@pytest.mark.parametrize(
    "name", ["intake", "match", "route", "impact", "store", "ui", "data"]
)
def test_package_imports(name):
    importlib.import_module(name)
