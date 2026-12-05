"""Stage 6 - Visualization: static figures and interactive maps."""

from __future__ import annotations

from youbike_patterns.config import Config


def visualize(config: Config) -> None:
    from youbike_patterns.visualization.figures import render_figures
    from youbike_patterns.visualization.maps import render_maps
    from youbike_patterns.visualization.style import apply_style

    apply_style(config.visualization.figure_dpi)
    render_figures(config)
    render_maps(config)


__all__ = ["visualize"]
