from datetime import UTC, datetime

import pytest

from tramatrack.domain.project import (
    InvalidProjectNameError,
    Project,
    clean_name,
    copy_name,
)

CREATED = datetime(2026, 12, 19, 10, 0, tzinfo=UTC)


def test_clean_name_strips_spaces() -> None:
    assert clean_name("  Enfeite gótico \n") == "Enfeite gótico"


@pytest.mark.parametrize("name", ["", "   ", "\t\n"])
def test_clean_name_refuses_empty_names(name: str) -> None:
    with pytest.raises(InvalidProjectNameError):
        clean_name(name)


def test_project_outside_trash() -> None:
    assert not Project(1, "Rato", CREATED).in_trash


def test_project_in_trash() -> None:
    assert Project(1, "Rato", CREATED, trashed_at=CREATED).in_trash


def test_copy_name_adds_copy_suffix() -> None:
    assert copy_name("Enfeite", set()) == "Enfeite (cópia)"


def test_copy_name_numbers_taken_names() -> None:
    taken = {"Enfeite", "Enfeite (cópia)", "Enfeite (cópia 2)"}

    assert copy_name("Enfeite", taken) == "Enfeite (cópia 3)"


@pytest.mark.parametrize("name", ["Enfeite (cópia)", "Enfeite (cópia 2)"])
def test_copy_of_a_copy_counts_from_the_original(name: str) -> None:
    taken = {"Enfeite", "Enfeite (cópia)", "Enfeite (cópia 2)"}

    assert copy_name(name, taken) == "Enfeite (cópia 3)"


def test_copy_name_keeps_other_parentheses() -> None:
    assert copy_name("Rato (azul)", set()) == "Rato (azul) (cópia)"


def test_copy_name_of_a_bare_suffix_is_not_shortened() -> None:
    assert copy_name("(cópia)", set()) == "(cópia) (cópia)"


def test_search_ignores_case_accents_and_spaces() -> None:
    from tramatrack.domain.project import matches_search

    assert matches_search("  CRANIO ", "Crânio com flores")
    assert matches_search("natal", "Presente", "Natal")
    assert matches_search("", "Qualquer")
    assert not matches_search("rato", "Gato")


def test_credit_is_cleaned_and_empty_when_nothing_is_informed() -> None:
    from tramatrack.domain.project import DesignerCredit, clean_credit

    assert clean_credit("  Ana  ", " Loja X ") == DesignerCredit("Ana", "Loja X")
    assert clean_credit(" ", "").is_empty
    assert not DesignerCredit("Ana").is_empty
