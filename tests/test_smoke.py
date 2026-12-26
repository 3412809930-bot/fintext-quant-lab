"""S0 smoke test: package import + basic environment sanity."""

import sys


def test_python_version():
    assert sys.version_info >= (3, 11)


def test_package_import():
    import fintext_quant

    assert fintext_quant.__version__ == "0.3.0"
