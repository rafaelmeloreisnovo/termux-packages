"""Host fixtures only: package identity, ABI and portable byte custody."""
from pathlib import Path
import subprocess
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / 'scripts/ci/rafcodephi_seal_rmr_debs.sh'
BASE = 'rafcodephi-rmr-vector-field'
STATIC = BASE + '-static'


class RmrDebCustodyTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.output = self.root / 'out'
        self.output.mkdir()

    def deb(self, name, arch='arm', version='1', identity=None):
        with tempfile.TemporaryDirectory(dir=self.root) as temp:
            control = Path(temp) / 'DEBIAN'
            control.mkdir()
            (control / 'control').write_text(
                f'Package: {identity or name}\nVersion: {version}\nArchitecture: {arch}\n'
                'Maintainer: Fixture <fixture@example.invalid>\nDescription: synthetic fixture\n')
            path = self.output / f'{name}_{version}_{arch}.deb'
            subprocess.run(['dpkg-deb', '--build', temp, str(path)], check=True, capture_output=True)
            return path

    def pair(self, arch='arm'):
        return self.deb(BASE, arch), self.deb(STATIC, arch)

    def seal(self, arch='arm'):
        return subprocess.run(['bash', str(SCRIPT), str(self.output), arch], capture_output=True).returncode

    def assert_portable(self):
        with tempfile.TemporaryDirectory(dir=self.root) as temp:
            dest = Path(temp)
            subprocess.run(['tar', '-xf', str(self.output / 'debs.tar'), '-C', temp], check=True)
            manifest = self.output / 'DEB_SHA256SUMS.txt'
            subprocess.run(['sha256sum', '-c', str(manifest)], cwd=dest, check=True, capture_output=True)
            (next(dest.glob('*.deb'))).write_bytes(b'tampered')
            self.assertNotEqual(subprocess.run(['sha256sum', '-c', str(manifest)], cwd=dest, capture_output=True).returncode, 0)
        subprocess.run(['sha256sum', '-c', 'debs.tar.portable.sha256'], cwd=self.output, check=True, capture_output=True)

    def test_arm_pair(self):
        self.pair()
        self.assertEqual(self.seal(), 0)
        self.assert_portable()

    def test_aarch64_pair(self):
        self.pair('aarch64')
        self.assertEqual(self.seal('aarch64'), 0)
        self.assert_portable()

    def test_cross_abi_rejected(self):
        self.deb(BASE)
        self.deb(STATIC, 'aarch64')
        self.assertEqual(self.seal(), 69)

    def test_identity_rejected(self):
        self.deb(BASE, identity='wrong-package')
        self.deb(STATIC)
        self.assertEqual(self.seal(), 69)

    def test_version_mismatch_rejected(self):
        self.deb(BASE)
        self.deb(STATIC, version='2')
        self.assertEqual(self.seal(), 69)

    def test_extra_package_rejected(self):
        self.pair()
        self.deb('other-package')
        self.assertEqual(self.seal(), 68)

    def test_symlink_rejected(self):
        base, _ = self.pair()
        outside = self.root / 'outside.deb'
        base.rename(outside)
        base.symlink_to(outside)
        self.assertEqual(self.seal(), 68)


if __name__ == '__main__':
    unittest.main()
