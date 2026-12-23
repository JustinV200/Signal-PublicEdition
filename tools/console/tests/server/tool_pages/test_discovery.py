"""Provider discovery refuses a module with no PROVIDER or a tool provided twice."""

import importlib
from pathlib import Path

import pytest

from signal_console.server.tool_pages import ProviderRegistryError, discover_providers, providers

FIXTURES = "server.tool_pages.fixtures"
PAGES = Path(__file__).parents[3] / "web" / "src" / "toolpages"


@pytest.mark.parametrize(
    ("package", "module"),
    [("no_provider", "group.forgetful"), ("duplicate", "group.two")],
)
def test_discovery_refuses_a_missing_provider_or_a_duplicate_tool(package, module):
    with pytest.raises(ProviderRegistryError, match=module):
        discover_providers(importlib.import_module(f"{FIXTURES}.{package}"))


def test_every_provider_has_a_page_and_every_page_a_provider():
    # A page lives at toolpages/<group>/<tool>/page.tsx; a tool with no provider would get a
    # tab that can only fail, and a provider with no page can never be shown.
    pages = {page.parent.name for page in PAGES.glob("*/*/page.tsx")}
    assert pages == set(providers())
