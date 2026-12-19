import pytest

from tramatrack.domain.folder import InvalidFolderNameError, clean_folder_name


def test_clean_folder_name_strips_spaces() -> None:
    assert clean_folder_name("  Natal \n") == "Natal"


@pytest.mark.parametrize("name", ["", "   ", "\t\n"])
def test_clean_folder_name_refuses_empty_names(name: str) -> None:
    with pytest.raises(InvalidFolderNameError):
        clean_folder_name(name)
