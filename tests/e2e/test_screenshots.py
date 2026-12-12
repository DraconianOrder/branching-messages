"""Visit each view against the fixture and save screenshots to screenshots/.

Run: uv run pytest tests/e2e -k screenshots
"""

import pytest

pytestmark = pytest.mark.e2e

VIEWS = [
    ("home", "/#/"),
    ("outline", "/#/outline"),
    ("node-question", "/#/node/bb-0012"),
    ("node-synthesis", "/#/node/bb-0013"),
    ("node-conclusion", "/#/node/bb-0014"),
    ("node-malformed", "/#/node/bb-0017"),
    ("node-maths", "/#/node/aa-0012"),
]


@pytest.mark.parametrize("scheme", ["light", "dark"])
def test_screenshots(page, server, shots, scheme):
    page.emulate_media(color_scheme=scheme)
    for name, path in VIEWS:
        page.goto(server.url + path)
        page.wait_for_load_state("networkidle")
        page.wait_for_timeout(250)
        page.screenshot(path=str(shots / f"{name}-{scheme}.png"), full_page=True)
