import pytest


def pytest_addoption(parser):
    group = parser.getgroup("e2e")
    group.addoption(
        "--e2e",
        action="store_true",
        help="Run the end-to-end tests, which install the function into a kind cluster running Crossplane",
    )
    group.addoption(
        "--e2e-xpkg",
        default=None,
        help="xpkg file for the end-to-end tests to install, instead of building one",
    )


def pytest_configure(config):
    config.addinivalue_line(
        "markers", "e2e: needs a kind cluster running Crossplane; only runs with --e2e"
    )


def pytest_collection_modifyitems(config, items):
    if config.getoption("e2e") or config.getoption("e2e_xpkg"):
        return
    skip = pytest.mark.skip(reason="end-to-end test, run with --e2e")
    for item in items:
        if "e2e" in item.keywords:
            item.add_marker(skip)
