"""The versions of the app published on GitHub.

Only the public list of releases is asked for. Nothing about the person or the
projects is sent.
"""

import json
import re
import ssl
import sys
import time
from collections.abc import Callable, Sequence
from contextlib import AbstractContextManager
from http.client import HTTPException, HTTPMessage
from typing import IO, Any
from urllib.error import HTTPError
from urllib.request import (
    HTTPRedirectHandler,
    HTTPSHandler,
    Request,
    build_opener,
)

from tramatrack.application.ports import InstallerFile, Release, ReleaseCheckError
from tramatrack.domain.version import AppVersion, InvalidVersionError

RELEASES_URL = (
    "https://api.github.com/repos/juliana008/tramatrack/releases?per_page=100"
)
"""The list with the test versions, which "latest" leaves out."""
SITE = "https://github.com/"
TIMEOUT_SECONDS = 15
MAX_BYTES = 10_000_000
"""Much more than the list takes; a longer answer is not the list."""

_INSTALLER_NAME = re.compile(r"TramaTrack-[0-9A-Za-z.-]+-instalador\.exe")
_DIGEST = re.compile(r"sha256:([0-9a-f]{64})")

UrlOpener = Callable[[Request], AbstractContextManager[IO[bytes]]]
"""Opens an address and gives the answer to read."""


class _HttpsOnly(HTTPRedirectHandler):
    """Follow a redirect only to another HTTPS address."""

    def redirect_request(
        self,
        req: Request,
        fp: IO[bytes],
        code: int,
        msg: str,
        headers: HTTPMessage,
        newurl: str,
    ) -> Request | None:
        """Refuse an address that is not HTTPS."""
        if not newurl.lower().startswith("https://"):
            raise HTTPError(newurl, code, "Redirect without HTTPS", headers, fp)
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def trusted_context(now: float | None = None) -> ssl.SSLContext:
    """Return the verified connection settings, without expired authorities.

    Windows keeps authorities that have expired. Python takes one of them over
    the valid one of the same name that the site sends, and then refuses the
    site. Without them the verification is just as strict.

    Args:
        now: Seconds since the epoch. Defaults to the current time.

    Returns:
        Settings that verify the certificate and the name of the site.
    """
    context = ssl.create_default_context()
    if sys.platform != "win32":
        return context
    moment = time.time() if now is None else now
    valid = [
        content
        for about, content in zip(
            context.get_ca_certs(), context.get_ca_certs(binary_form=True), strict=True
        )
        if ssl.cert_time_to_seconds(str(about["notAfter"])) > moment
    ]
    return ssl.create_default_context(cadata=b"".join(valid)) if valid else context


def open_https(request: Request) -> AbstractContextManager[IO[bytes]]:
    """Open an HTTPS address.

    Args:
        request: What to ask for.

    Returns:
        The answer.

    Raises:
        OSError: If there is no answer or the address is not HTTPS.
    """
    if request.type != "https":
        msg = f"Not an HTTPS address: {request.full_url}"
        raise OSError(msg)
    answer: AbstractContextManager[IO[bytes]] = build_opener(
        _HttpsOnly, HTTPSHandler(context=trusted_context())
    ).open(request, timeout=TIMEOUT_SECONDS)
    return answer


class GithubReleaseSource:
    """Implements ReleaseSource with the public GitHub API."""

    def __init__(self, open_url: UrlOpener = open_https) -> None:
        """Build the source.

        Args:
            open_url: Opens an address. Tests pass one without network.
        """
        self._open_url = open_url

    def releases(self) -> Sequence[Release]:
        """Return the published versions, test versions included.

        Drafts, tags that are not versions and releases without an installer
        are left out.

        Raises:
            ReleaseCheckError: If they could not be read.
        """
        # GitHub refuses requests without a User-Agent.
        request = Request(
            RELEASES_URL,
            headers={
                "Accept": "application/vnd.github+json",
                "User-Agent": "TramaTrack",
            },
        )
        try:
            with self._open_url(request) as answer:
                rows = json.loads(answer.read(MAX_BYTES))
            found = [_release(row) for row in rows]
        except (
            OSError,
            HTTPException,
            ValueError,
            TypeError,
            KeyError,
            AttributeError,
        ) as error:
            msg = "The published versions could not be read"
            raise ReleaseCheckError(msg) from error
        return [release for release in found if release is not None]


def _release(row: dict[str, Any]) -> Release | None:
    if row["draft"]:
        return None
    try:
        version = AppVersion.parse(row["tag_name"])
    except InvalidVersionError:
        return None
    page = str(row["html_url"])
    for asset in row["assets"]:
        name, url = str(asset["name"]), str(asset["browser_download_url"])
        # An upload still in progress is listed with another state.
        if (
            _INSTALLER_NAME.fullmatch(name)
            and asset.get("state", "uploaded") == "uploaded"
            and url.startswith(SITE)
            and page.startswith(SITE)
        ):
            digest = _DIGEST.fullmatch(str(asset.get("digest") or "").lower())
            installer = InstallerFile(
                name, url, digest.group(1) if digest else "", int(asset["size"])
            )
            return Release(version, page, installer)
    return None
