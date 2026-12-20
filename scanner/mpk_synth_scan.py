"""MPK Reborn synth scanner.

Finds the instrument plug-ins that Ableton Live knows, reads every parameter of each one with
plugin_dump(.exe), and writes for each synth:

  * a Live plug-in configuration (Default.appc), so Live shows the parameters without Configure;
  * a knob map for the MPKReborn script (maps/<synth>.json), 8 parameters per page.

The pages come from the synth's NKS controller pages when an NKS preset of that synth is found on
the computer (the pages the maker chose for Komplete Kontrol), otherwise they are built from the
parameter names (first page: cutoff, resonance and the amp envelope; then one page per section).

By default nothing is installed: the files go to the output folder (scan-output next to this
program) so they can be checked first. Add --install to copy them into Live's User Library.
Files that already exist there are kept unless --force is given (the old file is renamed .bak).

Usage:
  mpk_synth_scan [--only NAME[,NAME]] [--out DIR] [--install] [--force]
                 [--nks-dir DIR] [--plugin PATH] [--user-library DIR] [--timeout SECONDS]

The NKS files of a synth are third-party content: the maps made from them are for your own use.
"""
import argparse
import collections
import glob
import json
import os
import re
import shutil
import struct
import subprocess
import sys
import urllib.parse

LIVE_MAX_PARAMS = 128          # Live shows at most 128 parameters of a plug-in
SKIP_FLAGS = (1 << 1) | (1 << 4) | (1 << 15) | (1 << 16)   # VST3 read-only, hidden, program change, bypass
JUNK = re.compile(r'^\s*$|^-+$|^(midi ?)?cc ?\d+|^param(eter)? ?\d*$|^reserved|^unused|^not used|^bypass$|'
                  r'^program$|^#\d+$|^ctrl ?\d+$|^vst ?param', re.I)


def log(*a):
    print(*a, flush=True)


# --------------------------------------------------------------------------------------------
# Plug-ins known to Live: its own scan log has each plug-in's path and Live's device id

def live_preference_dirs():
    root = os.path.join(os.environ.get('APPDATA', ''), 'Ableton')
    dirs = glob.glob(os.path.join(root, 'Live *', 'Preferences'))
    return sorted(dirs, key=lambda d: os.path.getmtime(d), reverse=True)


def live_plugins():
    """{normalised path: {'path', 'device_id', 'name', 'format', 'kind', 'vendor'}} from PluginScanner.txt."""
    found = {}
    for pref in live_preference_dirs():
        log_file = os.path.join(pref, 'PluginScanner.txt')
        if not os.path.isfile(log_file):
            continue
        cur = {}
        with open(log_file, encoding='utf-8', errors='replace') as f:
            for line in f:
                m = re.search(r'(VST3?): found: (.*)$', line)
                if m:
                    cur = {'format': m.group(1).lower(), 'name': m.group(2).strip()}
                    continue
                s = line.strip()
                if s.startswith('vendor:'):
                    cur['vendor'] = s[7:].strip()
                elif s.startswith('device-class-id:'):
                    did = s.split(':', 1)[1].strip()
                    cur.setdefault('ids', []).append(did)
                elif s.startswith('path:') and cur.get('ids'):
                    path = s[5:].strip().strip('"').replace('/', '\\') if os.name == 'nt' else s[5:].strip().strip('"')
                    for did in cur['ids']:
                        parts = did.split(':')         # device:vst3:instr:<uid>?n=<name>
                        kind = parts[2] if len(parts) > 3 else ''
                        name = urllib.parse.unquote(did.split('?n=', 1)[1]) if '?n=' in did else cur.get('name')
                        found[(norm(path), name)] = {'path': path, 'device_id': did, 'name': name,
                                                     'format': parts[1], 'kind': kind, 'vendor': cur.get('vendor', '')}
                    cur = {}
        if found:
            log('Live plug-in list: %s' % log_file)
            break
    return found


def norm(path):
    return os.path.normcase(os.path.normpath(path))


