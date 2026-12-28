"""Publication palette shared by interactive previews, reports and exports."""
import textwrap

_COLORS = ("#1756af", "#d5620b", "#008568", "#8b459f", "#c02f48", "#007e99",
           "#805a2b", "#767e15", "#2c49ac", "#b65786", "#1e7771", "#656484")


def colors(i, cfg):
    if cfg["mono"]:
        return str((.22, .68, .45, .84, .34, .55)[i % 6])
    return _COLORS[i % len(_COLORS)]


def wrap(text, width):
    return "\n".join(textwrap.wrap(str(text), width, break_on_hyphens=False))
