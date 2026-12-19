"""Synthetic cross-stitch charts for tests.

Charts imported by users never enter the repository (AGENTS.md). Tests build
their own charts with this package, with a known ground truth, and degrade
them the way scans, phone photos and exports do.

Run ``python -m synthetic <folder>`` from the tests folder to write every
regression case as PNG, JPG and PDF files for a visual check. Write them
outside the repository or under tests/fixtures/synthetic/.
"""
