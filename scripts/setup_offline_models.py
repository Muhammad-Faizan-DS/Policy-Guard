"""Explicit, resumable setup for the architecture's two offline fallback weights."""
import json
from pathlib import Path
import shutil
import sys
import time
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import httpx
from backend.app.settings import load_settings,ROOT


def main():
    settings=load_settings()
    output=ROOT/'logs/v3-blockers';output.mkdir(parents=True,exist_ok=True)
    if shutil.disk_usage(settings.data_dir).free<6*1024**3:
        raise SystemExit('Setup blocked: at least 6 GiB free required; no existing weights will be deleted.')
    with httpx.Client(timeout=120,trust_env=False,follow_redirects=False) as client:
        installed={m['name'] for m in client.get(settings.ollama_url+'/api/tags').json()['models']}
        for model in ('phi3:mini','granite3.3:2b'):
            if model not in installed:
                print('Setting up '+model,flush=True)
                # Ollama retains partial blobs; reconnecting resumes its pull.
                for attempt in range(3):
                    try:
                        last=0;complete=False
                        with client.stream('POST',settings.ollama_url+'/api/pull',json={'model':model,'stream':True}) as response:
                            response.raise_for_status()
                            for line in response.iter_lines():
                                if not line: continue
                                event=json.loads(line)
                                if event.get('error'): raise RuntimeError('Ollama pull failed; retained partial weights.')
                                complete=event.get('status')=='success'
                                if complete or time.monotonic()-last>=20:
                                    progress={'model':model,**{k:event[k] for k in ('status','total','completed') if k in event}}
                                    print(json.dumps(progress),flush=True)
                                    (output/'download-progress.json').write_text(json.dumps(progress),encoding='utf-8')
                                    last=time.monotonic()
                        if not complete: raise RuntimeError('Pull ended before success.')
                        break
                    except httpx.HTTPError:
                        if attempt==2: raise
                        time.sleep(5*(attempt+1))
            shown=client.post(settings.ollama_url+'/api/show',json={'model':model})
            shown.raise_for_status()
            (output/(model.replace(':','-')+'-license.txt')).write_text(shown.json().get('license',''),encoding='utf-8')
        print('Weights installed; model pilots are still required before enabling fallback.',flush=True)


if __name__=='__main__':
    main()
