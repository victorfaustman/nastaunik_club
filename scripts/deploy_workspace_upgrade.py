import hashlib
import json
import os
import shutil
import sqlite3
import subprocess
import tarfile
import time
import urllib.request
from datetime import datetime
from pathlib import Path

root=Path('/opt/club-bot')
expected={
 'bot/website.py':'db51c0b593e1fc73c457f986c28989fa15af71e97789d9f173fd3ddde8824934',
 'bot/learning_admin_v2.py':'e3f078313a7ea0ea0651bfb6b1d2e48c83d870f7c9d185a3e1133fb39d21e4bd',
 'mini_app/static/admin_autosave.js':'870beba07f8093923c2cae9a06df078d33acefd6f7e25c6975b051f382e48952',
 'bot/workspace_upgrade.py':None,
 'mini_app/static/learning_workspace.js':None,
 'mini_app/static/learning_workspace.css':None,
 'mini_app/static/admin_workspace.js':None,
 'mini_app/static/admin_workspace.css':None,
}
preserve=['bot/learning.py','bot/course_admin.py','bot/mini_app.py','admin_web.py','mini_app/index.html','mini_app/static/app.js','mini_app/static/course-navigation.js','website/site.js','website/site.css']
def sha(path):return hashlib.sha256(path.read_bytes()).hexdigest()
def content_hash():
    result={}
    tables=['mini_app_materials','mini_app_material_files','mini_app_material_blocks','mini_app_courses','mini_app_course_modules','mini_app_course_units','mini_app_course_blocks','mini_app_tags','mini_app_material_tags','mini_app_tracks','mini_app_track_steps']
    with sqlite3.connect('file:/opt/club-bot/bot.db?mode=ro',uri=True) as conn:
        for table in tables:
            payload=conn.execute('SELECT * FROM '+table+' ORDER BY rowid').fetchall()
            result[table]=hashlib.sha256(json.dumps(payload,sort_keys=True,ensure_ascii=False,default=str).encode()).hexdigest()
    return result
for name,wanted in expected.items():
    path=root/name
    assert (not path.exists()) if wanted is None else sha(path)==wanted,'production changed: '+name
before={name:sha(root/name) for name in preserve}
before_content=content_hash()
backup=Path('/opt/nastaunik-backups')/('fenomen-workspace-port-'+datetime.now().strftime('%Y%m%d-%H%M%S'))
backup.mkdir(mode=0o700)
stage=backup/'stage';stage.mkdir()
with tarfile.open('/tmp/nastaunik-workspace-oct19.tar.gz') as archive:
    assert set(archive.getnames())==set(expected)
    assert all(member.isfile() for member in archive.getmembers())
    archive.extractall(stage,filter='data')
for name,wanted in expected.items():
    if name.endswith('.py'):compile((stage/name).read_text(encoding='utf-8'),name,'exec')
    if wanted:
        dest=backup/'code'/name;dest.parent.mkdir(parents=True,exist_ok=True);shutil.copy2(root/name,dest)
with sqlite3.connect(root/'bot.db') as source,sqlite3.connect(backup/'bot.db') as target:source.backup(target)
os.chmod(backup/'bot.db',0o600)
service='nastaunik-club-admin'
subprocess.run(['systemctl','stop',service],check=True,timeout=40)
try:
    for name in expected:shutil.copy2(stage/name,root/name)
    subprocess.run([str(root/'.venv/bin/python'),'-m','py_compile',*[str(root/name) for name in expected if name.endswith('.py')]],check=True)
    subprocess.run(['systemctl','start',service],check=True,timeout=40)
    healthy=False
    for _ in range(20):
        try:
            with urllib.request.urlopen('http://127.0.0.1:18191/health',timeout=2) as response:
                if response.status==200:healthy=True;break
        except Exception:time.sleep(1)
    assert healthy,'health failed'
    assert before=={name:sha(root/name) for name in preserve},'unrelated code changed'
    assert before_content==content_hash(),'learning content changed during release; database is not rolled back'
    subprocess.run(['systemctl','is-active','nastaunik-bot','fenomen-learning'],check=True)
except Exception:
    subprocess.run(['systemctl','stop',service],check=False,timeout=40)
    for name,wanted in expected.items():
        if wanted:shutil.copy2(backup/'code'/name,root/name)
        else:(root/name).unlink(missing_ok=True)
    subprocess.run(['systemctl','start',service],check=False,timeout=40)
    raise
(backup/'preservation.json').write_text(json.dumps({'learningContentUnchanged':True,'preservedCode':before,'newCode':{name:sha(root/name) for name in expected}},indent=2))
print('deployed; content and adjacent services preserved; backup:',backup)
