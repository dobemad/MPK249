"""Checks of the scanner logic that need no plug-in: NKS reading, pages, Live's scan log."""
import json
import os
import struct
import sys
import tempfile

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))
import mpk_synth_scan as m


def pk(v):
    if isinstance(v, bool): return b'\xc3' if v else b'\xc2'
    if isinstance(v, int): return bytes([v]) if 0 <= v < 128 else b'\xce' + struct.pack('>I', v & 0xffffffff)
    if isinstance(v, str):
        b = v.encode()
        return (bytes([0xa0 | len(b)]) if len(b) < 32 else b'\xd9' + bytes([len(b)])) + b
    if isinstance(v, list): return bytes([0x90 | len(v)]) + b''.join(pk(x) for x in v)
    if isinstance(v, dict): return bytes([0x80 | len(v)]) + b''.join(pk(k) + pk(x) for k, x in v.items())


def chunk(cid, obj):
    d = struct.pack('<I', 1) + pk(obj)
    return cid + struct.pack('<I', len(d)) + d + (b'\0' if len(d) & 1 else b'')


PARAMS = [{'index': i, 'id': 100 + i, 'title': t, 'flags': 1} for i, t in enumerate(
    ['Osc 1 Level', 'Osc 1 Tune', 'Filter 1 Cutoff', 'Filter 1 Resonance', 'Filter 1 Env Amount',
     'Amp Attack', 'Amp Decay', 'Amp Sustain', 'Amp Release', 'Filter Env Attack', 'MIDI CC 12', 'Volume'])]


def test_nks():
    pages = [[{'id': 102, 'name': 'Cutoff', 'section': 'FILTER'}, {'id': 103, 'name': 'Reso'}],
             [{'id': 100, 'name': 'Level', 'section': 'OSC'}]]
    body = (chunk(b'NISI', {'author': 'Maker'}) + chunk(b'NICA', {'ni8': pages}) +
            chunk(b'PLID', {'VST.magic': 0, 'VST3.uid': [1, 2, 3, 4], 'pluginName': 'Test Synth'}) +
            chunk(b'PCHK', {'state': 'x' * 40}))
    with tempfile.TemporaryDirectory() as d:
        with open(os.path.join(d, 'a.nksf'), 'wb') as f:
            f.write(b'RIFF' + struct.pack('<I', len(body) + 4) + b'NIKS' + body)
        index, _ = m.index_nks([d])
    assert ('vst3', (1, 2, 3, 4)) in index and ('name', 'test synth') in index and ('vst2', 0) not in index
    got = m.pages_from_nks(index[('vst3', (1, 2, 3, 4))].most_common(1)[0][0], PARAMS)
    assert [p[0] for p in got] == ['Filter', 'Osc'], got
    assert got[0][1][0][0] == 'Cutoff' and got[0][1][0][1]['id'] == 102
    assert m.pages_from_nks(json.dumps([[{'id': 999, 'name': 'X'}]]), PARAMS) is None   # ids of another plug-in


def test_names():
    usable = [p for p in PARAMS if m.usable(p, 'vst3')]
    assert 'MIDI CC 12' not in [p['title'] for p in usable]
    pages = m.pages_from_names(usable)
    main = [s[0] if s else None for s in pages[0][1]]
    assert pages[0][0] == 'Main'
    assert main == ['Filter 1 Cutoff', 'Filter 1 Resonance', 'Filter 1 Env Amount', None,
                    'Amp Attack', 'Amp Decay', 'Amp Sustain', 'Amp Release'], main
    kept, order = m.limit_pages(pages)
    assert len(order) == len(set(order)) <= m.LIVE_MAX_PARAMS
    smap = m.build_map('Test', kept, order, 'test')
    assert smap['pages'][0]['params'][0] == {'name': 'Filter 1 Cutoff', 'param': 'Filter 1 Cutoff', 'index': 1}
    appc = m.build_appc('device:vst3:instr:x?n=Test', kept, order, {p['id']: p for p in PARAMS})
    ids = [p['id'] for g in appc['groups'] for p in g['parameters']]
    assert ids == order


def test_live_log():
    log = ('2026-12-03T23:49:25: info: VST2: found: Sylenth1\n'
           '   device-class-id: device:vst:instr:1937337393?n=Sylenth1\n'
           '   path: "C:/Program Files\\VstPlugins\\LennarDigital\\Sylenth1.dll"\n'
           '2026-12-03T23:49:20: info: VST3: found: Diva\n   vendor: u-he\n'
           '   device-class-id: device:vst3:instr:d39d5b69-d6af-42fa-1234-567844695661?n=Diva\n'
           '   path: "C:/Program Files\\Common Files\\VST3\\Diva(x64).vst3"\n')
    with tempfile.TemporaryDirectory() as d:
        pref = os.path.join(d, 'Ableton', 'Live 13.0', 'Preferences')
        os.makedirs(pref)
        with open(os.path.join(pref, 'PluginScanner.txt'), 'w') as f:
            f.write(log)
        os.environ['APPDATA'] = d
        found = {v['name']: v for v in m.live_plugins().values()}
    assert found['Diva']['vendor'] == 'u-he' and found['Diva']['format'] == 'vst3'
    assert found['Sylenth1']['device_id'] == 'device:vst:instr:1937337393?n=Sylenth1'


if __name__ == '__main__':
    for name, fn in list(globals().items()):
        if name.startswith('test_'):
            fn()
            print('ok', name)
