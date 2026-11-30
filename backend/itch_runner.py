"""Resilient wrapper around itch-dl for JamDeck.

Patches itch_dl.infobox.parse_tr so new or unknown itch.io infobox rows
(such as 'Jams', 'AI Disclosure', etc.) never crash downloads with
NotImplementedError. Also catches unexpected exceptions and prints them
to stderr instead of triggering a PyInstaller GUI crash dialog.
"""

import logging
import sys
import traceback


def patch_itch_dl() -> None:
    """Monkey-patch itch_dl.infobox.parse_tr to handle 'Jams' and unknown rows."""
    import itch_dl.infobox as infobox

    if getattr(infobox, "_jamdeck_patched", False):
        return

    orig_parse_tr = infobox.parse_tr

    def safe_parse_tr(name, content):
        try:
            return orig_parse_tr(name, content)
        except NotImplementedError:
            if name == "Jams":
                return "jams", infobox.parse_links(content)
            if name in ("AI Disclosure", "Content"):
                return "ai_content_tags", infobox.parse_links(content)
            logging.warning("Ignoring unknown itch.io infobox block: %r", name)
            return None
        except (IndexError, KeyError, ValueError) as exc:
            logging.warning("Skipping malformed itch.io infobox block %r: %s", name, exc)
            return None

    infobox.parse_tr = safe_parse_tr
    infobox._jamdeck_patched = True


def run_itch_dl(argv: list[str]) -> int:
    """Run itch_dl CLI with JamDeck patches and clean error reporting."""
    patch_itch_dl()
    from itch_dl.cli import run as _itch_run

    sys.argv = ["itch-dl"] + list(argv)
    try:
        rc = _itch_run()
        return int(rc) if isinstance(rc, int) else 0
    except SystemExit as exc:
        if isinstance(exc.code, int):
            return exc.code
        return 0 if exc.code is None else 1
    except Exception:
        traceback.print_exc(file=sys.stderr)
        sys.stderr.flush()
        return 1


if __name__ == "__main__":
    sys.exit(run_itch_dl(sys.argv[1:]))