def new_in_folders(known, extra_vst3):
    """Plug-ins in the VST3 folder (and the VST2 folders Live uses) that Live has not scanned yet."""
    seen = {norm(t['path']) for t in known}
    vst3 = [os.path.join(os.environ.get('COMMONPROGRAMFILES', r'C:\Program Files\Common Files'), 'VST3')] + list(extra_vst3)
    vst2 = set()
    for t in known:
        if t['format'] == 'vst':
            parts = os.path.normpath(t['path']).split(os.sep)
            for k, part in enumerate(parts):
                if part.lower() in ('vstplugins', 'vst2', 'vst', 'steinberg'):
                    vst2.add(os.sep.join(parts[:k + 1]))
                    break
    out = []
    for root, ext in [(r, '.vst3') for r in vst3] + [(r, '.dll') for r in sorted(vst2)]:
        if not os.path.isdir(root):
            continue
        for dirpath, dirnames, filenames in os.walk(root):
            if ext == '.vst3':
                for d in list(dirnames):                  # a .vst3 bundle is a folder
                    if d.lower().endswith('.vst3'):
                        dirnames.remove(d)
                        filenames.append(d)
            for fn in filenames:
                path = os.path.join(dirpath, fn)
                if fn.lower().endswith(ext) and norm(path) not in seen:
                    seen.add(norm(path))
                    out.append({'path': path, 'device_id': None, 'name': None, 'kind': '?', 'vendor': '',
                                'format': 'vst3' if ext == '.vst3' else 'vst'})
    if out:
        log('Not yet scanned by Live: %s' % ', '.join(os.path.basename(t['path']) for t in out))
    return out


# --------------------------------------------------------------------------------------------
# Parameters of one plug-in, read by plugin_dump in its own process

def dump_tool():
    here = getattr(sys, '_MEIPASS', os.path.dirname(os.path.abspath(__file__)))
    for name in ('plugin_dump.exe', 'plugin_dump'):
        for d in (here, os.path.dirname(os.path.abspath(sys.argv[0])), os.path.join(here, 'plugin_dump')):
            p = os.path.join(d, name)
            if os.path.isfile(p):
                return p
    sys.exit('plugin_dump not found next to the scanner')


def dump_plugin(path, timeout):
    try:
        r = subprocess.run([dump_tool(), path], capture_output=True, timeout=timeout)
    except subprocess.TimeoutExpired:
        return {'error': 'no answer after %d s' % timeout}
    try:
        return json.loads(r.stdout.decode('utf-8', 'replace'))
    except ValueError:
        return {'error': 'plug-in stopped (exit code %s)' % r.returncode}


# --------------------------------------------------------------------------------------------
# NKS presets (.nksf): RIFF "NIKS" with msgpack chunks NISI (info), NICA (controller pages), PLID

def unpack(b, i=0):
    t = b[i]
    if t <= 0x7f: return t, i + 1
    if 0x80 <= t <= 0x8f: return _map(b, i + 1, t & 15)
    if 0x90 <= t <= 0x9f: return _arr(b, i + 1, t & 15)
    if 0xa0 <= t <= 0xbf: n = t & 31; return b[i + 1:i + 1 + n].decode('utf-8', 'replace'), i + 1 + n
    if t >= 0xe0: return t - 256, i + 1
    if t == 0xc0: return None, i + 1
    if t == 0xc2: return False, i + 1
    if t == 0xc3: return True, i + 1
    if t == 0xc4: n = b[i + 1]; return b[i + 2:i + 2 + n], i + 2 + n
    if t == 0xc5: n = struct.unpack('>H', b[i + 1:i + 3])[0]; return b[i + 3:i + 3 + n], i + 3 + n
    if t == 0xc6: n = struct.unpack('>I', b[i + 1:i + 5])[0]; return b[i + 5:i + 5 + n], i + 5 + n
    if t == 0xca: return struct.unpack('>f', b[i + 1:i + 5])[0], i + 5
    if t == 0xcb: return struct.unpack('>d', b[i + 1:i + 9])[0], i + 9
    if t == 0xcc: return b[i + 1], i + 2
    if t == 0xcd: return struct.unpack('>H', b[i + 1:i + 3])[0], i + 3
    if t == 0xce: return struct.unpack('>I', b[i + 1:i + 5])[0], i + 5
    if t == 0xcf: return struct.unpack('>Q', b[i + 1:i + 9])[0], i + 9
    if t == 0xd0: return struct.unpack('>b', b[i + 1:i + 2])[0], i + 2
    if t == 0xd1: return struct.unpack('>h', b[i + 1:i + 3])[0], i + 3
    if t == 0xd2: return struct.unpack('>i', b[i + 1:i + 5])[0], i + 5
    if t == 0xd3: return struct.unpack('>q', b[i + 1:i + 9])[0], i + 9
    if t == 0xd9: n = b[i + 1]; return b[i + 2:i + 2 + n].decode('utf-8', 'replace'), i + 2 + n
    if t == 0xda: n = struct.unpack('>H', b[i + 1:i + 3])[0]; return b[i + 3:i + 3 + n].decode('utf-8', 'replace'), i + 3 + n
    if t == 0xdb: n = struct.unpack('>I', b[i + 1:i + 5])[0]; return b[i + 5:i + 5 + n].decode('utf-8', 'replace'), i + 5 + n
    if t == 0xdc: return _arr(b, i + 3, struct.unpack('>H', b[i + 1:i + 3])[0])
    if t == 0xdd: return _arr(b, i + 5, struct.unpack('>I', b[i + 1:i + 5])[0])
    if t == 0xde: return _map(b, i + 3, struct.unpack('>H', b[i + 1:i + 3])[0])
    if t == 0xdf: return _map(b, i + 5, struct.unpack('>I', b[i + 1:i + 5])[0])
    raise ValueError('msgpack type %02x' % t)


