import pytest

from taq.config import load_config
from taq.data import synthetic_market


@pytest.fixture(scope="session")
def cfg():
    return load_config()


@pytest.fixture(scope="session")
def market():
    return synthetic_market()


@pytest.fixture(scope="session")
def small_market():
    return synthetic_market(start="2005-01-03", end="2013-12-31", seed=3)
