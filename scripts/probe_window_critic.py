"""Local-only probe of the same window prompt/validator used by the audit router."""
import asyncio
import json
from pathlib import Path
import sys
from uuid import uuid4
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from backend.app.settings import load_settings,ROOT
from backend.app.model_adapters import Adapters,Target
from backend.app.model_router import build_request
from backend.app.audit_output import WindowAssessment,as_assessment,validated


async def main():
    cases=[('unrelated','Administrative records are retained in the office archive. '*20,'missing'),
        ('conflict','The provider will supply a replacement bus within 60 minutes of a breakdown.','conflicting')]
    output=ROOT/'logs/v3-blockers'/('window-critic-'+uuid4().hex[:8]+'.json')
    report={'scope':'fictional local window-prompt development probe','prompt_version':'audit-v8','runs':[]}
    output.parent.mkdir(parents=True,exist_ok=True)
    settings=load_settings().model_copy(update={'offline':True,'cloud_enabled':False})
    adapters=Adapters(settings)
    for name,text,expected in cases:
        sources={'P1':{'kind':'policy','text':'A replacement bus must arrive within 30 minutes of a breakdown.'},
            'C1':{'kind':'contract','text':text}}
        messages,schema=build_request('critic',WindowAssessment,sources,policy_id='P1',exhaustive=True,window_scope=True)
        generated=await adapters.generate(Target('ollama','gemma3:4b',4096,384),messages,schema)
        record={'case':name,'sources':sources,'raw_output':generated.content,'model':generated.model,'timing':generated.timing,
            'expected':expected,'passed':False}
        report['runs'].append(record)
        output.write_text(json.dumps(report,indent=2),encoding='utf-8')
        try:
            raw=validated(WindowAssessment,generated.content,sources,policy_id='P1',exhaustive=True,window_scope=True)
            value=as_assessment(raw,sources,'P1')
            record.update(output=value.model_dump(),passed=value.classification==expected)
        except ValueError as error:
            record['validation_error']=str(error)
        output.write_text(json.dumps(report,indent=2),encoding='utf-8')
        print(name+': '+('passed' if record['passed'] else 'failed'),flush=True)
    print('Evidence: '+str(output),flush=True)
    return 0 if all(r['passed'] for r in report['runs']) else 1


if __name__=='__main__':
    raise SystemExit(asyncio.run(main()))
