#!/usr/bin/env python3
"""Resolve requested packages and verify exact installed dpkg status. No installation."""
import argparse
import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PROFILE = ROOT / "profiles/rafcodephi-operational-bootstrap-v1.json"

def required(profile, name):
    groups = {"operational": "required_operational", "development": "optional_development"}
    if name not in groups:
        raise ValueError("unknown profile")
    names = profile[groups[name]]
    if len(names) != len(set(names)) or not all(re.fullmatch(r"[a-z0-9][a-z0-9+.-]*", n) for n in names):
        raise ValueError("invalid package list")
    bindings = {b["name"]: b["source_paths"] for b in profile["bindings"]}
    for n in names:
        paths = bindings.get(n, [])
        if len(paths) != 1:
            raise ValueError("unresolved or ambiguous producer: " + n)
        p = (ROOT / paths[0]).resolve()
        if ROOT not in p.parents or not p.is_file():
            raise ValueError("missing producer: " + n)
    return names

def check_status(text, names, abi):
    observed = {}
    for stanza in re.split(r"\n\s*\n", text.strip()):
        fields = {}
        for line in stanza.splitlines():
            if line.startswith((" ", "\t")) or ":" not in line:
                continue
            key, value = line.split(":", 1)
            if key in fields:
                raise ValueError("duplicate field: " + key)
            fields[key] = value.strip()
        name = fields.get("Package")
        if name in names:
            if name in observed:
                raise ValueError("duplicate package: " + name)
            observed[name] = fields
    missing = [n for n in names if n not in observed or
        observed[n].get("Status") != "install ok installed" or
        observed[n].get("Architecture") not in (abi, "all")]
    if missing:
        raise ValueError("not installed for target ABI: " + ",".join(missing))

def main():
    p = argparse.ArgumentParser()
    p.add_argument("--profile", choices=("operational", "development"), required=True)
    p.add_argument("--status", type=Path)
    p.add_argument("--arch", choices=("arm", "aarch64"))
    args = p.parse_args()
    profile = json.loads(PROFILE.read_text(encoding="utf-8"))
    names = required(profile, args.profile)
    if args.status:
        if not args.arch:
            p.error("--status requires --arch")
        check_status(args.status.read_text(encoding="utf-8"), names, args.arch)
        print("PROFILE_DPKG_METADATA=PASS_SCOPED")
    else:
        print(",".join(names))

if __name__ == "__main__":
    main()
