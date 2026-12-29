"""Every warning kind on the dashboard needs its own colour. Without one, the
pressed filter chip is drawn white on nothing and vanishes."""

import re
from pathlib import Path

portal = Path(__file__).resolve().parents[1] / "frontend" / "src"


def test_every_alert_kind_has_a_light_and_dark_tone() -> None:
    pages = (portal / "pages.tsx").read_text(encoding="utf-8")
    css = (portal / "styles.css").read_text(encoding="utf-8")
    order = re.search(r"const ALERT_ORDER[^=]*= \[([^\]]*)\]", pages)
    assert order is not None
    kinds = re.findall(r'"(\w+)"', order.group(1))
    assert len(kinds) > 1
    light = [
        k for k in kinds if not re.search(rf"(?m)(^|\}} )\.tone-{k} \{{ --tone:", css)
    ]
    dark = [
        k for k in kinds if f':root[data-theme="dark"] .tone-{k} {{ --tone:' not in css
    ]
    assert (light, dark) == ([], [])
