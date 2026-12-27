"""Approximate equivalents between the threads of two brands (RF40).

They are suggestions, never an official table: between Anchor and DMC, the DMC
codes a catalog lists for an Anchor thread come first. Without one, and for
every other brand, the nearest color is used.
Only solid threads are suggested, and a special thread has no equivalent of
its own color.
"""

from collections.abc import Sequence

from tramatrack.domain.colors import Rgb
from tramatrack.domain.threads import (
    ANCHOR,
    DMC,
    Thread,
    find_thread,
    nearest_threads,
    thread_key,
)


def default_equivalent_brand(main: str) -> str:
    """Return the brand of the equivalents until the person chooses one.

    Args:
        main: The main brand.

    Returns:
        DMC when Anchor is the main brand, otherwise Anchor.
    """
    return DMC if main == ANCHOR else ANCHOR


def dmc_equivalent(anchor: Thread, dmc_threads: Sequence[Thread]) -> str:
    """Return the DMC code suggested for an Anchor thread.

    Args:
        anchor: The Anchor thread.
        dmc_threads: DMC threads of the imported catalog, if any.

    Returns:
        The code, or an empty text when there is nothing to suggest.
    """
    if anchor.dmc:
        return anchor.dmc[0]
    solid = [thread for thread in dmc_threads if thread.solid]
    if not anchor.solid or not solid:
        return ""
    return nearest_threads(solid, anchor.rgb)[0].code


def anchor_equivalent(
    code: str,
    anchor_threads: Sequence[Thread],
    dmc_threads: Sequence[Thread],
    rgb: Rgb,
) -> Thread | None:
    """Return the Anchor thread suggested for a DMC code.

    Anchor threads that list the code first are preferred, then the ones that
    list it at all. Among several, and when none lists it, the nearest color
    wins.

    Args:
        code: The DMC code.
        anchor_threads: Anchor threads of the imported catalog.
        dmc_threads: DMC threads of the imported catalog, if any.
        rgb: Color to compare with when the DMC catalog does not have the code.

    Returns:
        The thread, or None without solid Anchor threads.
    """
    solid = [thread for thread in anchor_threads if thread.solid]
    wanted = thread_key(DMC, code)
    listed = [
        thread
        for thread in solid
        if any(thread_key(DMC, other) == wanted for other in thread.dmc)
    ]
    first = [thread for thread in listed if thread_key(DMC, thread.dmc[0]) == wanted]
    pool = first or listed or solid
    if not pool:
        return None
    known = find_thread(dmc_threads, DMC, code)
    return nearest_threads(pool, rgb if known is None else known.rgb)[0]


def equivalent_name(thread: Thread, brand: str, threads: Sequence[Thread]) -> str:
    """Return the thread of another brand suggested in the place of one.

    Args:
        thread: The thread.
        brand: The brand wanted.
        threads: Threads of the catalog of that brand, if any.

    Returns:
        Brand and code, such as "DMC 666", or an empty text when there is
        nothing to suggest.
    """
    if thread.brand == brand or not thread.solid:
        return ""
    if (thread.brand, brand) == (ANCHOR, DMC):
        code = dmc_equivalent(thread, threads)
        return f"{DMC} {code}" if code else ""
    found = _nearest_equivalent(thread.brand, thread.code, thread.rgb, threads)
    return "" if found is None else found.name


def legend_equivalent(
    brand: str,
    code: str,
    rgb: Rgb,
    threads: Sequence[Thread],
    others: Sequence[Thread],
) -> Thread | None:
    """Return the main brand's thread suggested for a code of the legend.

    Args:
        brand: Brand the legend gives.
        code: Code the legend gives.
        rgb: Color to compare with when no catalog has the code.
        threads: Threads of the main brand.
        others: Threads of the other catalogs.

    Returns:
        The thread, or None without solid threads of the main brand.
    """
    source = find_thread(others, brand, code)
    if source is not None:
        rgb = source.rgb
        if {thread.brand for thread in threads} == {DMC}:
            listed = (find_thread(threads, DMC, other) for other in source.dmc)
            found = next((thread for thread in listed if thread is not None), None)
            if found is not None:
                return found
    return _nearest_equivalent(brand, code, rgb, threads)


def _nearest_equivalent(
    brand: str, code: str, rgb: Rgb, threads: Sequence[Thread]
) -> Thread | None:
    if brand.casefold() == DMC.casefold():
        # Only Anchor threads list DMC codes; the others go by color.
        return anchor_equivalent(code, threads, (), rgb)
    solid = [thread for thread in threads if thread.solid]
    return nearest_threads(solid, rgb)[0] if solid else None
