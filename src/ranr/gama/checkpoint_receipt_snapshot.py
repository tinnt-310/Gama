"""Immutable receipt snapshot primitive; future overlay only, not active training."""
from pathlib import Path
import hashlib,os

def seal_snapshot(folder,raw):
    folder=Path(folder);digest=hashlib.sha256(raw).hexdigest()
    path=folder/('acceptance_checkpoint_'+digest+'.pkl')
    try:
        with path.open('xb') as stream:stream.write(raw);stream.flush();os.fsync(stream.fileno())
    except FileExistsError:
        if path.read_bytes()!=raw:raise ValueError('Snapshot conflict; never overwrite')
    if hasattr(os,'O_DIRECTORY'):
        descriptor=os.open(folder,os.O_RDONLY|os.O_DIRECTORY)
        try:os.fsync(descriptor)
        finally:os.close(descriptor)
    return dict(path=str(path),sha256=digest)
