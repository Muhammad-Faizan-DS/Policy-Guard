from pathlib import Path
import subprocess
import sys
from backend.app.process_lock import worker_process_lock
from backend.app.settings import ROOT


def test_second_process_cannot_open_same_worker_runtime(tmp_path):
    code='from pathlib import Path\nimport sys\nfrom backend.app.process_lock import worker_process_lock\nwith worker_process_lock(Path(sys.argv[1])):\n    print("acquired")\n'
    command=[sys.executable,'-c',code,str(tmp_path)]
    with worker_process_lock(tmp_path):
        denied=subprocess.run(command,cwd=ROOT,capture_output=True,text=True,timeout=15)
        assert denied.returncode!=0 and 'Another worker process owns' in denied.stderr
        assert 'acquired' not in denied.stdout
    allowed=subprocess.run(command,cwd=ROOT,capture_output=True,text=True,timeout=15)
    assert allowed.returncode==0 and allowed.stdout.strip()=='acquired'
