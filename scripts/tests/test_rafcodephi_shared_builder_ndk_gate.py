#!/usr/bin/env python3
"""Offline behavioral gate for the shared RAFCODEPHI Docker bootstrap wrapper.

No actual Docker, network, downloaded NDK, Android SDK or source build is run.
"""
from __future__ import annotations

import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[2]
WRAPPER = ROOT / "scripts/run-rafcodephi-bootstrap-docker.sh"
NDK_PATH = "/home/builder/.termux-build/android-ndk-r29"


class WrapperNDKGate(unittest.TestCase):
    def fixture(self, *, preflight_failure=False, missing_helper=False):
        temp = tempfile.TemporaryDirectory(prefix="raf-ndk-gate-")
        self.addCleanup(temp.cleanup)
        root = Path(temp.name)
        scripts = root / "scripts"
        (scripts / "ci").mkdir(parents=True)
        (root / "fakebin").mkdir()
        shutil.copyfile(WRAPPER, scripts / WRAPPER.name)
        if not missing_helper:
            (scripts / "ci/rafcodephi_prepare_ndk29.sh").write_text(
                "#!/bin/bash\nexit 0\n", encoding="utf-8"
            )
        runner = scripts / "run-docker.sh"
        runner.write_text(
            "#!/bin/bash\n"
            "printf '%s\\n' \"$*\" >> \"$TRACE_FILE\"\n"
            "if [[ \"$1\" == bash && \"$2\" == scripts/ci/rafcodephi_prepare_ndk29.sh"
            " && \"${PREFLIGHT_FAIL:-0}\" == 1 ]]; then exit 47; fi\n"
            "exit 0\n", encoding="utf-8"
        )
        runner.chmod(0o755)
        fake = root / "fakebin/docker"
        fake.write_text(
            "#!/bin/bash\n"
            "case \"$1\" in\n"
            "  exec) exit 0 ;;\n"
            "  cp) mkdir -p \"$3\"; printf 'synthetic\\n' >"
            " \"$3/RAFCODEPHI_REAL_BOOTSTRAP_MANIFEST.txt\"; exit 0 ;;\n"
            "esac\n"
            "exit 22\n", encoding="utf-8"
        )
        fake.chmod(0o755)
        trace = root / "trace.txt"
        env = dict(os.environ)
        env["PATH"] = str(root / "fakebin") + os.pathsep + env.get("PATH", "")
        env["TRACE_FILE"] = str(trace)
        env["PREFLIGHT_FAIL"] = "1" if preflight_failure else "0"
        env.pop("TERMUX_DOCKER_USE_SUDO", None)
        return root, env, trace

    def invoke(self, root, env):
        return subprocess.run(
            ["bash", str(root / "scripts/run-rafcodephi-bootstrap-docker.sh"),
             "bash", "scripts/build-rafcodephi-real-bootstrap.sh",
             "--architectures", "arm,aarch64"],
            cwd=root, env=env, text=True, capture_output=True, timeout=20,
            check=False,
        )

    def test_verified_preflight_precedes_cleanup_and_build(self):
        root, env, trace = self.fixture()
        result = self.invoke(root, env)
        self.assertEqual(0, result.returncode, result.stderr)
        calls = trace.read_text(encoding="utf-8").splitlines()
        self.assertEqual(3, len(calls), calls)
        self.assertEqual(
            "bash scripts/ci/rafcodephi_prepare_ndk29.sh", calls[0]
        )
        self.assertTrue(calls[1].startswith("sh -c "), calls)
        self.assertIn("env NDK=" + NDK_PATH, calls[2])
        self.assertIn("scripts/build-rafcodephi-real-bootstrap.sh", calls[2])
        self.assertIn("RAFCODEPHI_BOOTSTRAP_DOCKER=PASS", result.stdout)

    def test_rejected_preflight_never_builds_or_erases_prior_evidence(self):
        root, env, trace = self.fixture(preflight_failure=True)
        prior = root / "artifacts/rafcodephi-bootstrap/prior-receipt.txt"
        prior.parent.mkdir(parents=True)
        prior.write_text("keep historical receipt\n", encoding="utf-8")
        result = self.invoke(root, env)
        self.assertNotEqual(0, result.returncode)
        self.assertIn("builder_preflight_failed", result.stderr)
        self.assertEqual(
            ["bash scripts/ci/rafcodephi_prepare_ndk29.sh"],
            trace.read_text(encoding="utf-8").splitlines()
        )
        self.assertEqual("keep historical receipt\n", prior.read_text())

    def test_missing_provisioner_is_fail_closed(self):
        root, env, trace = self.fixture(missing_helper=True)
        result = self.invoke(root, env)
        self.assertNotEqual(0, result.returncode)
        self.assertIn("missing_pinned_provisioner", result.stderr)
        self.assertFalse(trace.exists())

    def test_bash_syntax(self):
        result = subprocess.run(
            ["bash", "-n", str(WRAPPER)],
            capture_output=True, text=True, check=False
        )
        self.assertEqual(0, result.returncode, result.stderr)


