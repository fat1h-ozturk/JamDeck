"""Test backend.itch_runner infobox resilience patch.

Verifies that itch_dl.infobox.parse_infobox handles 'Jams', 'AI Disclosure',
and any future unknown infobox block names without raising NotImplementedError.
"""

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from bs4 import BeautifulSoup
from backend.itch_runner import patch_itch_dl

patch_itch_dl()
from itch_dl.infobox import parse_infobox

SAMPLE_HTML = """
<div class="game_info_panel_widget">
  <table>
    <tr><td>Status</td><td><a href="https://itch.io/games/released">Released</a></td></tr>
    <tr><td>Author</td><td><a href="https://selimbey13.itch.io">selimbey13</a></td></tr>
    <tr><td>Jams</td><td><a href="https://itch.io/jam/example-jam">Example Jam 2026</a></td></tr>
    <tr><td>AI Disclosure</td><td><a href="https://itch.io/games/tag-no-ai">No AI</a></td></tr>
    <tr><td>FutureUnknownBlock</td><td><span>Some new itch.io field</span></td></tr>
  </table>
</div>
"""

soup = BeautifulSoup(SAMPLE_HTML, "lxml")
meta = parse_infobox(soup)

assert meta.get("status") == "Released", f"Unexpected status: {meta}"
assert meta.get("author") == {
    "author": "selimbey13",
    "author_url": "https://selimbey13.itch.io",
}, f"Unexpected author: {meta}"
assert meta.get("jams") == {
    "Example Jam 2026": "https://itch.io/jam/example-jam"
}, f"Unexpected jams: {meta}"
assert meta.get("ai_content_tags") == {
    "No AI": "https://itch.io/games/tag-no-ai"
}, f"Unexpected ai_content_tags: {meta}"

print("PASS  itch_runner infobox patch handles Jams, AI Disclosure, and unknown blocks")
