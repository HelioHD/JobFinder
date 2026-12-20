import os
import tempfile

os.environ["DATA_DIR"] = tempfile.mkdtemp(prefix="jobfinder-tests-")
os.environ["GMAIL_APP_PASSWORD"] = ""


def pytest_addoption(parser):  # noqa: ANN001, ANN201
    parser.addoption("--live", action="store_true", help="also hit the real job sites")


def pytest_collection_modifyitems(config, items):  # noqa: ANN001, ANN201
    import pytest

    if config.getoption("--live"):
        return
    skipLive = pytest.mark.skip(reason="live test: run with --live")
    for item in items:
        if "live" in item.keywords:
            item.add_marker(skipLive)