def _arr(b, i, n):
    out = []
    for _ in range(n):
        v, i = unpack(b, i)
        out.append(v)
    return out, i


def _map(b, i, n):
    out = {}
    for _ in range(n):
        k, i = unpack(b, i)
        v, i = unpack(b, i)
        out[k] = v
    return out, i


def read_nks_head(path):
    """(PLID, NISI, NICA) of a .nksf, reading only those chunks (the sound data is skipped)."""
    want = {b'PLID': None, b'NISI': None, b'NICA': None}
    with open(path, 'rb') as f:
        head = f.read(12)
        if len(head) < 12 or head[:4] != b'RIFF' or head[8:12] != b'NIKS':
            return None
        while True:
            h = f.read(8)
            if len(h) < 8:
                break
            cid, n = h[:4], struct.unpack('<I', h[4:])[0]
            if cid in want:
                want[cid] = f.read(n)
                if all(v is not None for v in want.values()):
                    break
            else:
                f.seek(n, 1)
            if n & 1:
                f.seek(1, 1)
    try:
        plid = unpack(want[b'PLID'], 4)[0] if want[b'PLID'] else {}
        nisi = unpack(want[b'NISI'], 4)[0] if want[b'NISI'] else {}
        nica = unpack(want[b'NICA'], 4)[0] if want[b'NICA'] else {}
    except Exception:
        return None
    return plid, nisi, nica


def nks_roots(extra):
    roots = list(extra)
    home = os.path.expanduser('~')
    roots += [os.path.join(home, 'Documents', 'Native Instruments'),
              os.path.join(os.environ.get('PUBLIC', r'C:\Users\Public'), 'Documents', 'Native Instruments'),
              os.path.join(os.environ.get('PROGRAMDATA', r'C:\ProgramData'), 'Native Instruments')]
    # Folders of the presets that Komplete Kontrol has indexed (its database lists every file)
    local = os.environ.get('LOCALAPPDATA', '')
    for db in glob.glob(os.path.join(local, 'Native Instruments', 'Komplete Kontrol', '*.db*')):
        roots += komplete_db_dirs(db)
    # Content folders registered by Native Access (one registry key per product)
    roots += registry_content_dirs()
    seen, out = set(), []
    for r in roots:
        if r and os.path.isdir(r) and norm(r) not in seen:
            seen.add(norm(r))
            out.append(r)
    return out


def komplete_db_dirs(db):
    dirs = set()
    try:
        import sqlite3
        con = sqlite3.connect('file:%s?mode=ro' % db, uri=True)
        for (table,) in con.execute("select name from sqlite_master where type='table'"):
            cols = [c[1] for c in con.execute('pragma table_info("%s")' % table)]
            for c in cols:
                try:
                    rows = con.execute('select distinct "%s" from "%s" where "%s" like \'%%.nksf\' limit 5000' % (c, table, c))
                    for (v,) in rows:
                        dirs.add(os.path.dirname(str(v)))
                except Exception:
                    pass
        con.close()
    except Exception:
        pass
    # keep only top folders (one walk each)
    out = []
    for d in sorted(dirs, key=len):
        if not any(norm(d).startswith(norm(o) + os.sep) for o in out):
            out.append(d)
    return out


