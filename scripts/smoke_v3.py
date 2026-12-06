"""Real HTTP + process-restart smoke test, using a fresh isolated data directory."""
from pathlib import Path
import json
import os
import secrets
import socket
import subprocess
import sys
import tempfile
import time
import httpx

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from backend.app.db import make_engine
from backend.app.models import StageCheckpoint, JobEvent
from backend.app.settings import Settings
from sqlalchemy import func, select
from sqlalchemy.orm import Session


def wait_for(check, seconds=20):
    deadline = time.monotonic() + seconds
    while time.monotonic() < deadline:
        try:
            result = check()
            if result: return result
        except httpx.TransportError:
            pass
        time.sleep(0.1)
    raise AssertionError('Timed out waiting for smoke-test condition')


def main():
    logs = ROOT / 'logs/v3-phase01'
    logs.mkdir(parents=True, exist_ok=True)
    # Retain isolated evidence under ignored logs. Windows scanners/OneDrive can
    # briefly hold a SQLite file after shutdown; no recursive deletion is needed.
    with tempfile.TemporaryDirectory(prefix='smoke-', dir=logs, delete=False) as temporary:
        data_dir = Path(temporary)
        with socket.socket() as listener:
            listener.bind(('127.0.0.1', 0))
            port = listener.getsockname()[1]
        env = {**os.environ, 'PG_DATA_DIR': str(data_dir), 'PG_DEV_MODE': 'true',
               'PG_DEV_TOKEN': secrets.token_urlsafe(32), 'PG_LEASE_SECONDS': '3', 'PG_POLL_SECONDS': '0.1',
               'PG_CLOUD_ENABLED': 'false', 'PYTHONUNBUFFERED': '1'}
        children = []
        handles = []

        def run(*args):
            result = subprocess.run([sys.executable, *args], cwd=ROOT, env=env, capture_output=True, text=True, timeout=40)
            if result.returncode: raise AssertionError(result.stderr)

        def spawn(name, *args):
            handle = (logs / (name + '.log')).open('w', encoding='utf-8')
            handles.append(handle)
            child = subprocess.Popen([sys.executable, *args], cwd=ROOT, env=env, stdout=handle, stderr=handle,
                                     creationflags=subprocess.CREATE_NO_WINDOW if os.name == 'nt' else 0)
            children.append(child)
            return child

        try:
            run('-m', 'backend.app.manage', 'migrate')
            run('-m', 'backend.app.manage', 'migrate')
            run('-m', 'backend.app.manage', 'seed')
            seed_before = (data_dir / 'development.json').read_bytes()
            run('-m', 'backend.app.manage', 'seed')
            assert seed_before == (data_dir / 'development.json').read_bytes()
            spawn('api', '-m', 'uvicorn', 'backend.app.main:create_app', '--factory', '--host', '127.0.0.1', '--port', str(port))
            with httpx.Client(base_url=f'http://127.0.0.1:{port}', timeout=15, trust_env=False) as client:
                wait_for(lambda: client.get('/api/health/live').status_code == 200)
                health = client.get('/api/health/ready')
                assert health.status_code == 200 and health.json()['database'] == 'ready'
                headers = {'X-Development-Token': env['PG_DEV_TOKEN'], 'Idempotency-Key': 'real-process-smoke'}
                payload = {'steps': 12, 'delay_ms': 400}
                response = client.post('/api/dev/jobs', headers=headers, json=payload)
                assert response.status_code == 200, response.text
                job = response.json()
                path = '/api/dev/jobs/' + job['id']
                assert client.post('/api/dev/jobs', headers=headers, json=payload).json()['id'] == job['id']
                assert client.post('/api/dev/jobs', headers=headers, json={**payload, 'steps': 2}).status_code == 409
                worker = spawn('worker-before-crash', '-m', 'backend.app.worker')
                # Disconnect an actual open SSE response after persisted progress.
                first_ids = []
                with client.stream('GET', path + '/events', headers=headers) as response:
                    assert response.status_code == 200
                    for line in response.iter_lines():
                        if line.startswith('data: '):
                            event = json.loads(line[6:])
                            first_ids.append(event['id'])
                            if event['kind'] == 'step_completed' and event['data']['step'] >= 2: break
                worker.kill()
                worker.wait(timeout=10)
                partial = client.get(path, headers=headers).json()
                assert 2 <= partial['progress'] < 12
                restarted = spawn('worker-after-crash', '-m', 'backend.app.worker')
                remaining_ids, completed = [], 0
                with client.stream('GET', path + '/events', headers={**headers, 'Last-Event-ID': str(first_ids[-1])}) as response:
                    assert response.status_code == 200
                    for line in response.iter_lines():
                        if line.startswith('data: '):
                            event = json.loads(line[6:]); remaining_ids.append(event['id'])
                            completed += event['kind'] == 'completed'
                final = client.get(path, headers=headers).json()
                assert final['state'] == 'completed' and final['progress'] == 12
                assert final['result'] == {'sum': 78} and final['attempts'] == 2
                assert completed == 1 and remaining_ids[0] > first_ids[-1]
                duplicate = client.post('/api/dev/jobs', headers=headers, json=payload).json()
                assert duplicate['id'] == job['id'] and duplicate['attempts'] == 2 and duplicate['result']['sum'] == 78
                assert restarted.poll() is None
                engine = make_engine(Settings(data_dir=data_dir))
                try:
                    with Session(engine) as session:
                        checkpoints = session.scalar(select(func.count()).select_from(StageCheckpoint))
                        persisted_ids = list(session.scalars(select(JobEvent.id).order_by(JobEvent.id)))
                    assert checkpoints == 12 and persisted_ids == first_ids + remaining_ids
                finally: engine.dispose()
                report = {'passed': True, 'fresh_migrations': 2, 'idempotent_seed_runs': 2,
                          'actual_worker_processes': 2, 'killed_after_step': partial['progress'],
                          'attempts': final['attempts'], 'completed_steps': final['progress'],
                          'sum': final['result']['sum'], 'checkpoints': checkpoints,
                          'persisted_events': len(persisted_ids), 'sse_reconnect_missing_or_duplicate_events': 0,
                          'completion_events': completed, 'model_inference_calls': 0}
                (logs / 'smoke-result.json').write_text(json.dumps(report, indent=2), encoding='utf-8')
                print(json.dumps(report, indent=2))
        finally:
            for child in reversed(children):
                if child.poll() is None:
                    child.terminate()
                    try: child.wait(timeout=5)
                    except subprocess.TimeoutExpired: child.kill(); child.wait(timeout=5)
            for handle in handles: handle.close()


if __name__ == '__main__':
    main()
