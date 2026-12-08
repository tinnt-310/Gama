"""Optional archival copies; never replace a Collect producer or its raw evidence."""
import gzip
import hashlib
import json
from pathlib import Path


def archive_file(source, destination):
    source, destination = Path(source).resolve(), Path(destination).resolve()
    if source == destination or source.parent in destination.parents:
        raise ValueError('Archive must be outside the raw evidence directory')
    destination.parent.mkdir(parents=True, exist_ok=True)
    original = source.stat()
    digest = hashlib.sha256()
    # Exclusive creation protects previous archives, including interrupted copies.
    with source.open('rb') as raw, destination.open('xb') as target:
        with gzip.GzipFile(filename='', mode='wb', fileobj=target, compresslevel=1, mtime=0) as compressed:
            for block in iter(lambda: raw.read(1024 * 1024), b''):
                digest.update(block)
                compressed.write(block)
    final = source.stat()
    if (original.st_ino, original.st_size, original.st_mtime_ns) != (final.st_ino, final.st_size, final.st_mtime_ns):
        raise ValueError('Source changed during archival; copy is not verified')
    restored = hashlib.sha256()
    restored_size = 0
    with gzip.open(destination, 'rb') as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b''):
            restored.update(block)
            restored_size += len(block)
    if restored.digest() != digest.digest() or restored_size != original.st_size:
        raise ValueError('Lossless roundtrip failed')
    result = dict(status='LOSSLESS_COPY_VERIFIED', source=str(source), archive=str(destination),
                  raw_bytes=original.st_size, archive_bytes=destination.stat().st_size,
                  restored_sha256=restored.hexdigest(), raw_sha256=digest.hexdigest(),
                  raw_preserved=True, usable_as_raw_dataset=False)
    with destination.with_name(destination.name + '.receipt.json').open('x') as receipt:
        json.dump(result, receipt, indent=2)
        receipt.write('\n')
    return result


if __name__ == '__main__':
    import argparse
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('source')
    parser.add_argument('destination')
    args = parser.parse_args()
    print(json.dumps(archive_file(args.source, args.destination), indent=2))
