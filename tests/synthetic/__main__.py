"""Write every regression case as PNG, JPG and PDF files for a visual check.

Usage, from the tests folder: ``python -m synthetic <folder>``.
"""

import sys
from pathlib import Path

from synthetic.cases import CASES
from synthetic.files import save_image, save_scanned_pdf, save_vector_pdf


def main(argv: list[str]) -> int:
    """Write the files of every case into the folder given in argv."""
    if len(argv) != 1:
        print("Usage: python -m synthetic <folder>")
        return 2
    folder = Path(argv[0])
    folder.mkdir(parents=True, exist_ok=True)
    for case in CASES:
        chart = case.generate()
        save_image(chart, folder / f"{case.name}.png")
        save_image(chart, folder / f"{case.name}.jpg")
        save_scanned_pdf(chart, folder / f"{case.name}_scan.pdf")
        save_vector_pdf(chart, folder / f"{case.name}_vector.pdf")
    print(f"Wrote {len(CASES)} cases to {folder}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
