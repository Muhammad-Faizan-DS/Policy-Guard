"""Fresh fictional three-model audit; never changes live app consent or data."""
import json
import argparse
from pathlib import Path
import sys
import time
from uuid import uuid4
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session
from backend.app.settings import load_settings,ROOT
from backend.app.db import make_engine,write_transaction
from backend.app.manage import migrate
from backend.app.demo import seed_demo
from backend.app.main import create_app
from backend.app.models import Organization,Contract,ContractParty,ModelRun
from backend.app import queue,ingestion,audit_workflow
from backend.app.process_lock import worker_process_lock


def main(large=False,offline=False):
    original=load_settings()
    if not offline and (not original.groq_key.get_secret_value() or not original.free_confirmed):
        raise SystemExit('Live audit blocked: local Groq key and Free confirmation required.')
    directory=ROOT/'logs/v3-phase04'/('live-'+uuid4().hex[:8]);directory.mkdir(parents=True)
    settings=original.model_copy(update={'data_dir':directory,'dev_mode':True,'cloud_enabled':not offline,'offline':offline})
    engine=make_engine(settings);migrate(engine);seed_demo(settings,engine)
    credentials=json.loads((directory/'demo-accounts.json').read_text())['users']
    app=create_app(settings);client=TestClient(app)
    login=client.post('/api/v1/auth/login',json={'email':'demo-school@example.test','password':credentials['demo-school@example.test']})
    assert login.status_code==200
    client.headers['X-CSRF-Token']=login.json()['csrf_token']
    me=client.get('/api/v1/auth/me').json()
    organization=next(m['organization']['id'] for m in me['memberships'] if m['organization']['slug']=='demo-school')
    contract=next(c for c in client.get('/api/v1/contracts').json() if c['category']=='school_transport')
    with write_transaction(engine) as session:
        for party in session.scalars(select(ContractParty).where(ContractParty.contract_id==contract['id'])):
            party.cloud_allowed=True;session.get(Organization,party.organization_id).cloud_allowed=True
        session.get(Contract,contract['id']).cloud_allowed=True
    owner=str(uuid4());queue.acquire_worker(engine,owner,30)
    versions=[]
    draft=('Administrative records are retained in the office archive. '*45 if large else '')+'Transport contract: the provider will supply a replacement bus within 60 minutes of a breakdown.'
    with worker_process_lock(directory):
        for kind,text in [('policy','School policy: a replacement bus must arrive within 30 minutes of a breakdown.'),
                          ('contract',draft)]:
            response=client.post('/api/v1/contracts/'+contract['id']+'/documents',params={
                'filename':'fictional-bus-'+kind+'.txt','owner_organization_id':organization,'kind':kind,'visibility':'shared','cloud_allowed':'true'},
                headers={'Idempotency-Key':str(uuid4())},content=text.encode())
            assert response.status_code==202,response.text
            versions.append(response.json()['id'])
            task=queue.claim(engine,owner,30);ingestion.run_job(engine,settings,owner,task.id)
            assert client.get('/api/v1/jobs/'+task.id).json()['state']=='completed'
        version=client.post('/api/v1/contracts/'+contract['id']+'/versions',json={
            'request_id':str(uuid4()),'expected_latest':0,'document_version_ids':versions})
        assert version.status_code==201,version.text
        response=client.post('/api/v1/contracts/'+contract['id']+'/audits',json={
            'request_id':str(uuid4()),'contract_version_id':version.json()['id']})
        assert response.status_code==202,response.text
        task=response.json()
        (ROOT/'logs/v3-phase04/current.json').write_text(json.dumps({'directory':str(directory),'contract_id':contract['id'],'audit_id':task['payload']['audit_run_id']}),encoding='utf-8')
        started=time.monotonic()
        while time.monotonic()-started<900:
            queue.acquire_worker(engine,owner,30)
            claimed=queue.claim(engine,owner,30)
            if claimed:
                print('Processing real audit job '+claimed.id,flush=True)
                audit_workflow.run_job(engine,settings,owner,claimed.id)
            state=client.get('/api/v1/jobs/'+task['id']).json()
            if state['state'] in queue.TERMINAL:
                break
            if state['state']=='waiting_quota' and state['next_attempt_at']-time.time()>60:
                break
            time.sleep(.5)
        detail=client.get('/api/v1/audits/'+task['payload']['audit_run_id']).json()
        with Session(engine) as session:
            runs=[{'role':m.role,'provider':m.provider,'requested_model':m.requested_model,'actual_model':m.actual_model,
                'prompt_version':m.prompt_version,'input_hash':m.input_hash,'source_hashes':m.source_hashes,
                'output':m.output,'validation':m.validation,'timing':m.timing,'error':m.error_code} for m in session.scalars(select(ModelRun).where(ModelRun.job_id==task['id']))]
        report={'fixture':'fictional bus 30/60 minutes','large_contract':large,'offline':offline,'seconds':time.monotonic()-started,'detail':detail,'runs':runs,
            'cloud_scope':'isolated fictional records only; application defaults unchanged'}
        (directory/'audit-evidence.json').write_text(json.dumps(report,indent=2),encoding='utf-8')
        print(json.dumps({'state':detail['job']['state'],'error':detail['job']['last_error'],
            'models':[r['actual_model'] for r in runs],'evidence':str(directory/'audit-evidence.json')}),flush=True)
    queue.release_worker(engine,owner);client.close();app.state.engine.dispose();engine.dispose()
    return 0 if detail['job']['state']=='waiting_review' and detail['coverage_complete'] else 1


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--large',action='store_true',help='Place the relevant clause beyond the former partial comparison limit')
    parser.add_argument('--offline',action='store_true',help='Use only configured verified local models')
    args=parser.parse_args()
    raise SystemExit(main(args.large,args.offline))
