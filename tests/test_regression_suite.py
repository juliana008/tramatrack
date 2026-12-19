import pytest

from synthetic.cases import CASES, RegressionCase
from synthetic.generator import Style
from synthetic.oracle import cell_accuracy, read_colors, read_stitched, stitched


def test_case_names_are_unique() -> None:
    names = [case.name for case in CASES]

    assert len(names) == len(set(names))


def test_cases_cover_every_kind_of_trouble() -> None:
    distortions = [case.distortion for case in CASES]
    styles = {case.spec.style for case in CASES}

    assert any(d.rotation_deg for d in distortions)
    assert any(d.blur_sigma for d in distortions)
    assert any(d.jpeg_quality for d in distortions)
    assert any(d.watermark for d in distortions)
    assert any(d.lighting for d in distortions)
    assert any(d.noise_sigma for d in distortions)
    assert any(case.spec.close_colors for case in CASES)
    assert styles == set(Style)


@pytest.mark.parametrize("case", CASES, ids=[case.name for case in CASES])
def test_reference_reader_reaches_the_floor(case: RegressionCase) -> None:
    chart = case.generate()

    if chart.spec.style == Style.SYMBOLS:
        accuracy = cell_accuracy(stitched(chart.cells), read_stitched(chart))
    else:
        accuracy = cell_accuracy(chart.cells, read_colors(chart))

    assert accuracy >= case.min_accuracy, f"{case.name}: {accuracy:.4f}"
