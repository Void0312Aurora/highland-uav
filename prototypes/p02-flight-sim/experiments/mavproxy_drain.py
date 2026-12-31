#!/usr/bin/env python3
"""Drain MAVProxy 1.8.74's daemon log writer at normal shutdown.

Only shutdown is adapted: stock protocol handlers, settings and logger code run
unchanged. The empty queue item wakes the writer blocked on logqueue_raw.get().
"""
import importlib.metadata
import runpy
import threading

if importlib.metadata.version('MAVProxy') != '1.8.74':
    raise RuntimeError('Review the shutdown adapter before changing MAVProxy version')

try:
    runpy.run_module('MAVProxy.mavproxy', run_name='__main__', alter_sys=True)
except SystemExit:
    thread = next((t for t in threading.enumerate() if t.name == 'log_writer'), None)
    if thread is not None:
        # The target captures the pinned module globals. Keep process teardown
        # outside the critical section until the daemon has flushed and joined.
        state = thread._target.__globals__['mpstate']
        if state.status.exit:
            state.logqueue_raw.put(b'')
            thread.join(timeout=5)
            if thread.is_alive():
                raise RuntimeError('MAVProxy log writer did not stop cleanly')
            state.logfile.flush()
            state.logfile_raw.flush()
            print('P02: MAVProxy log writer drained', flush=True)
    raise
