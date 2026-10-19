"""One-shot guarded deployment of the October 19 web sticky-header fix."""
import hashlib
import shutil
import subprocess
import tarfile
import time
import urllib.request
from datetime import datetime
from pathlib import Path

root = Path('/opt/club-bot')
expected = {
    'bot/workspace_upgrade.py': '7b5a28de2fcdf79040bf0b644ae7c505e5431b416e07c66ba6c6e8f1f77e7f1e',
    'mini_app/static/learning_workspace.css': '77001055d0e245c38b52a5372f525642ca32933cf4902f07fb64d087807cd299',
}


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


for name, digest in expected.items():
    assert sha(root / name) == digest, 'Live file changed: ' + name
backup = Path('/opt/nastaunik-backups') / ('header-scroll-' + datetime.now().strftime('%Y%m%d-%H%M%S'))
backup.mkdir(mode=0o700)
stage = backup / 'stage'
stage.mkdir()
with tarfile.open('/tmp/nastaunik-header-scroll.tar.gz') as archive:
    assert set(archive.getnames()) == set(expected)
    assert all(item.isfile() for item in archive.getmembers())
    archive.extractall(stage, filter='data')
compile((stage / 'bot/workspace_upgrade.py').read_text(encoding='utf-8'), 'workspace_upgrade.py', 'exec')
for name in expected:
    target = backup / 'code' / name
    target.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(root / name, target)
service = 'nastaunik-club-admin'
try:
    for name in expected:
        shutil.copy2(stage / name, root / name)
    subprocess.run(['systemctl', 'restart', service], check=True, timeout=40)
    for attempt in range(20):
        try:
            with urllib.request.urlopen('http://127.0.0.1:18191/health', timeout=2) as response:
                assert response.status == 200
            break
        except Exception:
            if attempt == 19:
                raise
            time.sleep(1)
    with urllib.request.urlopen('https://nastaunik.aiteacher.by/library?type=courses', timeout=15) as response:
        assert 'learning_workspace.css?v=2' in response.read().decode()
    assert all(sha(root / name) == sha(stage / name) for name in expected)
    subprocess.run(['systemctl', 'is-active', service, 'nastaunik-bot', 'fenomen-learning'], check=True)
except Exception:
    for name in expected:
        shutil.copy2(backup / 'code' / name, root / name)
    subprocess.run(['systemctl', 'restart', service], check=True, timeout=40)
    raise
print('Header fix deployed. Code backup:', backup)
