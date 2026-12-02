#!/usr/bin/env python3
"""Classify only bounded, observed TermuxAm dependency transport failures."""

from __future__ import annotations

import argparse
from pathlib import Path


MASS_MISS_MINIMUM = 8
KNOWN_PRESENT_COORDINATES = (
    "org.jetbrains.kotlin:kotlin-stdlib-jdk8:1.9.20",
    "com.google.guava:guava:32.0.1-jre",
    "javax.inject:javax.inject:1",
)


def is_retryable(text: str) -> bool:
    # A forbidden response is not permission to retry around an access policy.
    if "Received status code 403" in text or "Received status code 401" in text:
        return False
    if "Received status code 429" in text:
        return True

    # GitHub-hosted builds have also returned an entire Maven closure as
    # "Could not find" without preserving the transport status. Retry only
    # when the classpath closure fails broadly across both configured
    # repositories and includes several coordinates known to exist.
    if "Could not resolve all artifacts for configuration ':classpath'." not in text:
        return False
    if "https://dl.google.com/dl/android/maven2/" not in text:
        return False
    if "https://repo.maven.apache.org/maven2/" not in text:
        return False
    if text.count("Could not find ") < MASS_MISS_MINIMUM:
        return False
    if sum(coordinate in text for coordinate in KNOWN_PRESENT_COORDINATES) < 2:
        return False
    return True


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("log", type=Path)
    args = parser.parse_args()
    try:
        text = args.log.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return 2
    return 0 if is_retryable(text) else 1


if __name__ == "__main__":
    raise SystemExit(main())
