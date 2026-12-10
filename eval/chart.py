"""Draw the results as a small SVG bar chart, without a plotting library."""

from collections.abc import Sequence

Panel = tuple[str, dict[str, float], int]  # Title, value for each system, largest possible value.

_LABEL_WIDTH, _BAR_WIDTH, _PANEL_WIDTH = 140, 180, 390
_BAR, _ROW, _TOP = 20, 36, 52


def draw(panels: Sequence[Panel]) -> str:
    """One panel per measure, side by side, because the measures must not share an axis."""
    height = _TOP + _ROW * len(panels[0][1]) + 8
    width = _PANEL_WIDTH * len(panels)
    body = "".join(_panel(panel, index * _PANEL_WIDTH) for index, panel in enumerate(panels))
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {width} {height}" width="{width}" role="img" '
        f'aria-label="Approvals by system" font-family="system-ui, sans-serif" font-size="13">'
        f'<rect width="{width}" height="{height}" fill="#ffffff"/>{body}</svg>\n'
    )


def _panel(panel: Panel, left: int) -> str:
    title, values, maximum = panel
    parts = [f'<text x="{left + 16}" y="28" font-weight="600" fill="#191919">{title}</text>']
    start = left + _LABEL_WIDTH
    for index, (name, value) in enumerate(values.items()):
        top = _TOP + index * _ROW
        middle = top + _BAR / 2 + 4
        length = _BAR_WIDTH * value / maximum
        parts.append(f'<text x="{left + 16}" y="{middle}" fill="#666666">{name}</text>')
        parts.append(_bar(start, top, length))
        number = f"{value:.1f}".removesuffix(".0")
        parts.append(f'<text x="{start + length + 8:.1f}" y="{middle}" fill="#191919">{number}</text>')
    bottom = _TOP + _ROW * len(values) - (_ROW - _BAR) + 6
    parts.append(f'<path d="M{start} {_TOP - 6}V{bottom}" stroke="#e7e7e7"/>')
    return "".join(parts)


def _bar(x: float, y: float, length: float) -> str:
    """Square at the baseline, rounded at the end. Zero draws nothing: the number beside it says 0."""
    if length <= 0:
        return ""
    r = min(4.0, length)
    return (
        f'<path fill="#257de0" d="M{x} {y}h{length - r:.1f}a{r} {r} 0 0 1 {r} {r}v{_BAR - 2 * r}'
        f'a{r} {r} 0 0 1 -{r} {r}h-{length - r:.1f}z"/>'
    )
