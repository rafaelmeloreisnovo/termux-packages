"""Host-only falsifiers for the QEMU ARM32 source-width blocking receipt."""
import hashlib
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
RECIPE = Path('packages/qemu-system-x86-64-headless/build.sh')
GUARD = Path('scripts/ci/rafcodephi_qemu_arm32_host_width_gate.sh')
CANONICAL = ('rafcodephi-qemu-arm32-target-proof', 'com.termux')
CUSTOM = ('rafcodephi-qemu-arm32-evidence', 'com.termux.rafacodephi')


class HostWidthGateTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        for path in (RECIPE, GUARD):
            dest = self.root / path
            dest.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(ROOT / path, dest)
        self.git('init', '-q')
        self.git('add', '--', str(RECIPE), str(GUARD))
        self.commit()

    def git(self, *args):
        return subprocess.check_output(['git', '-C', str(self.root), *args], text=True).strip()

    def commit(self):
        self.git('-c', 'user.name=fixture', '-c', 'user.email=fixture@example.invalid',
                 'commit', '-qm', 'fixture', '--no-gpg-sign')

    def run_gate(self, lane):
        run = subprocess.run(['bash', str(self.root / GUARD), *lane], cwd=self.root,
                             capture_output=True, text=True, check=False)
        receipt = self.root / lane[0] / 'receipt.txt'
        fields = dict(line.split('=', 1) for line in receipt.read_text().splitlines()) if receipt.is_file() else {}
        return run.returncode, fields

    def assert_blocked(self, lane, code, state, tag):
        rc, fields = self.run_gate(lane)
        self.assertEqual(rc, code)
        self.assertEqual(fields['gate_state'], state)
        self.assertEqual(fields['upstream_qemu_tag'], tag)
        self.assertEqual(fields['package_identity'], lane[1])
        self.assertEqual(fields['source_commit'], self.git('rev-parse', 'HEAD'))
        self.assertEqual(fields['recipe_sha256'], hashlib.sha256((self.root / RECIPE).read_bytes()).hexdigest())
        for key in ('package_sha256', 'binary_sha256', 'physical_android_runtime'):
            self.assertEqual(fields[key], 'TOKEN_VAZIO')
        self.assertEqual(fields['build_state'], 'NOT_RUN')
        self.assertEqual(fields['claim_allowed'], 'false')
        self.assertEqual(fields['exit_code'], str(code))
        if tag == 'TOKEN_VAZIO':
            self.assertEqual(fields['upstream_meson'], 'TOKEN_VAZIO')

    def test_canonical_lane_known_block(self):
        self.assert_blocked(CANONICAL, 78, 'BLOCKED_QEMU_10_2_1_HOST_WIDTH', 'v10.2.1')

    def test_custom_lane_known_block(self):
        self.assert_blocked(CUSTOM, 78, 'BLOCKED_QEMU_10_2_1_HOST_WIDTH', 'v10.2.1')

    def test_changed_source_digest_is_unknown(self):
        path = self.root / RECIPE
        text = path.read_text()
        line = next(line for line in text.splitlines() if line.startswith('TERMUX_PKG_SHA256='))
        path.write_text(text.replace(line, 'TERMUX_PKG_SHA256=' + '0' * 64))
        self.git('add', '--', str(RECIPE))
        self.commit()
        self.assert_blocked(CUSTOM, 79, 'BLOCKED_UNVERIFIED_RECIPE_CONTRACT', 'TOKEN_VAZIO')

    def test_changed_recipe_version_is_unknown(self):
        path = self.root / RECIPE
        path.write_text(path.read_text().replace('1:10.2.1', '1:10.2.2'))
        self.git('add', '--', str(RECIPE))
        self.commit()
        self.assert_blocked(CUSTOM, 79, 'BLOCKED_UNVERIFIED_RECIPE_CONTRACT', 'TOKEN_VAZIO')

    def test_uncommitted_recipe_drift_is_unknown(self):
        with (self.root / RECIPE).open('a') as stream:
            stream.write('\n# fixture mutation\n')
        self.assert_blocked(CUSTOM, 79, 'BLOCKED_UNVERIFIED_RECIPE_CONTRACT', 'TOKEN_VAZIO')

    def test_known_worktree_with_different_head_is_unknown(self):
        path = self.root / RECIPE
        original = path.read_bytes()
        path.write_bytes(original + b'\n# fixture mutation\n')
        self.git('add', '--', str(RECIPE))
        self.commit()
        path.write_bytes(original)
        self.assert_blocked(CUSTOM, 79, 'BLOCKED_UNVERIFIED_RECIPE_CONTRACT', 'TOKEN_VAZIO')

    def test_cross_lane_rejected(self):
        self.assertEqual(self.run_gate((CANONICAL[0], CUSTOM[1])), (64, {}))


if __name__ == '__main__':
    unittest.main()
