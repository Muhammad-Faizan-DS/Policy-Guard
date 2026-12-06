from uuid import uuid4
import pytest
from backend.app.local_retrieval import LocalMiniLM,LocalIndex,SourceScope,chunks,RetrievalFailure
from backend.app.parsing import Section


def test_absent_model_fails_without_downloading(tmp_path,monkeypatch):
    import httpx
    monkeypatch.setattr(httpx,'get',lambda *a,**kw:pytest.fail('Network request'))
    with pytest.raises(RetrievalFailure,match='embedding_model_not_installed'):
        LocalMiniLM(tmp_path/'absent')
    assert not (tmp_path/'absent').exists()


def test_actual_cached_minilm_bounds_versions_and_chroma_scope(tmp_path,monkeypatch):
    import httpx
    monkeypatch.setattr(httpx.Client,'send',lambda *a,**kw:pytest.fail('Hosted request during local retrieval'))
    model=LocalMiniLM()
    version=str(uuid4())
    sections=[Section({'kind':'txt','line_start':1,'line_end':1},'A replacement bus must arrive within 30 minutes. '*60)]
    split=chunks(version,sections,model)
    assert len(split)>1
    assert all(len(model.tokenizer.encode(c.text).ids)<=256 for c in split)
    assert split==chunks(version,sections,model)
    assert {c.id for c in split}.isdisjoint(c.id for c in chunks(str(uuid4()),sections,model))
    assert split[0].location['char_start']==0
    assert split[-1].location['char_end']==len(sections[0].text.rstrip())
    with pytest.raises(RetrievalFailure,match='embedding_input_too_long'):
        model.embed(['deadline '*1000])
    vectors=model.embed(['Replacement bus within 30 minutes.','Hotel room cleaning within 24 hours.'])
    assert len(vectors)==2 and all(len(v)==384 for v in vectors)
    contract,other_contract=str(uuid4()),str(uuid4())
    public=chunks(version,[Section({'kind':'txt','line_start':1,'line_end':1},'Replacement bus within 30 minutes.')],model)
    private=chunks(str(uuid4()),[Section({'kind':'txt','line_start':1,'line_end':1},'Private residential address is Secret Street.')],model)
    index=LocalIndex(tmp_path/'index',model)
    index.upsert(contract,public+private)
    original_embed=model.embed
    monkeypatch.setattr(model,'embed',lambda _:pytest.fail('Unchanged source version embedded twice'))
    index.upsert(contract,public+private)
    monkeypatch.setattr(model,'embed',original_embed)
    scope=SourceScope(contract,frozenset([version]),frozenset(c.id for c in public))
    assert index.search('What is the private residential address?',scope)==[public[0].id]
    assert index.search('Anything',SourceScope(contract,frozenset(),frozenset()))==[]
    with pytest.raises(RetrievalFailure,match='source_index_incomplete'):
        index.search('Replacement bus',SourceScope(other_contract,scope.document_version_ids,scope.chunk_ids))
    assert index.collection(contract).count()==2
