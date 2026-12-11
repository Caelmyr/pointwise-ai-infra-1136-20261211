import math
from pathlib import Path
import random
import tempfile
import time
import tracemalloc

from ..inspection.service import perform
from ..journal.service import Journal
from .http import dispatch, execute, handler, serve


def demo():
    with tempfile.TemporaryDirectory() as folder:
        store = Journal(Path(folder)/'demo.json')
        execute(store,'load',{'batch':'stand','shard':'rig-a','bins':[[18,4],[22,7]]})
        center = execute(store,'calibrate',{'batch':'stand'})
        execute(store,'queue',{'run':'day','segments':{'first':[['pipe',28,'fine'],['missing',None,'survey']]}})
        ticket = {'run':'day','segment':'first'}
        execute(store,'issue',ticket)
        return {'calibration':center,'received':execute(store,'receive',ticket),'ledger':execute(store,'status',{})}


def bound(rows, maximum):
    if not 1 <= rows <= maximum:
        raise ValueError(f'expected size from 1 to {maximum}')
    return rows


def bench(rows):
    size = bound(rows,16000)
    body = {}
    for begin in range(0,size,1000):
        bins = [[n%253-126,n%7+1] for n in range(begin,min(begin+1000,size))]
        perform(body,'load',{'batch':'shift','shard':f'unit-{begin}','bins':bins})
    millis = []
    tracemalloc.start()
    try:
        for _ in range(7):
            before=time.perf_counter_ns()
            profile = perform(body,'profile',{'batch':'shift'})
            millis.append((time.perf_counter_ns()-before)/1_000_000)
        _, peak = tracemalloc.get_traced_memory()
    finally:
        tracemalloc.stop()
    return {'input_bins':size,'runs':len(millis),'bins_per_second':size*len(millis)/(sum(millis)/1000),
            'p95_ms':sorted(millis)[math.ceil(len(millis)*.95)-1],'peak_bytes':peak,'profile':profile['profile']}


def replay(size,seed):
    iterations = bound(size,512)
    rng = random.Random(seed)
    lowest, highest = None, None
    for iteration in range(iterations):
        level = rng.randint(-100,100)
        a = [[level-2,1],[level,3],[level+2,1]]
        b = a[:]
        rng.shuffle(b)
        images = []
        for bins in (a,b):
            state={}
            perform(state,'load',{'batch':'seen','shard':'west','bins':bins})
            perform(state,'calibrate',{'batch':'seen'})
            perform(state,'queue',{'run':'line','segments':{'first':[['deck',level+8,'fine']]}})
            images.append(perform(state,'issue',{'run':'line','segment':'first'}))
        if images[0]!=images[1]:
            raise AssertionError(f'histogram order changed issued packet {iteration}')
        lowest = level if lowest is None else min(level,lowest)
        highest = level if highest is None else max(level,highest)
    return {'cases':iterations,'seed':seed,'center_range':[lowest,highest]}
