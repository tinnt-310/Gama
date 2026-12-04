"""Bounded native work, ordered aggregation, and one output owner per run."""
from concurrent.futures import ThreadPoolExecutor, wait, FIRST_COMPLETED
from contextlib import contextmanager
from pathlib import Path


@contextmanager
def output_lock(folder):
    from ._compat import flock_exclusive_nb, flock_unlock

    folder=Path(folder)
    folder.parent.mkdir(parents=True,exist_ok=True)
    with (folder.parent/('.'+folder.name+'.lock')).open('a+') as stream:
        flock_exclusive_nb(stream)
        try:
            yield
        finally:
            flock_unlock(stream)


def ordered_results(fn,items,workers=2,before_launch=lambda:None,*,standing_authority=None):
    if type(workers) is not int or workers < 1:
        raise ValueError('Positive integer native concurrency required')
    if standing_authority is None:
        if workers not in (1,2):raise ValueError('Registered native concurrency is one or two')
    else:
        from .standing_authority import verify_authority
        verify_authority(standing_authority)
    items=list(items);submitted=0;returned=0;pending={};ready={}
    with ThreadPoolExecutor(max_workers=workers) as pool:
        def fill():
            nonlocal submitted
            while submitted<len(items) and len(pending)<workers:
                for future in pending:
                    if future.done() and future.exception() is not None:future.result()
                if standing_authority is not None:
                    verify_authority(standing_authority)
                before_launch()
                pending[pool.submit(fn,items[submitted])]=submitted
                submitted+=1
        fill()
        while pending:
            wait(pending,return_when=FIRST_COMPLETED)
            done=[future for future in pending if future.done()]
            for future in done:
                if future.exception() is not None:future.result()
            for future in done:ready[pending.pop(future)]=future.result()
            fill()
            while returned in ready:
                yield ready.pop(returned)
                returned+=1


def ordered_map(fn,items,workers=2,before_launch=lambda:None,*,standing_authority=None):
    return list(ordered_results(fn,items,workers,before_launch,standing_authority=standing_authority))


def ordered_batches(fn,items,workers=2,before_launch=lambda:None):
    results=ordered_results(fn,items,workers,before_launch)
    try:
        batch=[]
        for result in results:
            batch.append(result)
            if len(batch)==workers:
                yield batch
                batch=[]
        if batch:yield batch
    finally:results.close()
