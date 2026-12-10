"""Delete one tag's version of a GHCR container package.

Usage: python3 delete-tag.py <package> <tag>
Needs GHCR_TOKEN (packages: write) and GITHUB_REPOSITORY_OWNER. The package may belong
to an organization or a user.
"""

import json
import os
import sys
import time
import urllib.error
import urllib.request


def request(method, url, headers):
    req = urllib.request.Request(url, headers=headers, method=method)
    try:
        with urllib.request.urlopen(req) as resp:
            return resp.status, resp.read()
    except urllib.error.HTTPError as exc:
        return exc.code, exc.read()


def main(package, tag):
    owner = os.environ["GITHUB_REPOSITORY_OWNER"]
    headers = {
        "Authorization": f"Bearer {os.environ['GHCR_TOKEN']}",
        "Accept": "application/vnd.github+json",
        "X-GitHub-Api-Version": "2022-11-28",
    }
    bases = [
        f"https://api.github.com/orgs/{owner}/packages/container/{package}/versions",
        f"https://api.github.com/users/{owner}/packages/container/{package}/versions",
        f"https://api.github.com/user/packages/container/{package}/versions",
    ]
    base = None
    for candidate in bases:
        status, body = request("GET", candidate + "?per_page=100", headers)
        if status == 200:
            base = candidate
            break
    if base is None:
        raise SystemExit(f"cannot list versions of {package}: {status} {body[:300]!r}")
    version_id = None
    for _ in range(5):
        status, body = request("GET", base + "?per_page=100", headers)
        if status != 200:
            raise SystemExit(f"cannot list versions of {package}: {status} {body[:300]!r}")
        for version in json.loads(body):
            tags = (version.get("metadata") or {}).get("container", {}).get("tags") or []
            if tag in tags:
                version_id = version["id"]
                break
        if version_id is not None:
            break
        time.sleep(5)
    if version_id is None:
        raise SystemExit(f"unchecked tag {tag} was not found to delete")
    for _ in range(3):
        status, body = request("DELETE", f"{base}/{version_id}", headers)
        if status in (200, 204):
            print(f"deleted {package}:{tag}")
            return
        time.sleep(5)
    raise SystemExit(f"failed to delete {package}:{tag}: {status} {body[:300]!r}")


if __name__ == "__main__":
    if len(sys.argv) != 3:
        raise SystemExit(__doc__)
    main(sys.argv[1], sys.argv[2])
