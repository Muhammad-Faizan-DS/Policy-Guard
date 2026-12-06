from backend.app.audit_scope import windows,aggregate
from backend.app.audit_output import Assessment,WindowAssessment,as_assessment,validated
from backend.app.model_router import build_request
import json
import pytest


def test_every_character_is_covered_in_bounded_overlapping_windows():
    text=('آزمائش contract text. '*120)+'Late replacement bus deadline within 60 minutes.'
    batches=windows([{'id':'source','text':text}], 'Policy deadline within 30 minutes.')
    assert len(batches)>1
    covered=set()
    for batch in batches:
        assert sum(len(p['text'].encode('utf-8')) for p in batch)<=1600
        for part in batch:
            assert text[part['start']:part['end']]==part['text']
            covered.update(range(part['start'],part['end']))
    assert covered==set(range(len(text)))
    assert batches[-1][-1]['text'].endswith('within 60 minutes.')


def test_missing_needs_all_windows_and_uncertainty_survives_aggregation():
    def result(kind):
        return {'classification':kind,'explanation':kind,'source_ids':[kind]}
    assert aggregate([result('missing'),result('conflicting')])['classification']=='conflicting'
    assert aggregate([result('missing'),result('aligned')])['classification']=='aligned'
    assert aggregate([result('missing'),result('unclear')])['classification']=='unclear'
    assert aggregate([result('missing'),result('missing')])['classification']=='missing'


def test_window_scope_cannot_decide_global_applicability():
    sources={'P1':{'kind':'policy','text':'A replacement bus must arrive within 30 minutes.'},
        'C1':{'kind':'contract','text':'Records are retained in the archive.'}}
    messages,schema=build_request('critic',Assessment,sources,policy_id='P1',exhaustive=True,window_scope=True)
    assert 'not_applicable' not in schema['properties']['classification']['enum']
    assert 'complete_contract_scope' not in json.loads(messages[1]['content'])
    value={'classification':'not_applicable','quotes':[{'source_id':'P1','quote':sources['P1']['text']}],
        'explanation':'No matching clause appears in this passage.'}
    with pytest.raises(ValueError,match='global_applicability'):
        validated(Assessment,json.dumps(value),sources,policy_id='P1',exhaustive=True,window_scope=True)
    value['classification']='missing'
    assert validated(Assessment,json.dumps(value),sources,policy_id='P1',exhaustive=True,window_scope=True).classification=='missing'


def test_nullable_match_preserves_missing_search_and_exact_contract_evidence_checks():
    sources={'P1':{'kind':'policy','text':'A replacement bus must arrive within 30 minutes.'},
        'C1':{'kind':'contract','text':'Records are retained in the archive.'}}
    _,schema=build_request('critic',WindowAssessment,sources,policy_id='P1',exhaustive=True,window_scope=True)
    assert schema['$defs']['Quote']['properties']['source_id']['enum']==['C1']
    value={'match':None,'explanation':'No relevant clause in this passage.'}
    def check(exhaustive=True):
        return validated(WindowAssessment,json.dumps(value),sources,policy_id='P1',exhaustive=exhaustive,window_scope=True)
    normalized=as_assessment(check(),sources,'P1')
    assert normalized.classification=='missing'
    assert normalized.quotes[0].quote==sources['P1']['text']
    with pytest.raises(ValueError,match='missing_requires_complete_search'):
        check(False)
    sources['C1']['text']='The provider supplies a replacement bus within 60 minutes.'
    with pytest.raises(ValueError,match='deadline_comparison_contradicted'):
        check()
    value['match']={'classification':'conflicting','quotes':[{'source_id':'P1','quote':sources['P1']['text']}]}
    with pytest.raises(ValueError,match='matching_quote_must_be_contract_evidence'):
        check()
    value['match']['quotes']=[{'source_id':'C1','quote':sources['C1']['text']}]
    value['explanation']='The contract allows 60 minutes; the policy requires 30 minutes.'
    assert as_assessment(check(),sources,'P1').classification=='conflicting'
    value['match']['quotes'][0]['quote']='Fabricated contract clause.'
    with pytest.raises(ValueError,match='fabricated_source_or_quote'):
        check()
