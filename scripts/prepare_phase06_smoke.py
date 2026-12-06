"""Fresh fictional accounts only; browser creates all lifecycle records."""
import argparse
import json
from pathlib import Path
import sys
from uuid import uuid4
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from backend.app.settings import ROOT,load_settings
from backend.app.db import make_engine
from backend.app.manage import migrate
from backend.app.demo import seed_demo

parser=argparse.ArgumentParser(description=__doc__)
parser.add_argument('--offline',action='store_true',help='Prepare the Phase 07 local-model lifecycle fixture')
offline=parser.parse_args().offline
phase='v3-phase07' if offline else 'v3-phase06'
settings=load_settings()
if not offline and (not settings.free_confirmed or not settings.groq_key.get_secret_value()):
    raise SystemExit('Configured Free confirmation and local Groq key are required for this live hybrid fixture.')
directory=ROOT/'logs'/phase/('live-'+uuid4().hex[:8])
settings=settings.model_copy(update={'data_dir':directory,'dev_mode':True})
engine=make_engine(settings)
migrate(engine);seed_demo(settings,engine);engine.dispose()
(ROOT/'logs'/phase/'current.json').write_text(json.dumps({'directory':str(directory)}),encoding='utf-8')
print('Fresh fictional browser runtime prepared: '+str(directory))
