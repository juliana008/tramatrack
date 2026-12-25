"""Approximate equivalents between Anchor and DMC threads (RF40).

They are suggestions, never an official table: the DMC codes a catalog lists
for an Anchor thread come first, and without one the nearest color is used.
Only solid threads are suggested, and a special thread has no equivalent of
its own color.
"""

from collections.abc import Sequence

from tramatrack.domain.colors import Rgb
from tramatrack.domain.threads import (
    DMC,
    Thread,
    find_thread,
    nearest_threads,
    thread_key,
)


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
