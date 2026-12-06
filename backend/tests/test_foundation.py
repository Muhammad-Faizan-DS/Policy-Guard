from concurrent.futures import ThreadPoolExecutor
import json
import time
import pytest
import httpx
from fastapi.testclient import TestClient
from pydantic import SecretStr, ValidationError
from sqlalchemy import func, inspect, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session
from backend.app import queue
from backend.app.db import make_engine, schema_ready, write_transaction
from backend.app.main import create_app
from backend.app.manage import migrate, seed
from backend.app.models import (Base, Job, JobEvent, StageCheckpoint, WorkerLease, User, Organization,
                                Membership, Contract, ContractParty, ContractVersion, ApprovalRequest)
from backend.app.schemas import DemoJobInput, ContractCreate
from backend.app.settings import Settings, load_settings

TOKEN = 'synthetic-development-test-token-12345678'


@pytest.fixture
def settings(tmp_path):
    return Settings(data_dir=tmp_path, dev_mode=True, dev_token=SecretStr(TOKEN), lease_seconds=3)


@pytest.fixture
def engine(settings):
    engine = make_engine(settings)
    migrate(engine)
    yield engine
    engine.dispose()


def enqueue(engine, steps=3, key='fixture-123'):
    return queue.submit(engine, DemoJobInput(steps=steps, delay_ms=100), key)


def own(engine, owner='worker-a'):
    assert queue.acquire_worker(engine, owner, 30)
    return queue.claim(engine, owner, 30)


def expire(engine, job_id):
    with write_transaction(engine) as session:
        session.get(WorkerLease, 'primary').expires_at = 0
        session.get(Job, job_id).lease_expires_at = 0


def test_fresh_repeat_migration_and_model_drift(engine):
    migrate(engine)
    assert schema_ready(engine)
    assert set(Base.metadata.tables).issubset(inspect(engine).get_table_names())
    with engine.connect() as connection:
        assert connection.exec_driver_sql('PRAGMA journal_mode').scalar() == 'wal'
        assert connection.exec_driver_sql('PRAGMA foreign_keys').scalar() == 1
        from alembic.autogenerate import compare_metadata
        from alembic.migration import MigrationContext
        from unittest.mock import patch
        original=engine.dialect.get_foreign_keys
        def physical_foreign_keys(conn,table_name,*args,**kwargs):
            keys=original(conn,table_name,*args,**kwargs)
            # SQLite ALTER ADD COLUMN creates inline references. SQLAlchemy's
            # CREATE-SQL parser omits their ON DELETE option although SQLite
            # enforces it. Compare against native metadata, not that omission.
            quoted=engine.dialect.identifier_preparer.quote_identifier(table_name)
            native=conn.exec_driver_sql('PRAGMA foreign_key_list('+quoted+')').mappings().all()
            for key in keys:
                rows=[r for r in native if r['from'] in key['constrained_columns'] and r['table']==key['referred_table']]
                assert len(rows)==len(key['constrained_columns'])
                for option in ('on_delete','on_update'):
                    values={r[option] for r in rows}
                    assert len(values)==1
                    value=values.pop()
                    if value!='NO ACTION': key['options'][option.replace('_','')]=value
            return keys
        with patch.object(engine.dialect,'get_foreign_keys',side_effect=physical_foreign_keys):
            assert compare_metadata(MigrationContext.configure(connection), Base.metadata) == []


def test_seed_idempotent_local_credentials(settings, engine):
    path = seed(settings, engine)
    before = path.read_bytes()
    seed(settings, engine)
    assert before == path.read_bytes()
    with Session(engine) as session:
        assert session.scalar(select(func.count()).select_from(User)) == 3
        assert session.scalar(select(func.count()).select_from(Organization)) == 3
        assert session.scalar(select(func.count()).select_from(Contract)) == 1
        for user in session.scalars(select(User)):
            assert user.password_hash.startswith('pbkdf2_sha256$600000$')
            assert json.loads(before)['users'][user.email] not in user.password_hash
    settings.dev_mode = False
    with pytest.raises(ValueError): seed(settings, engine)