class BusyboxMirrorGate(unittest.TestCase):
    RECIPE = ROOT / "packages/busybox/build.sh"
    PIN = "34f9ea6ff8636f2c9241153b9114eefa9e65674a45318ae1ef95bb5f31c53bb2"

    def run_route(self, primary, mirror, skip=False):
        with tempfile.TemporaryDirectory(prefix="raf-busybox-") as tmp:
            script = r"""
set -euo pipefail
# The real builder sets these before sourcing any package recipe.
TERMUX_ANDROID_HOME="$2/home"
TERMUX_PREFIX="$2/prefix"
source "$1"
TERMUX_PKG_CACHEDIR="$2"
TERMUX_PKG_TMPDIR="$2"
TERMUX_PKG_SRCDIR="$2/src"
TERMUX_PKG_METAPACKAGE=false
TERMUX_PKG_SKIP_SRC_EXTRACT="$5"
termux_download() {
    printf '%s|%s|%s\n' "$1" "$2" "$3"
    case "$1" in
        https://busybox.net/*) return "$PRIMARY" ;;
        https://sources.openwrt.org/*) return "$MIRROR" ;;
        *) return 99 ;;
    esac
}
termux_extract_src_archive() { printf 'EXTRACT\n'; }
PRIMARY="$3" MIRROR="$4" termux_step_get_source
"""
            result = subprocess.run(
                ["bash", "-c", script, "_", str(self.RECIPE), tmp,
                 str(primary), str(mirror), str(skip).lower()],
                capture_output=True, text=True, timeout=10, check=False,
            )
            self.assertEqual(result.stderr, "", result.stderr)
            calls = result.stdout.splitlines()
            for line in calls:
                if line != "EXTRACT":
                    url, target, pin = line.split("|")
                    self.assertEqual(pin, self.PIN)
                    self.assertEqual(Path(target).name, url.rsplit("/", 1)[-1])
            return result.returncode, calls

    def test_primary_success_no_mirror(self):
        status, calls = self.run_route(0, 77)
        self.assertEqual(status, 0)
        self.assertEqual(len(calls), 2)
        self.assertTrue(calls[0].startswith("https://busybox.net/"))
        self.assertEqual(calls[-1], "EXTRACT")

    def test_same_pinned_archive_on_mirror(self):
        status, calls = self.run_route(1, 0)
        self.assertEqual(status, 0)
        self.assertEqual(len(calls), 3)
        self.assertTrue(calls[1].startswith("https://sources.openwrt.org/"))
        self.assertEqual(calls[0].split("|")[1:], calls[1].split("|")[1:])
        self.assertEqual(calls[-1], "EXTRACT")

    def test_both_downloads_fail_no_extract(self):
        status, calls = self.run_route(1, 1)
        self.assertNotEqual(status, 0)
        self.assertEqual(len(calls), 2)
        self.assertNotIn("EXTRACT", calls)

    def test_skip_extract_no_download(self):
        status, calls = self.run_route(1, 1, skip=True)
        self.assertEqual(status, 0)
        self.assertEqual(calls, [])


if __name__ == "__main__":
    unittest.main()
