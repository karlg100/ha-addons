#!/usr/bin/env python3
"""Move the summit_sky add-on's pinned dependencies forward.

Checks, together:
  - each pin in requirements.txt against the newest release on PyPI
  - the digest of the Debian slim Python base image (same tag, so Debian
    security fixes and Python patch releases come in)
and when anything moved, bumps the add-on's patch version and adds a
CHANGELOG entry (what Home Assistant shows in its update dialog).

Writes changed / current / latest / bump / summary to $GITHUB_OUTPUT.
bump is the largest semver step of any package (a new base image digest is a
patch), so only patch-level updates are eligible for auto-merge.
"""
import json
import os
import re
import sys
import urllib.request
from pathlib import Path

ADDON = Path(os.getenv("ADDON_DIR", "summit_sky"))
REQ = ADDON / "requirements.txt"
DOCKERFILE = ADDON / "Dockerfile"
CONFIG = ADDON / "config.yaml"
CHANGELOG = ADDON / "CHANGELOG.md"


def out(key, value):
    print(f"{key}={value}" if "\n" not in value else f"{key}:\n{value}")
    path = os.getenv("GITHUB_OUTPUT")
    if path:
        with open(path, "a", encoding="utf-8") as f:
            if "\n" in value:
                f.write(f"{key}<<EOF_{key}\n{value}\nEOF_{key}\n")
            else:
                f.write(f"{key}={value}\n")


def fetch(url, headers=None, method="GET"):
    req = urllib.request.Request(url, headers=headers or {}, method=method)
    with urllib.request.urlopen(req, timeout=30) as r:
        return r.status, dict(r.headers), r.read()


def vkey(v):
    """A sortable key for plain release versions like 2025.3 or 13.0.0."""
    return tuple(int(p) if p.isdigit() else 0 for p in re.split(r"[.+-]", v))


def step(old, new):
    o, n = vkey(old), vkey(new)
    if o[:1] != n[:1]:
        return "major"
    if o[1:2] != n[1:2]:
        return "minor"
    return "patch"


def latest_pypi(package):
    if os.getenv("FAKE_PYPI"):  # testing: {"pillow": "13.0.1"}
        fake = json.loads(os.environ["FAKE_PYPI"])
        if package.lower() in fake:
            return fake[package.lower()]
    _, _, body = fetch(f"https://pypi.org/pypi/{package}/json")
    return json.loads(body)["info"]["version"]  # newest non-prerelease


def latest_digest(image, tag):
    if os.getenv("FAKE_DIGEST"):
        return os.environ["FAKE_DIGEST"]
    repo = image if "/" in image else f"library/{image}"
    _, _, body = fetch(f"https://auth.docker.io/token?service=registry.docker.io&scope=repository:{repo}:pull")
    token = json.loads(body)["token"]
    accept = ", ".join([
        "application/vnd.oci.image.index.v1+json",
        "application/vnd.docker.distribution.manifest.list.v2+json",
    ])
    _, headers, _ = fetch(f"https://registry-1.docker.io/v2/{repo}/manifests/{tag}",
                          {"Authorization": f"Bearer {token}", "Accept": accept}, "HEAD")
    digest = {k.lower(): v for k, v in headers.items()}.get("docker-content-digest", "")
    if not digest.startswith("sha256:"):
        sys.exit(f"No digest for {image}:{tag}")
    return digest


def main():
    changes, steps = [], []
    lines = REQ.read_text().splitlines()
    for i, line in enumerate(lines):
        m = re.match(r"^([A-Za-z0-9_.-]+)==([^\s#]+)", line)
        if not m:
            continue
        pkg, cur = m.groups()
        new = latest_pypi(pkg)
        if vkey(new) > vkey(cur):
            lines[i] = line.replace(f"=={cur}", f"=={new}", 1)
            changes.append(f"`{pkg}` {cur} → {new} ([release](https://pypi.org/project/{pkg}/{new}/))")
            steps.append(step(cur, new))
    docker = DOCKERFILE.read_text()
    m = re.search(r"^FROM ([^:@\s]+):([^@\s]+)@(sha256:[0-9a-f]{64})", docker, re.M)
    if not m:
        sys.exit(f"No pinned FROM line in {DOCKERFILE}")
    image, tag, cur_digest = m.groups()
    new_digest = latest_digest(image, tag)
    if new_digest != cur_digest:
        docker = docker.replace(cur_digest, new_digest)
        changes.append(f"Base image `{image}:{tag}` rebuilt upstream ({cur_digest[7:19]} → {new_digest[7:19]}): "
                       "Debian security fixes and Python patch releases")
        steps.append("patch")

    config = CONFIG.read_text()
    current = re.search(r'^version: "?([^"\n]+)"?', config, re.M).group(1)
    out("current", current)
    if not changes:
        print("All dependencies are current.")
        out("changed", "false")
        return
    parts = current.split(".")
    parts = (parts + ["0", "0", "0"])[:3]
    latest = f"{parts[0]}.{parts[1]}.{int(parts[2]) + 1}"
    bump = "major" if "major" in steps else "minor" if "minor" in steps else "patch"

    REQ.write_text("\n".join(lines) + "\n")
    DOCKERFILE.write_text(docker)
    CONFIG.write_text(re.sub(r'^version: .*$', f'version: "{latest}"', config, count=1, flags=re.M))
    old = CHANGELOG.read_text()
    old = re.sub(r"^# Changelog\n+", "", old)
    entry = "\n".join(f"- {c}" for c in changes)
    CHANGELOG.write_text(f"# Changelog\n\n## {latest}\n\nDependency updates:\n\n{entry}\n\n{old}")

    out("latest", latest)
    out("bump", bump)
    out("summary", entry)
    out("changed", "true")
    print(f"Bumped {current} -> {latest} ({bump}).")


if __name__ == "__main__":
    main()