def registry_content_dirs():
    out = []
    try:
        import winreg
    except ImportError:
        return out
    for hive in (winreg.HKEY_LOCAL_MACHINE, winreg.HKEY_CURRENT_USER):
        try:
            key = winreg.OpenKey(hive, r'SOFTWARE\Native Instruments')
        except OSError:
            continue
        i = 0
        while True:
            try:
                sub = winreg.EnumKey(key, i)
            except OSError:
                break
            i += 1
            try:
                k = winreg.OpenKey(key, sub)
                for name in ('ContentDir', 'InstallDir'):
                    try:
                        out.append(winreg.QueryValueEx(k, name)[0])
                    except OSError:
                        pass
            except OSError:
                pass
    return out


def plid_keys(plid):
    """Identifiers in a PLID chunk: ('vst2', magic) and/or ('vst3', (4 words))."""
    keys = []
    for k, v in (plid or {}).items():
        kl = str(k).lower()
        if 'vst3' in kl and isinstance(v, (list, tuple)) and len(v) == 4:
            keys.append(('vst3', tuple(int(x) & 0xffffffff for x in v)))
        elif kl.startswith('vst') and isinstance(v, int) and v:
            keys.append(('vst2', v & 0xffffffff))
    if (plid or {}).get('pluginName'):
        keys.append(('name', str(plid['pluginName']).lower()))   # same synth in the other format
    return keys


def index_nks(roots, max_files=200000):
    """{key: Counter(serialised NICA pages)} for every plug-in that has NKS presets."""
    by_key = collections.defaultdict(collections.Counter)
    names = {}
    files = 0
    for root in roots:
        log('NKS: looking in %s' % root)
        for dirpath, _, filenames in os.walk(root):
            for fn in filenames:
                if not fn.lower().endswith('.nksf'):
                    continue
                files += 1
                if files > max_files:
                    return by_key, names
                try:
                    r = read_nks_head(os.path.join(dirpath, fn))
                except OSError:
                    continue
                if not r:
                    continue
                plid, nisi, nica = r
                pages = nica.get('ni8') if isinstance(nica, dict) else None
                if not pages:
                    continue
                for key in plid_keys(plid):
                    if sum(by_key[key].values()) < 50:      # 50 presets are enough to see the usual pages
                        by_key[key][json.dumps(pages, sort_keys=True)] += 1
                        names[key] = nisi.get('author') or nisi.get('vendor') or ''
    return by_key, names


# --------------------------------------------------------------------------------------------
# Pages

def usable(p, fmt):
    if fmt == 'vst3' and (p.get('flags', 1) & SKIP_FLAGS or not p.get('flags', 1) & 1):
        return False
    return not JUNK.search(p.get('title', ''))


def pages_from_nks(pages_json, params):
    """Pages from NKS, or None when its ids do not match this plug-in's parameters."""
    by_id = {p['id']: p for p in params}
    pages, wanted, found = [], 0, 0
    last_section = ''
    for pg in json.loads(pages_json):
        slots = []
        section = ''
        for e in pg[:8]:
            if isinstance(e, dict) and e.get('id') is not None:
                wanted += 1
            p = by_id.get(e.get('id')) if isinstance(e, dict) else None
            if p is None:
                slots.append(None)
                continue
            found += 1
            section = section or e.get('section') or ''
            slots.append((e.get('name') or p['title'], p))
        if section:
            last_section = section.title() if section.isupper() else section
        if any(slots):
            pages.append([last_section, slots + [None] * (8 - len(slots))])
    if not wanted or found < 0.8 * wanted:
        return None
    for i, pg in enumerate(pages):
        if not pg[0]:
            words = [s[0].split()[0] for s in pg[1] if s]
            pg[0] = collections.Counter(words).most_common(1)[0][0] if words else 'Page %d' % (i + 1)
    return pages


