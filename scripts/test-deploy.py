"""Exercise release bookkeeping without Docker, GCP, secrets or application data."""
from pathlib import Path
import os
import shutil
import subprocess
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]


class ReleaseTests(unittest.TestCase):
    def run_deploy(self, fail_pull: bool) -> tuple[int, str, bool]:
        with tempfile.TemporaryDirectory() as temp:
            work = Path(temp)
            shutil.copy(ROOT / 'deploy/gcp/deploy.sh', work / 'deploy.sh')
            (work / 'release.env').write_text('IMAGE_PREFIX=local/accessgrid\nIMAGE_TAG=previous\n')
            (work / 'fetch-env.sh').write_text('#!/bin/sh\nprintf "SEED_DEMO_DATA=false\\n" > .env\n')
            bin_dir = work / 'bin'
            bin_dir.mkdir()
            (bin_dir / 'docker').write_text('''#!/bin/sh
case "$*" in
  *pull*) [ "${FAIL_PULL}" = "1" ] && exit 1 ;;
  *"ps --status running"*) echo caddy ;;
esac
exit 0
''')
            (bin_dir / 'systemctl').write_text('#!/bin/sh\nexit 0\n')
            for executable in (work / 'fetch-env.sh', bin_dir / 'docker', bin_dir / 'systemctl'):
                executable.chmod(0o700)
            result = subprocess.run(
                ['bash', str(work / 'deploy.sh'), 'local/accessgrid', 'next'],
                env={**os.environ, 'PATH': f'{bin_dir}:{os.environ["PATH"]}', 'FAIL_PULL': str(int(fail_pull))},
                capture_output=True, text=True, timeout=10,
            )
            return result.returncode, (work / 'release.env').read_text(), (work / 'release.env.pending').exists()

    def test_failed_pull_preserves_last_release(self):
        code, release, pending = self.run_deploy(True)
        self.assertNotEqual(code, 0)
        self.assertIn('IMAGE_TAG=previous', release)
        self.assertFalse(pending)

    def test_healthy_release_is_promoted(self):
        code, release, pending = self.run_deploy(False)
        self.assertEqual(code, 0)
        self.assertIn('IMAGE_TAG=next', release)
        self.assertFalse(pending)


if __name__ == '__main__':
    unittest.main()
