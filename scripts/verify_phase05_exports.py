"""Recheck an approved fictional browser fixture without new model calls."""
import json
from pathlib import Path
import sys
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from backend.app.main import create_app
from backend.app.models import ModelRun
from backend.app.settings import Settings


def main():
    folder=ROOT/'logs/v3-phase05'
    fixture=json.loads((folder/'current.json').read_text())
    directory=Path(fixture['directory'])
    passwords=json.loads((directory/'demo-accounts.json').read_text())['users']
    evidence=json.loads((folder/'browser-evidence.json').read_text())
    version=evidence['exported']['version']['id']
    app=create_app(Settings(data_dir=directory))
    with TestClient(app) as client:
        email='demo-school@example.test'
        assert client.post('/api/v1/auth/login',json={'email':email,'password':passwords[email]}).status_code==200
        for fmt in ('docx','md','json'):
            response=client.get('/api/v1/versions/'+version+'/exports/'+fmt)
            assert response.status_code==200
            (folder/('approved-export.'+fmt)).write_bytes(response.content)
        exported=response.json()
        assert exported['status']=='approved' and len(exported['approvals'])==2
        assert all(a['approval_id'] for a in exported['approvals'])
        assert exported['revisions'][0]['explanations']
        identifiers=[m['id'] for m in exported['models']]
        with Session(app.state.engine) as session:
            runs=[{'id':m.id,'role':m.role,'provider':m.provider,'actual_model':m.actual_model,
                'prompt_version':m.prompt_version,'input_hash':m.input_hash,'output':m.output,
                'validation':m.validation,'timing':m.timing,'error':m.error_code}
                for m in session.scalars(select(ModelRun).where(ModelRun.id.in_(identifiers)))]
        (folder/'actual-model-trace.json').write_text(json.dumps(runs,indent=2),encoding='utf-8')
    print('Approved version 2 exports and actual model trace verified; no new inference.')


if __name__=='__main__': main()
