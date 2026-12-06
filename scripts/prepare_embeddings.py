"""Explicit local MiniLM setup. Runtime retrieval never downloads weights."""
from pathlib import Path
import json
import sys
import tarfile
import tempfile
import shutil
import time
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import httpx
from backend.app.local_retrieval import MODEL_DIRECTORY, file_hash

URL='https://chroma-onnx-models.s3.amazonaws.com/all-MiniLM-L6-v2/onnx.tar.gz'
EXPECTED='913d7300ceae3b2dbc2c50d1de4baacab4be7b9380491c27fab7418616a16ec3'
FILES={'config.json','model.onnx','special_tokens_map.json','tokenizer_config.json','tokenizer.json','vocab.txt'}
ARCHIVE_BYTES=83178821


def download_archive(client,archive):
    """Retain partial bytes across disconnects; accept only the pinned digest."""
    for attempt in range(3):
        offset=archive.stat().st_size if archive.exists() else 0
        if offset>ARCHIVE_BYTES:
            raise ValueError('Existing archive exceeds pinned length; preserve and inspect it')
        if offset==ARCHIVE_BYTES:
            break
        print(f'Downloading embedding archive from byte {offset} (attempt {attempt+1}/3).',flush=True)
        try:
            headers={'Range':f'bytes={offset}-','Accept-Encoding':'identity'}
            with client.stream('GET',URL,headers=headers) as response:
                response.raise_for_status()
                if response.status_code==206:
                    if response.headers.get('content-range')!=f'bytes {offset}-{ARCHIVE_BYTES-1}/{ARCHIVE_BYTES}':
                        raise ValueError('Unexpected archive range; partial download preserved')
                elif response.status_code!=200 or offset:
                    raise ValueError('Server did not honor resume; partial download preserved')
                if response.headers.get('content-encoding','identity')!='identity':
                    raise ValueError('Unexpected archive transfer encoding')
                progress=offset
                with archive.open('ab') as output:
                    for block in response.iter_bytes():
                        if offset+len(block)>ARCHIVE_BYTES:
                            raise ValueError('Embedding archive exceeds pinned length')
                        output.write(block)
                        offset+=len(block)
                        if offset-progress>=5*1024*1024:
                            progress=offset
                            print(f'Downloaded {offset//1048576} / {ARCHIVE_BYTES//1048576} MiB.',flush=True)
            if offset!=ARCHIVE_BYTES:
                raise httpx.ReadError('Incomplete archive response')
            break
        except httpx.TransportError:
            if attempt==2:
                raise
            time.sleep(attempt+1)
    if file_hash(archive)!=EXPECTED:
        raise ValueError('Embedding archive checksum mismatch; preserved for inspection')
    return archive.stat().st_size


def install():
    MODEL_DIRECTORY.parent.mkdir(parents=True,exist_ok=True)
    manifest_path=MODEL_DIRECTORY/'manifest.json'
    # Accept the first setup script's manifest location without moving files.
    if not manifest_path.exists() and (MODEL_DIRECTORY.parent/'manifest.json').exists():
        manifest_path=MODEL_DIRECTORY.parent/'manifest.json'
    if manifest_path.exists():
        manifest=json.loads(manifest_path.read_text())
        if all((MODEL_DIRECTORY/name).is_file() and file_hash(MODEL_DIRECTORY/name)==manifest['files'][name] for name in FILES):
            print('Verified existing local MiniLM model; no download needed.')
            return
        raise SystemExit('Existing embedding files do not match their manifest; preserve and inspect them before replacing.')
    if MODEL_DIRECTORY.exists():
        raise SystemExit('Existing unmanifested model directory; preserve and inspect it before setup.')
    archive=MODEL_DIRECTORY.parent/('download-'+EXPECTED[:16]+'.part')
    # The partial archive survives disconnects. A separate staging directory is
    # used only for extraction, after the complete archive hash is verified.
    with httpx.Client(timeout=60,trust_env=False,follow_redirects=False) as client:
        size=download_archive(client,archive)
    with tempfile.TemporaryDirectory(prefix='setup-',dir=MODEL_DIRECTORY.parent) as staging:
        ready=Path(staging)/'onnx'
        ready.mkdir()
        with tarfile.open(archive,'r:gz') as package:
            members={m.name:m for m in package.getmembers()}
            for name in sorted(FILES):
                member=members.get('onnx/'+name)
                if not member or not member.isfile() or member.size>100*1024*1024:
                    raise ValueError('Unexpected embedding archive structure')
                with package.extractfile(member) as source,(ready/name).open('xb') as destination:
                    shutil.copyfileobj(source,destination)
        manifest={'source':URL,'archive_sha256':EXPECTED,'archive_bytes':size,
            'model':'sentence-transformers/all-MiniLM-L6-v2','format':'ONNX',
            'files':{name:file_hash(ready/name) for name in sorted(FILES)}}
        (ready/'manifest.json').write_text(json.dumps(manifest,indent=2)+'\n',encoding='utf-8')
        # Publish complete verified files and their manifest together. A failed
        # extraction never leaves a partial directory that looks installed.
        ready.rename(MODEL_DIRECTORY)
    print('Verified MiniLM installed locally: '+str(MODEL_DIRECTORY))


def main():
    MODEL_DIRECTORY.parent.mkdir(parents=True,exist_ok=True)
    with (MODEL_DIRECTORY.parent/'.setup.lock').open('a+b') as lock:
        if lock.tell()==0:
            lock.write(b'0');lock.flush()
        lock.seek(0)
        try:
            if sys.platform=='win32':
                import msvcrt
                msvcrt.locking(lock.fileno(),msvcrt.LK_NBLCK,1)
            else:
                import fcntl
                fcntl.flock(lock.fileno(),fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError:
            raise SystemExit('Another embedding setup is active; wait for it to finish.') from None
        # Closing the file releases the OS lock even after setup fails.
        install()


if __name__=='__main__':
    main()
