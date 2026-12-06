"""Owned subprocess for restart testing; every model output here is scripted."""
import asyncio
from pathlib import Path
import sys
import time
from uuid import uuid4
sys.path.insert(0,str(Path(__file__).resolve().parents[2]))
from pydantic import SecretStr
from backend.app.settings import Settings
from backend.app.db import make_engine
from backend.app.process_lock import worker_process_lock
from backend.app import queue,audit_workflow
from backend.tests.test_audits import ScriptedAdapters


class Paused(ScriptedAdapters):
    async def generate(self,target,*args,**kwargs):
        if target.model=='gemma3:4b' and 'pause' in sys.argv:
            (Path(sys.argv[1])/'critic-started').write_text('scripted critic reached')
            await asyncio.sleep(60)
        return await super().generate(target,*args,**kwargs)


settings=Settings(data_dir=Path(sys.argv[1]),cloud_enabled=True,free_confirmed=True,
    groq_key=SecretStr('synthetic-test-key'),lease_seconds=3)
engine=make_engine(settings);owner=str(uuid4())
(settings.data_dir / ('paused-worker-ready' if 'pause' in sys.argv else 'replacement-ready')).touch()
with worker_process_lock(settings.data_dir):
    deadline=time.monotonic()+10
    while not queue.acquire_worker(engine,owner,3):
        if time.monotonic()>deadline:
            raise RuntimeError('Worker lease did not expire')
        time.sleep(.1)
    try:
        task=queue.claim(engine,owner,3)
        if task:
            audit_workflow.run_job(engine,settings,owner,task.id,Paused())
    finally:
        queue.release_worker(engine,owner);engine.dispose()
