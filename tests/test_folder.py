import pytest

from tramatrack.domain.folder import (
    DuplicateFolderNameError,
    InvalidFolderNameError,
    check_folder_name_free,
    clean_folder_name,
    same_folder_name,
)


def test_clean_folder_name_strips_spaces() -> None:
    assert clean_folder_name("  Natal \n") == "Natal"


@pytest.mark.parametrize("name", ["", "   ", "\t\n"])
def test_clean_folder_name_refuses_empty_names(name: str) -> None:
    with pytest.raises(InvalidFolderNameError):
        clean_folder_name(name)


@pytest.mark.parametrize(
    ("first", "second"),
    [
        ("Natal", "natal"),
        ("Natal", "  NATAL "),
        ("Ação", "AÇÃO"),
        ("Straße", "STRASSE"),
    ],
)
def test_same_folder_name_ignores_case_and_spaces(first: str, second: str) -> None:
    assert same_folder_name(first, second)


def test_different_names_are_not_the_same() -> None:
    assert not same_folder_name("Natal", "Natal 2")


def test_check_folder_name_free_refuses_a_taken_name() -> None:
    with pytest.raises(DuplicateFolderNameError):
        check_folder_name_free("natal", ["Presentes", "Natal"])


def test_check_folder_name_free_accepts_a_new_name() -> None:
    check_folder_name_free("Páscoa", ["Presentes", "Natal"])
