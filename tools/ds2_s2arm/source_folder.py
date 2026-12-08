"""Verify a private source-folder setting without logging links or credentials."""
import json
import os
import re
import sys
from urllib.error import HTTPError, URLError
from urllib.parse import urlsplit
from urllib.request import HTTPRedirectHandler, Request, build_opener

from tools.ds2_s2arm.check_inputs import SOURCES


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, *args):
        return None


def gofile_names(folder_id, token):
    headers = {"Accept": "application/json"}
    if token:
        headers["Authorization"] = "Bearer " + token
    request = Request("https://api.gofile.io/contents/" + folder_id + "?pageSize=100", headers=headers)
    try:
        with build_opener(NoRedirect()).open(request, timeout=45) as response:
            raw = response.read(2_000_000)
    except HTTPError as exc:
        if exc.code in (401, 403):
            raise ValueError("Gofile folder listing denied (HTTP %d)" % exc.code) from None
        raise ValueError("Gofile folder listing HTTP %d" % exc.code) from None
    payload = json.loads(raw)
    status = payload.get("status")
    if status != "ok":
        known = {"error-token", "error-notPremium", "error-notFound", "error-notOwner", "error-rateLimit"}
        raise ValueError("Gofile folder status: " + (status if status in known else "request rejected"))
    data = payload.get("data") or {}
    if data.get("type") != "folder" or not isinstance(data.get("children"), dict):
        raise ValueError("Expected an accessible Gofile folder")
    return [child["name"] for child in data["children"].values() if child.get("type") == "file"]


def main():
    url = os.environ.get("DS2_SOURCE_FOLDER_URL", "").strip()
    if not url:
        raise ValueError("DS2_SOURCE_FOLDER_URL is empty")
    parts = urlsplit(url)
    if parts.scheme != "https" or parts.hostname not in {"gofile.io", "www.gofile.io"}:
        raise ValueError("DS2_SOURCE_FOLDER_URL must be a Gofile HTTPS folder share link")
    match = re.fullmatch(r"/d/([A-Za-z0-9-]{6,64})/?", parts.path)
    if not match:
        raise ValueError("Expected a Gofile folder share link under /d/")
    print("Gofile folder link is configured. Reading the catalog.", flush=True)
    names = gofile_names(match[1], os.environ.get("DS2_GOFILE_TOKEN", "").strip())
    for role, expected in SOURCES.items():
        count = sum(name.casefold() == expected.casefold() for name in names)
        if count != 1:
            raise ValueError(f"{role}: expected one matching file, found {count}")
        print(f"{role}: listed")
    print("All five source filenames matched. File contents have not been downloaded.")


if __name__ == "__main__":
    try:
        main()
    except (ValueError, URLError, TimeoutError, KeyError, TypeError) as exc:
        # Only our own ValueError text may enter the log. Provider payloads stay private.
        if type(exc) is ValueError:
            sys.exit(str(exc))
        sys.exit("Gofile request or response could not be processed: " + type(exc).__name__)