def test_foreign_keys_and_uniqueness(settings, engine):
    seed(settings, engine)
    with pytest.raises(IntegrityError), write_transaction(engine) as session:
        session.add(Membership(user_id='missing', organization_id='missing', role='org_admin'))
    with Session(engine) as session:
        membership = session.scalar(select(Membership))
        ids = membership.user_id, membership.organization_id
    with pytest.raises(IntegrityError), write_transaction(engine) as session:
        session.add(Membership(user_id=ids[0], organization_id=ids[1], role='viewer'))
    with write_transaction(engine) as session:
        contract = session.scalar(select(Contract))
        party = session.scalar(select(ContractParty))
        other = Contract(title='Other agreement', category='transport')
        session.add(other); session.flush()
        version = ContractVersion(contract_id=other.id, version=1, content_hash='a'*64, relative_path='fixture.txt')
        session.add(version); session.flush()
        invalid = dict(contract_id=contract.id, contract_version_id=version.id, party_id=party.id, authorized_user_id=ids[0])
    with pytest.raises(IntegrityError), write_transaction(engine) as session:
        session.add(ApprovalRequest(**invalid))


def test_concurrent_duplicate_submit_and_payload_conflict(engine):
    with ThreadPoolExecutor(max_workers=6) as pool:
        ids = list(pool.map(lambda _: enqueue(engine).id, range(12)))
    assert len(set(ids)) == 1
    with pytest.raises(queue.QueueError) as conflict:
        enqueue(engine, steps=2)
    assert conflict.value.code == 'idempotency_conflict'
    with Session(engine) as session:
        assert session.scalar(select(func.count()).select_from(Job)) == 1
        assert session.scalar(select(func.count()).select_from(JobEvent)) == 1


def test_single_worker_and_claim_serialization(engine):
    enqueue(engine)
    with ThreadPoolExecutor(max_workers=5) as pool:
        owners = list(pool.map(lambda n: (str(n), queue.acquire_worker(engine, str(n), 30)), range(5)))
    assert sum(ok for _, ok in owners) == 1
    winner = next(owner for owner, ok in owners if ok)
    assert queue.claim(engine, 'outsider', 30) is None
    claimed = queue.claim(engine, winner, 30)
    assert claimed.attempts == 1
    with Session(engine) as session:
        lease = session.get(WorkerLease, 'primary')
        job = session.get(Job, claimed.id)
        assert lease.heartbeat_at == job.heartbeat_at
        assert lease.expires_at == job.lease_expires_at
    assert queue.claim(engine, winner, 30) is None


def test_crash_recovery_fences_old_owner_and_applies_each_step_once(engine):
    job = enqueue(engine)
    own(engine)
    queue.perform_step(engine, 'worker-a', job.id)
    expire(engine, job.id)
    resumed = own(engine, 'worker-b')
    assert (resumed.progress, resumed.attempts) == (1, 2)
    assert not queue.heartbeat(engine, 'worker-a', job.id, 30)
    with pytest.raises(queue.QueueError): queue.perform_step(engine, 'worker-a', job.id)
    queue.perform_step(engine, 'worker-b', job.id)
    finished = queue.perform_step(engine, 'worker-b', job.id)
    assert finished.state == 'completed' and finished.result == {'sum': 6}
    assert enqueue(engine).id == finished.id
    assert queue.claim(engine, 'worker-b', 30) is None
    with Session(engine) as session:
        assert session.scalar(select(func.count()).select_from(StageCheckpoint)) == 3
    events = queue.events_after(engine, job.id, 0)
    assert len({event.id for event in events}) == len(events)
    assert sum(event.kind == 'completed' for event in events) == 1
    assert queue.events_after(engine, job.id, events[2].id) == events[3:]


@pytest.mark.parametrize('running', [False, True])
def test_cancellation(engine, running):
    job = enqueue(engine)
    if running: own(engine)
    cancelled = queue.cancel(engine, job.id)
    if running:
        assert cancelled.cancel_requested and cancelled.state == 'running'
        cancelled = queue.perform_step(engine, 'worker-a', job.id)
    assert cancelled.state == 'cancelled' and cancelled.progress == 0
    assert queue.cancel(engine, job.id).state == 'cancelled'


def test_retry_backoff_and_exhaustion(engine):
    job = enqueue(engine)
    own(engine)
    for attempt in range(1, 4):
        queue.fail_attempt(engine, 'worker-a', job.id)
        current = queue.get_job(engine, job.id)
        assert current.attempts == attempt
        assert current.last_error == 'worker_step_failed'
        if attempt < 3:
            assert current.state == 'queued' and current.next_attempt_at > time.time()
            assert queue.claim(engine, 'worker-a', 30) is None
            with write_transaction(engine) as session: session.get(Job, job.id).next_attempt_at = 0
            assert queue.claim(engine, 'worker-a', 30).attempts == attempt + 1
        else: assert current.state == 'failed'


