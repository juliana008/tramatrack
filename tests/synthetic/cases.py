"""The regression cases: one synthetic chart per kind of trouble.

Every case names a chart, a distortion and the least share of cells the
reference reader must read right. The floors sit a little below what the
reference reader reads today, so a change that makes the charts unreadable
fails the suite. A reader added later (grid detection, color grouping) runs
over the same cases.
"""

from dataclasses import dataclass

from synthetic.generator import ChartSpec, Distortion, Style, SyntheticChart, generate


@dataclass(frozen=True)
class RegressionCase:
    """A chart to generate and the accuracy floor of the reference reader."""

    name: str
    spec: ChartSpec
    distortion: Distortion
    min_accuracy: float

    def generate(self) -> SyntheticChart:
        """Generate the chart of this case."""
        return generate(self.spec, self.distortion)


CASES = (
    RegressionCase("clean", ChartSpec(seed=1), Distortion(), 1.0),
    RegressionCase("rotated", ChartSpec(seed=2), Distortion(rotation_deg=3.5), 1.0),
    RegressionCase(
        "rotated_back", ChartSpec(seed=3), Distortion(rotation_deg=-1.2), 1.0
    ),
    RegressionCase("blurred", ChartSpec(seed=4), Distortion(blur_sigma=1.5), 0.99),
    RegressionCase("jpeg", ChartSpec(seed=5), Distortion(jpeg_quality=25), 0.99),
    RegressionCase(
        "watermark", ChartSpec(seed=6), Distortion(watermark="AMOSTRA"), 0.98
    ),
    RegressionCase(
        "uneven_lighting", ChartSpec(seed=7), Distortion(lighting=0.35), 0.98
    ),
    RegressionCase("noise", ChartSpec(seed=8), Distortion(noise_sigma=12.0), 0.99),
    RegressionCase(
        "symbols_in_cells",
        ChartSpec(seed=9, style=Style.COLOR_SYMBOLS),
        Distortion(),
        1.0,
    ),
    RegressionCase(
        "symbols_only",
        ChartSpec(seed=10, style=Style.SYMBOLS, colors=10),
        Distortion(),
        1.0,
    ),
    RegressionCase(
        "close_colors",
        ChartSpec(seed=11, colors=8, close_colors=True),
        Distortion(),
        1.0,
    ),
    RegressionCase(
        "close_colors_jpeg",
        ChartSpec(seed=12, colors=8, close_colors=True),
        Distortion(jpeg_quality=60, blur_sigma=0.8),
        0.98,
    ),
    RegressionCase(
        "small_cells",
        ChartSpec(seed=13, rows=60, cols=80, cell_px=10),
        Distortion(jpeg_quality=70),
        0.98,
    ),
    RegressionCase(
        "phone_photo",
        ChartSpec(seed=14, style=Style.COLOR_SYMBOLS, colors=10),
        Distortion(
            rotation_deg=2.0,
            blur_sigma=1.0,
            jpeg_quality=50,
            watermark="AMOSTRA",
            lighting=0.25,
            noise_sigma=6.0,
        ),
        0.94,
    ),
)
