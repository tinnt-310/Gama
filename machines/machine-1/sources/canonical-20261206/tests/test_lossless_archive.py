import gzip
import hashlib
import pytest
from ranr.gama.lossless_archive import archive_file


def test_exact_bytes_and_raw_identity_preserved(tmp_path):
    source = tmp_path/'raw'/'snapshots.json'
    source.parent.mkdir()
    payload = (b'{"sequence":17,"energy_hex":"0x1.23p-5","event":"arrival"}\n' * 30000) + bytes(range(256))
    source.write_bytes(payload)
    before = source.stat()
    destination = tmp_path/'archive'/'snapshots.json.gz'
    result = archive_file(source, destination)
    assert gzip.decompress(destination.read_bytes()) == payload == source.read_bytes()
    assert source.stat().st_mtime_ns == before.st_mtime_ns
    assert result['raw_sha256'] == hashlib.sha256(payload).hexdigest()
    assert result['archive_bytes'] < result['raw_bytes']
    with pytest.raises(FileExistsError):
        archive_file(source, destination)
    assert gzip.decompress(destination.read_bytes()) == payload


def test_raw_directory_is_not_an_archive_destination(tmp_path):
    source = tmp_path/'raw.json'
    source.write_bytes(b'[]')
    with pytest.raises(ValueError):
        archive_file(source, source.with_suffix('.gz'))