MAIN_SLOTS = [
    r'cut ?off|^(filter|flt|vcf|f) ?(1|a)? ?freq|freq(uency)?$',
    r'reso|emphasis|^(filter|flt|vcf|f) ?(1|a)? ?q$',
    r'(filter|flt|vcf).*(env|eg)|(env|eg).*(amount|amt|depth)|contour',
    r'drive|key ?(track|follow)|kybd',
    r'attack|\batt\b|\batk\b', r'decay|\bdec\b|\bdcy\b', r'sustain|\bsus\b', r'release|\brel\b|\brls\b',
]
AMP = re.compile(r'amp|vca|volume|env(elope)? ?1\b|eg ?1\b|^env a\b|^aeg', re.I)
HIGHPASS = re.compile(r'\bhp|high ?pass|lo(w)? ?cut|hi(gh)? ?cut', re.I)
SECTION = re.compile(r'^(lfo ?\d*|osc ?\d*|env ?\d*|eg ?\d*|amp|vca|vcf|vco ?\d*|dco|filter|flt|chorus|delay|reverb|arp|'
                     r'mod|sub ?osc|noise|porta(mento)?|pitch|square|saw|fx ?\d*|eq)', re.I)
FILT = re.compile(r'filter|flt|vcf|cut ?off|freq', re.I)


def pick_main(params):
    chosen, used = [], set()
    for k, rx in enumerate(MAIN_SLOTS):
        rx = re.compile(rx, re.I)
        cands = [p for p in params if rx.search(p['title']) and p['id'] not in used]
        if k < 2:               # filter: low-pass "filter 1" / "A" before high-pass and the others
            cands.sort(key=lambda p: (bool(HIGHPASS.search(p['title'])), not FILT.search(p['title']) and k == 1,
                                      not re.search(r'1|\bA\b', p['title'])))
        if k == 2:              # the envelope amount, not one of its stages
            cands = [p for p in cands if not re.search(r'attack|decay|sustain|release|\batt\b|\bdec\b|\brel\b', p['title'], re.I)]
        if k in (2, 3):         # "Filter Contour" before "Filter Contour Bias"
            cands.sort(key=lambda p: len(p['title']))
        if k >= 4:              # envelope: the amp envelope first
            cands.sort(key=lambda p: (not AMP.search(p['title']), bool(FILT.search(p['title']))))
        p = cands[0] if cands else None
        if p:
            used.add(p['id'])
        chosen.append((p['title'], p) if p else None)
    return chosen if sum(1 for c in chosen if c) >= 3 else None


def group_key(title):
    w = re.split(r'[\s_:.]+', title.strip())
    if len(w) >= 3 and (len(w[1]) <= 3 or re.search(r'\d', w[1])):
        return ' '.join(w[:2])          # "Osc A1 Volume", "Envelope 1 Attack"
    if len(w) >= 2:
        return w[0]
    m = SECTION.match(title)            # one word, e.g. "LFO1RATE", "AMPATTACK"
    return m.group(1).upper() if m else title


def pages_from_names(params, main=True):
    pages = []
    main = pick_main(params) if main else None
    if main:
        pages.append(['Main', main])
    groups = collections.OrderedDict()
    for p in params:
        groups.setdefault(group_key(p['title']), []).append(p)
    pending = None
    for key, ps in groups.items():
        chunks = [ps[i:i + 8] for i in range(0, len(ps), 8)]
        for n, ch in enumerate(chunks):
            name = key if len(chunks) == 1 else '%s %d' % (key, n + 1)
            if pending and len(pending[1]) + len(ch) <= 8:
                first = pending[0].split(' / ')[0].rstrip('+')
                pending = [first + ' / ' + name if ' / ' not in pending[0] else first + '+', pending[1] + ch]
                continue
            if pending:
                pages.append([pending[0], [(p['title'], p) for p in pending[1]] + [None] * (8 - len(pending[1]))])
            pending = [name, ch]
    if pending:
        pages.append([pending[0], [(p['title'], p) for p in pending[1]] + [None] * (8 - len(pending[1]))])
    return pages


def limit_pages(pages):
    """Keep the pages whose parameters fit in Live's 128; the order of first use is Live's order."""
    order, kept = [], []
    for name, slots in pages:
        new = [s[1]['id'] for s in slots if s and s[1]['id'] not in order]
        new = list(dict.fromkeys(new))
        if len(order) + len(new) > LIVE_MAX_PARAMS:
            continue
        order += new
        kept.append((name, slots))
    return kept, order


# --------------------------------------------------------------------------------------------
# Output files

def safe(name):
    return re.sub(r'[<>:"/\\|?*]', '_', name).strip() or 'plugin'


