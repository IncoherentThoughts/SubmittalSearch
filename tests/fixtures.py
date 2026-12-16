"""Synthetic index fixtures (made-up jobs and text only)."""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from engine import soo  # noqa: E402


def make_index(spec):
    """spec: [(job name, [(file, [(sheet key, [shape text, ...]), ...]), ...]), ...] -> index dict like build_index.
    The sheet key is also the sheet's name, so it decides SOO sheets (engine/soo.py) as build_index does."""
    jobs, shapes = [], []
    for ji, (jname, secs) in enumerate(spec):
        ja = len(shapes)
        jsecs = []
        for file, sheets in secs:
            sa = len(shapes)
            jsh = []
            for key, texts in sheets:
                a = len(shapes)
                for n, t in enumerate(texts):
                    shapes.append([t, f'shape{n + 1}-{n + 1}', str(n + 1), str(n + 1), 10.0 * n, 20.0, 50.0, 10.0,
                                   1 if soo.is_soo(t, key) else 0])
                jsh.append(dict(key=key, page_id=key, name=key, number='', label=key, pictures=1, s=[a, len(shapes)]))
            jsecs.append(dict(file=file, label=file[:-5], sheets=jsh, s=[sa, len(shapes)]))
        jobs.append(dict(id=f'job{ji}', name=jname, source='test', sections=jsecs, s=[ja, len(shapes)]))
    return dict(version=2, jobs=jobs, shapes=shapes)


# Job A: a heat pump chiller plant; Job B: an air handler job; Job C: tags that differ by one digit.
SPEC = [
    ('Job A', [
        ('01 - Plant.vsdx', [
            ('a1', ['HPC-1 Heat Pump Chiller', 'Chilled Water Supply Temp', 'RIB relay', 'S/S']),
            ('a2', ['HPC-2A', 'Pump Heat Exchanger', 'Zone Sensor']),
        ]),
        ('02 - Misc.vsdx', [
            ('a3', ['VFD-1 Variable Frequency Drive', 'Discharge Air Temp']),
        ]),
    ]),
    ('Job B', [
        ('01 - AHU.vsdx', [
            ('b1', ['AHU-1 Supply Fan', 'Discharge Air Temperature', 'heat pump chiller interlock']),
            ('b2', ['RIB-3 fan start/stop', 'Chiller enable']),
        ]),
    ]),
    ('Job C', [
        ('01 - Plant.vsdx', [
            ('c1', ['HPC-10', 'HPC1 lead', 'Chillers', 'Return Valve']),
        ]),
    ]),
]


# SOO text: an SOO sheet, and an SOO block on a controller sheet beside its labels.
SOO_SPEC = [
    ('Job S', [
        ('01 - AHU.vsdx', [
            ('AHU Sequence of Operation', [
                'Supply Fan Run Conditions - Scheduled: the supply fan shall run whenever any zone is occupied and the '
                'freezestat is normal.',
                'AHU-1',
            ]),
            ('AHU-1 Controller', [
                'SF-1 Supply Fan VFD',
                'Exhaust Fan Run Conditions: the controller shall start the exhaust fan whenever the supply fan runs. '
                'Alarms will be provided as follows: exhaust fan failure.',
                'Notes: the exhaust fan relay is mounted in the control panel beside the supply fan VFD terminal strip.',
            ]),
        ]),
    ]),
]
