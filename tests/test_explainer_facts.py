from pathlib import Path
import sys
import pytest
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
from pilot_explainer_facts import facts


def test_comparison_normalizes_units_and_preserves_exact_quote():
    result=facts({'P1':'Policy: respond within 1 hour.','C1':'Contract: respond within 30 minutes.'})
    assert result['contract_time_relative_to_policy']=='shorter'
    assert result['deadlines']['P1']['quote']=='within 1 hour'
    assert facts({'P1':'Within 1 hour.','C1':'Within 60 minutes.'})['contract_time_relative_to_policy']=='equal'


@pytest.mark.parametrize('text',[
    'Respond within 5 minutes; deliver within 30 minutes.',
    'Respond by noon.',
    'Respond within thirty minutes.',
    'Do not respond within 30 minutes.',
])
def test_unknown_ambiguous_or_negated_deadlines_abstain(text):
    with pytest.raises(ValueError):
        facts({'P1':'Respond within 30 minutes.','C1':text})


def test_explicit_absence_is_not_filled_with_invented_deadline():
    result=facts({'P1':'Respond within 30 minutes.','C1':'No arrival deadline is specified.'})
    assert result['deadlines']['C1'] is None
    assert result['contract_time_relative_to_policy']=='not_stated'