def build_appc(device_id, pages, order, by_id):
    groups, placed = [], set()
    for name, slots in pages:
        params = []
        for k, s in enumerate(slots):
            if not s or s[1]['id'] in placed:
                continue
            placed.add(s[1]['id'])
            params.append({'name': s[0][:32], 'id': s[1]['id'], 'x-slot': k % 4, 'y-slot': k // 4})
        if params:
            groups.append({'name': name[:32], 'parameters': params})
    return {'id': 'application/vnd.ableton.plugin-configuration', 'version': '1.0', 'device-id': device_id,
            'mpe-enabled': False, 'mpe-settings': {'zone-type': 0, 'first-note-channel': 1, 'last-note-channel': 15},
            'groups': groups}


def build_map(name, pages, order, source):
    live_index = {pid: k + 1 for k, pid in enumerate(order)}      # Live's parameter 0 is "Device On"
    out_pages = []
    for pname, slots in pages:
        params = []
        for s in slots:
            if not s:
                params.append(None)
                continue
            params.append({'name': s[0], 'param': s[1]['title'], 'index': live_index[s[1]['id']]})
        out_pages.append({'name': pname, 'params': params})
    return {'devices': [name], 'source': source, 'pages': out_pages}


def write_json(path, data):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, 'w', encoding='utf-8') as f:
        json.dump(data, f, indent=1, ensure_ascii=False)


def install(src, dst, force):
    if os.path.exists(dst):
        if not force:
            log('   kept the existing %s (use --force to replace it)' % dst)
            return
        shutil.copy2(dst, dst + '.bak')
    os.makedirs(os.path.dirname(dst), exist_ok=True)
    shutil.copy2(src, dst)
    log('   installed %s' % dst)


# --------------------------------------------------------------------------------------------

def main():
    ap = argparse.ArgumentParser(description='Make Live configurations and MPKReborn knob maps for your synths.')
    ap.add_argument('--only', default='', help='comma-separated synth names (default: every instrument)')
    ap.add_argument('--out', default=os.path.join(os.path.dirname(os.path.abspath(sys.argv[0])), 'scan-output'))
    ap.add_argument('--install', action='store_true', help="copy the results into Live's User Library")
    ap.add_argument('--force', action='store_true', help='replace files that already exist (keeps a .bak)')
    ap.add_argument('--nks-dir', action='append', default=[], help='extra folder with NKS presets')
    ap.add_argument('--no-nks', action='store_true', help='build every map from the parameter names')
    ap.add_argument('--plugin', action='append', default=[], help='scan this plug-in file (no Live log needed)')
    ap.add_argument('--user-library', default=os.path.join(os.path.expanduser('~'), 'Documents', 'Ableton', 'User Library'))
    ap.add_argument('--script', default='MPKReborn', help='script folder under Remote Scripts')
    ap.add_argument('--timeout', type=int, default=90)
    ap.add_argument('--vst3-dir', action='append', default=[], help='extra VST3 folder to look in')
    ap.add_argument('--no-folders', action='store_true', help="only the plug-ins in Live's scan log")
    ap.add_argument('--no-pause', action='store_true', help='do not wait for Enter at the end')
    a = ap.parse_args()
    try:
        run(a)
    finally:
        if getattr(sys, 'frozen', False) and not a.no_pause:
            input('\nPress Enter to close.')


def run(a):

    only = {s.strip().lower() for s in a.only.split(',') if s.strip()}
    targets = list(live_plugins().values())
    if not a.no_folders:
        targets += new_in_folders(targets, a.vst3_dir)
    for path in a.plugin:
        targets.append({'path': path, 'device_id': None, 'name': None, 'format': 'vst3' if path.lower().endswith('.vst3') else 'vst',
                        'kind': 'instr', 'vendor': ''})
    targets = [t for t in targets if t['kind'] in ('instr', '?') and (not only or (t['name'] or '').lower() in only
                                                              or os.path.splitext(os.path.basename(t['path']))[0].lower() in only)]
    if not targets:
        sys.exit('No instrument to scan. Open Live once so it scans your plug-ins, or pass --plugin <file>.')
    names = [t['name'] or os.path.basename(t['path']) for t in targets if t['name'] != 'MPK249 Layouts']
    log('Synths: %s' % ', '.join(names))

    nks, nks_authors = ({}, {}) if a.no_nks else index_nks(nks_roots(a.nks_dir))
    if not a.no_nks:
        log('NKS: presets found for %d plug-ins' % len(nks))

    report = []
    dumps = {}
    for t in targets:
        if t['name'] == 'MPK249 Layouts':
            continue
        if norm(t['path']) not in dumps:
            log('\nReading %s ...' % t['path'])
            dumps[norm(t['path'])] = dump_plugin(t['path'], a.timeout)
        d = dumps[norm(t['path'])]
        if d.get('error'):
            log('   skipped: %s' % d['error'])
            report.append('%s: skipped (%s)' % (t['name'] or t['path'], d['error']))
            continue
        plugs = d.get('plugins', [])
        if t['device_id'] and t['format'] == 'vst3':
            uid = t['device_id'].split(':')[3].split('?')[0]
            plugs = [p for p in plugs if p.get('uid') == uid] or [p for p in plugs if p.get('name') == t['name']]
        plugs = [p for p in plugs if p.get('category') == 'instr' or 'Instrument' in p.get('subCategories', '')]
        for p in plugs:
            fmt = d['format']
            name = t['name'] or p['name']
            vendor = t.get('vendor') or p.get('vendor') or d.get('factoryVendor') or ''
            if fmt == 'vst3':
                device_id = t['device_id'] or 'device:vst3:instr:%s?n=%s' % (p['uid'], urllib.parse.quote(name))
                key = ('vst3', tuple(int(x) & 0xffffffff for x in p['uidInts']))
            else:
                device_id = t['device_id'] or 'device:vst:instr:%d?n=%s' % (p['uniqueId'], urllib.parse.quote(name))
                key = ('vst2', p['uniqueId'] & 0xffffffff)
            params = [x for x in p['params'] if usable(x, fmt)]
            all_params = p['params']
            pages = None
            for k in (key, ('name', name.lower()), ('name', p['name'].lower())):
                if nks.get(k):
                    pages = pages_from_nks(nks[k].most_common(1)[0][0], all_params)
                    if pages:
                        key = k
                        source = 'NKS controller pages found on this computer (%s), for personal use' % (nks_authors.get(k) or 'NKS')
                        break
            if pages:
                # the maker's pages first, then the other parameters by section (Live's 128 allowing)
                taken = {sl[1]['id'] for _, slots in pages for sl in slots if sl}
                pages += [pg for pg in pages_from_names([x for x in params if x['id'] not in taken], main=False)]
            else:
                pages = pages_from_names(params)
                source = 'Built by mpk_synth_scan from the parameter names'
            pages, order = limit_pages(pages)
            if not order:
                log('   %s: no parameter to put on the knobs, skipped' % name)
                report.append('%s: no usable parameter' % name)
                continue
            by_id = {x['id']: x for x in all_params}
            appc = build_appc(device_id, pages, order, by_id)
            smap = build_map(name, pages, order, source)
            folder = 'VST3s' if fmt == 'vst3' else 'VSTs'
            rel_appc = os.path.join('Defaults', 'Plug-In Configurations', folder,
                                    *([safe(vendor)] if fmt == 'vst3' and vendor else []), safe(name), 'Default.appc')
            rel_map = os.path.join('Remote Scripts', a.script, 'maps', safe(name) + '.json')
            write_json(os.path.join(a.out, rel_appc), appc)
            write_json(os.path.join(a.out, rel_map), smap)
            write_json(os.path.join(a.out, 'parameters', safe(name) + '.json'), p)
            line = '%s (%s, %d parameters): %d pages, %d in Live, from %s' % (
                name, fmt.upper(), len(all_params), len(pages), len(order), 'NKS' if source.startswith('NKS') else 'names')
            log('   ' + line)
            for pname, slots in pages[:3]:
                log('     %s: %s' % (pname, ', '.join(s[0] for s in slots if s)))
            report.append(line)
            if a.install:
                install(os.path.join(a.out, rel_appc), os.path.join(a.user_library, rel_appc), a.force)
                install(os.path.join(a.out, rel_map), os.path.join(a.user_library, rel_map), a.force)

    os.makedirs(a.out, exist_ok=True)
    with open(os.path.join(a.out, 'report.txt'), 'w', encoding='utf-8') as f:
        f.write('\n'.join(report) + '\n')
    log('\nDone. Results in %s' % a.out)
    if not a.install:
        log('Nothing was installed. Check the files, then run again with --install.')


if __name__ == '__main__':
    main()
