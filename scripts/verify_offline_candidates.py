"""Real offline role pilots and isolated audit; never enables application fallback."""
import ipaddress
import argparse
import json
from pathlib import Path
import socket
import sys
from unittest.mock import patch
from uuid import uuid4
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from phase00_support import ROOT,settings,save_json,client,local_url,model_config,sha
from pilot import run,validate_output,messages
from smoke_phase04 import main as smoke
from backend.app.model_router import ModelRouter


def reuse_pilot(evidence,values,role):
    result=json.loads(evidence.read_text(encoding='utf-8'))
    target=model_config()['roles'][role]
    model=target['offline']['model']
    if (result.get('status')!='passed' or result.get('role')!=role or result.get('profile')!='offline'
        or result.get('provider')!='ollama' or result.get('requested_model')!=model
        or result.get('input_sha256')!=sha(json.dumps(messages(role),sort_keys=True))
        or any(result.get('budgets',{}).get(k)!=target[k] for k in ('context_tokens','output_tokens'))
        or len(result.get('runs',[]))!=4
        or any(r.get('status')!='passed' or r.get('actual_model')!=model or r.get('finish_reason')!='stop'
               or not validate_output(role,r.get('content',''))['valid'] for r in result.get('runs',[]))):
        raise ValueError('Prior role evidence does not match the current validated pilot')
    with client() as connection:
        installed=connection.get(local_url(values)+'/api/tags').json()['models']
    if not any(m['name']==model and m['digest']==result.get('installed_model',{}).get('digest') for m in installed):
        raise ValueError('Prior role evidence does not match installed weights')
    return result


def main(auditor_evidence=None,repair_evidence=None):
    output=ROOT/'logs/v3-blockers'/('offline-verification-'+uuid4().hex[:8]+'.json')
    report={'scope':'actual local role pilots and fictional audit; process outbound guard, not OS network isolation',
        'status':'in_progress','pilots':[],'outbound_denials':[]}
    original_connect=socket.socket.connect
    original_resolve=socket.getaddrinfo
    def loopback(host):
        if isinstance(host,bytes): host=host.decode('ascii',errors='replace')
        if host in ('localhost',None): return True
        try: return ipaddress.ip_address(host).is_loopback
        except ValueError: return False
    def connect(sock,address):
        if isinstance(address,tuple) and not loopback(address[0]):
            report['outbound_denials'].append('non_loopback_connect')
            raise OSError('Offline verification forbids external connections')
        return original_connect(sock,address)
    def resolve(host,*args,**kwargs):
        if not loopback(host):
            report['outbound_denials'].append('non_loopback_dns')
            raise OSError('Offline verification forbids external DNS')
        return original_resolve(host,*args,**kwargs)
    original_init=ModelRouter.__init__
    def verification_router(self,*args,**kwargs):
        original_init(self,*args,**kwargs)
        # Only this isolated verification process may trial an unpromoted model.
        # All access, source, provider and output-validation gates remain active.
        if not self.settings.offline or self.settings.data_dir.parent!=ROOT/'logs/v3-phase04':
            raise RuntimeError('Candidate verification requires an isolated offline fixture')
        self.config['verified_fallback_models']=['phi3:mini','granite3.3:2b']
    try:
        with patch.object(socket.socket,'connect',connect),patch.object(socket,'getaddrinfo',resolve):
            values={**settings(),'PG_OFFLINE':'true','PG_CLOUD_ENABLED':'false'}
            for role in ('auditor','repair_writer'):
                prior={'auditor':auditor_evidence,'repair_writer':repair_evidence}[role]
                evidence=prior or output.with_name(output.stem+'-'+role+'.json')
                reused=prior is not None
                result=reuse_pilot(evidence,values,role) if reused else run(role,'offline',evidence,values)
                report['pilots'].append({'role':role,'status':result['status'],'evidence':str(evidence),'reused_validated_evidence':reused})
                save_json(output,report)
                if result['status']!='passed':
                    report['status']='blocked_role_pilot'
                    return 1
            with patch.object(ModelRouter,'__init__',verification_router):
                status=smoke(offline=True)
            report['audit_fixture']=json.loads((ROOT/'logs/v3-phase04/current.json').read_text())
            report['status']='passed_candidate_verification' if status==0 and not report['outbound_denials'] else 'failed_offline_audit'
            return 0 if report['status']=='passed_candidate_verification' else 1
    except Exception as error:
        report['status']='blocked';report['error_type']=type(error).__name__
        return 1
    finally:
        save_json(output,report)
        print(report['status']+': '+str(output),flush=True)


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--auditor-evidence',type=Path,help='Reuse a passed four-run auditor pilot after rechecking input, output, budgets and installed digest')
    parser.add_argument('--repair-evidence',type=Path,help='Reuse a passed four-run repair pilot with the same validation checks')
    args=parser.parse_args()
    raise SystemExit(main(args.auditor_evidence.resolve() if args.auditor_evidence else None,
                         args.repair_evidence.resolve() if args.repair_evidence else None))
