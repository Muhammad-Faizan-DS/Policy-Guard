import hashlib
import httpx
import pytest
from scripts import prepare_embeddings as setup


def test_interrupted_download_resumes_and_verifies_exact_bytes(tmp_path,monkeypatch):
    payload=b'correct pinned embedding archive'
    monkeypatch.setattr(setup,'ARCHIVE_BYTES',len(payload))
    monkeypatch.setattr(setup,'EXPECTED',hashlib.sha256(payload).hexdigest())
    monkeypatch.setattr(setup.time,'sleep',lambda _:None)
    requests=[]
    class Disconnect(httpx.SyncByteStream):
        def __iter__(self):
            yield payload[:7]
            raise httpx.ReadError('Injected disconnect')
    def serve(request):
        requests.append(request.headers['range'])
        if len(requests)==1:
            return httpx.Response(200,stream=Disconnect())
        assert request.headers['range']=='bytes=7-'
        return httpx.Response(206,headers={'Content-Range':f'bytes 7-{len(payload)-1}/{len(payload)}'},content=payload[7:])
    partial=tmp_path/'archive.part'
    with httpx.Client(transport=httpx.MockTransport(serve)) as client:
        assert setup.download_archive(client,partial)==len(payload)
        assert setup.download_archive(client,partial)==len(payload)
    assert requests==['bytes=0-','bytes=7-'] and partial.read_bytes()==payload


def test_bad_resume_or_checksum_never_publishes_model(tmp_path,monkeypatch):
    partial=tmp_path/'archive.part'
    partial.write_bytes(b'abc')
    monkeypatch.setattr(setup,'ARCHIVE_BYTES',6)
    with httpx.Client(transport=httpx.MockTransport(lambda _:httpx.Response(200,content=b'abcdef'))) as client:
        with pytest.raises(ValueError,match='honor resume'):
            setup.download_archive(client,partial)
    assert partial.read_bytes()==b'abc'
    partial.write_bytes(b'abcdef')
    monkeypatch.setattr(setup,'EXPECTED','0'*64)
    with httpx.Client(transport=httpx.MockTransport(lambda _:pytest.fail('Complete archive downloaded again'))) as client:
        with pytest.raises(ValueError,match='checksum mismatch'):
            setup.download_archive(client,partial)