def test_repeated_crashes_exhaust_retries(engine):
    job = enqueue(engine)
    own(engine)
    for owner in ('worker-b', 'worker-c'):
        expire(engine, job.id)
        own(engine, owner)
    expire(engine, job.id)
    assert own(engine, 'worker-d') is None
    assert queue.get_job(engine, job.id).last_error == 'lease_retry_exhausted'


def test_graceful_release_can_restart_immediately(engine):
    job = enqueue(engine)
    own(engine)
    queue.release_worker(engine, 'worker-a')
    assert own(engine, 'worker-b').id == job.id


def test_missing_providers_degrade_without_blocking_jobs(settings, engine, monkeypatch):
    async def unavailable(*args, **kwargs): raise httpx.ConnectError('unavailable')
    monkeypatch.setattr(httpx.AsyncClient, 'get', unavailable)
    with TestClient(create_app(settings)) as client:
        assert client.get('/api/health/live').status_code == 200
        health = client.get('/api/health/ready')
        assert health.status_code == 200
        assert health.json()['status'] == 'degraded'
        assert health.json()['providers']['ollama']['status'] == 'blocked'
        response = client.post('/api/dev/jobs', headers={'X-Development-Token': TOKEN, 'Idempotency-Key': 'test-api-123'}, json={'steps': 2})
        assert response.status_code == 200


def test_unmigrated_health_and_access(settings, monkeypatch):
    async def unavailable(*args, **kwargs): raise httpx.ConnectError('unavailable')
    monkeypatch.setattr(httpx.AsyncClient, 'get', unavailable)
    with TestClient(create_app(settings)) as client:
        assert client.get('/api/health/live').status_code == 200
        assert client.get('/api/health/ready').status_code == 503
        assert client.post('/api/dev/jobs', headers={'X-Development-Token': TOKEN, 'Idempotency-Key': 'test-api-123'}, json={}).status_code == 503


def test_api_guards_errors_and_reconnect(settings, engine):
    job = enqueue(engine, steps=1)
    own(engine)
    queue.perform_step(engine, 'worker-a', job.id)
    headers = {'X-Development-Token': TOKEN}
    with TestClient(create_app(settings)) as client:
        path = f'/api/dev/jobs/{job.id}'
        assert client.get(path).status_code == 401
        assert client.get(path + '/events').status_code == 401
        assert client.get(path, headers={**headers, 'Origin': 'https://untrusted.example'}).status_code == 403
        assert client.get('/api/dev/jobs/invalid', headers=headers).json()['error']['code'] == 'invalid_request'
        assert client.post('/api/dev/jobs', json={'steps': 0}, headers={**headers, 'Idempotency-Key': 'test-api-123'}).status_code == 422
        events = queue.events_after(engine, job.id, 0)
        stream = client.get(path + '/events', headers={**headers, 'Last-Event-ID': str(events[1].id)})
        assert stream.status_code == 200
        assert f'id: {events[1].id}\n' not in stream.text
        assert f'id: {events[-1].id}\n' in stream.text
        assert client.get(path + '/events?after=-1', headers=headers).status_code == 422
    settings.dev_mode = False
    with TestClient(create_app(settings)) as client:
        assert client.get(path, headers=headers).status_code == 403


def test_config_paths_and_redaction(monkeypatch):
    with pytest.raises(ValidationError): Settings(data_dir=r'\\server\share')
    with pytest.raises(ValidationError): Settings(ollama_url='https://external.example')
    monkeypatch.setenv('GROQ_API_KEY', 'do-not-expose-synthetic-secret')
    monkeypatch.setenv('PG_LEASE_SECONDS', 'invalid')
    with pytest.raises(ValueError) as exc: load_settings()
    assert 'lease_seconds' in str(exc.value) and 'do-not-expose' not in str(exc.value)


def test_contract_parties_cannot_be_the_same_organization():
    with pytest.raises(ValidationError):
        ContractCreate(title='Fictional agreement', category='transport',
                       party_a='1ad3b1f0-1817-4334-a22a-9c7649a42cc0',
                       party_b='1ad3b1f0-1817-4334-a22a-9c7649a42cc0')
