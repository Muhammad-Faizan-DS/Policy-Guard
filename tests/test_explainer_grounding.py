"""Deterministic validator regressions, not additional live model evidence."""
from copy import deepcopy
from pathlib import Path
import sys
import pytest
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
from pilot_explainer_grounding import validate
from explainer_cases import CASES


def answer(case):
    return {'quotes': [{'source_id': k, 'quote': v} for k, v in case['sources'].items()],
        'c1_deadline_relative_to_p1': {'contract_allows_longer':'longer','contract_is_stricter':'shorter','equal':'equal','unspecified':'not_stated'}[case['relation']]}


@pytest.mark.parametrize('case', CASES, ids=lambda c:c['id'])
def test_complete_source_bound_comparison(case):
    value = answer(case)
    assert validate(value,case) == []
    for quote in value['quotes']:
        quote['quote'] = quote['quote'].split(': ',1)[-1]
    assert validate(value,case) == []


def test_foreign_source_swapped_facts_and_omitted_qualification_rejected():
    case = CASES[0]
    value = answer(case)
    value['quotes'][0]['source_id'] = 'unrelated-contract-id'
    assert validate(value,case)
    value = answer(case)
    value['quotes'][0]['quote'],value['quotes'][1]['quote'] = value['quotes'][1]['quote'],value['quotes'][0]['quote']
    assert 'source_span_mismatch' in validate(value,case)
    missing = CASES[3]
    value = answer(missing)
    value['quotes'][1]['quote'] = value['quotes'][1]['quote'].split(' No arrival')[0]
    assert 'source_span_mismatch' in validate(value,missing)


def test_wrong_relation_duplicate_citations_and_extra_narrative_rejected():
    case=CASES[0]
    value=answer(case)
    value['c1_deadline_relative_to_p1']='shorter'
    assert 'incorrect_relationship' in validate(value,case)
    value=answer(case)
    value['quotes'][1]=deepcopy(value['quotes'][0])
    assert 'incomplete_citations' in validate(value,case)
    value=answer(case)
    value['answer']='Both parties are officially approved and the bus arrived on time.'
    assert 'invalid_schema' in validate(value,case)
