"""Stage 6 - Visualization: static figures."""

from __future__ import annotations

from youbike_patterns.config import Config


def visualize(config: Config) -> None:
    from youbike_patterns.visualization.figures import render_figures
    from youbike_patterns.visualization.style import apply_style

    apply_style()
    render_figures(config)


__all__ = ["visualize"]
