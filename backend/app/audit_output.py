"""Typed model outputs and deterministic evidence checks, not legal certification."""
import re
from typing import Literal
from pydantic import BaseModel,ConfigDict,Field


class Output(BaseModel):
    model_config=ConfigDict(extra='forbid',strict=True)


class Quote(Output):
    source_id:str
    quote:str=Field(min_length=3,max_length=1200,description='Copy an exact substring of the supplied source. Include only characters present in the source; do not add quotation marks.')


class Extraction(Output):
    requirements:list[Quote]=Field(max_length=8)
    complete:bool
    explanation:str=Field(min_length=1,max_length=600)


class Assessment(Output):
    classification:Literal['aligned','conflicting','missing','unclear','not_applicable']
    quotes:list[Quote]=Field(min_length=1,max_length=8)
    explanation:str=Field(min_length=1,max_length=600)


class ClauseMatch(Output):
    quotes:list[Quote]=Field(min_length=1,max_length=6)
    classification:Literal['aligned','conflicting','unclear']


class WindowAssessment(Output):
    match:ClauseMatch|None
    explanation:str=Field(min_length=1,max_length=600)


class ClauseEdit(Output):
    source_id:str
    before:str=Field(min_length=3,max_length=1200)
    after:str=Field(min_length=3,max_length=1500)


class RevisionOutput(Output):
    edits:list[ClauseEdit]=Field(min_length=1,max_length=3)
    decision_ids:list[str]=Field(min_length=1,max_length=8)
    explanation:str=Field(min_length=1,max_length=600)


class ChatOutput(Output):
    answer:str=Field(min_length=1,max_length=500)
    quotes:list[Quote]=Field(max_length=2)
    insufficient:bool


def as_assessment(value,sources,policy_id):
    if isinstance(value,WindowAssessment):
        return Assessment(classification=value.match.classification if value.match else 'missing',
            quotes=[Quote(source_id=policy_id,quote=sources[policy_id]['text'])]+(value.match.quotes if value.match else []),
            explanation=value.explanation)
    return value


def validated(kind,content,sources,*,policy_id=None,exhaustive=False,window_scope=False):
    value=kind.model_validate_json(content)
    if kind is ChatOutput:
        if not value.insufficient and not value.quotes:
            raise ValueError('chat_citations_required')
        for quote in value.quotes:
            if quote.source_id not in sources or quote.quote not in sources[quote.source_id]['text']:
                raise ValueError('fabricated_source_or_quote')
        if len({(q.source_id,q.quote) for q in value.quotes})!=len(value.quotes):
            raise ValueError('duplicate_requirement_or_quote')
        numbers=lambda text:set(re.findall(r'\b\d+(?:\.\d+)?\b',text))
        if not numbers(value.answer).issubset(numbers(' '.join(q.quote for q in value.quotes))):
            raise ValueError('unsupported_numeric_assertion')
        return value
    if kind is RevisionOutput:
        decisions={k for k,v in sources.items() if v['kind']=='decision'}
        if set(value.decision_ids)!=decisions or len(value.decision_ids)!=len(decisions):
            raise ValueError('recorded_decision_evidence_required')
        seen=set()
        for edit in value.edits:
            source=sources.get(edit.source_id,{})
            if source.get('kind')!='contract' or edit.before not in source.get('text',''):
                raise ValueError('fabricated_source_or_quote')
            if edit.before==edit.after or (edit.source_id,edit.before) in seen:
                raise ValueError('duplicate_or_unchanged_revision')
            seen.add((edit.source_id,edit.before))
        numbers=lambda text:set(re.findall(r'\b\d+(?:\.\d+)?\b',text))
        if not numbers(value.explanation+' '+' '.join(e.after for e in value.edits)).issubset(numbers(' '.join(s['text'] for s in sources.values()))):
            raise ValueError('unsupported_numeric_assertion')
        return value
    assessed=as_assessment(value,sources,policy_id)
    if kind is WindowAssessment and value.match and any(sources.get(q.source_id,{}).get('kind')!='contract' for q in value.match.quotes):
        raise ValueError('matching_quote_must_be_contract_evidence')
    quotes=value.requirements if kind is Extraction else assessed.quotes
    seen=set()
    for quote in quotes:
        if quote.source_id not in sources or quote.quote not in sources[quote.source_id]['text']:
            raise ValueError('fabricated_source_or_quote')
        marker=(quote.source_id,quote.quote)
        if marker in seen:
            raise ValueError('duplicate_requirement_or_quote')
        seen.add(marker)
    numbers=lambda text:set(re.findall(r'\b\d+(?:\.\d+)?\b',text))
    if not numbers(value.explanation).issubset(numbers(' '.join(s['text'] for s in sources.values()))):
        raise ValueError('unsupported_numeric_assertion')
    if kind in {Assessment,WindowAssessment}:
        if window_scope and assessed.classification=='not_applicable':
            raise ValueError('global_applicability_requires_full_scope')
        cited={q.source_id for q in quotes}
        if policy_id not in cited:
            raise ValueError('policy_evidence_required')
        contract={k for k,v in sources.items() if v['kind']=='contract'}
        if assessed.classification in {'aligned','conflicting'} and not contract.intersection(cited):
            raise ValueError('contract_evidence_required')
        if assessed.classification=='missing' and not exhaustive:
            raise ValueError('missing_requires_complete_search')
        # Narrow observable check for explicit replacement-bus deadlines. Never
        # generalize this operator to unrelated amounts, minimums or conditions.
        pattern=r'replacement bus[^.]*?within\s+(\d+)\s+minutes'
        policy=re.search(pattern,sources[policy_id]['text'],re.I)
        deadlines=[re.search(pattern,sources[k]['text'],re.I) for k in contract]
        deadlines=[m for m in deadlines if m]
        if policy and len(deadlines)==1 and assessed.classification in {'aligned','conflicting','missing'}:
            expected='conflicting' if int(deadlines[0][1])>int(policy[1]) else 'aligned'
            if assessed.classification!=expected:
                raise ValueError('deadline_comparison_contradicted')
    return value
