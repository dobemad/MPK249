"""Convert the controller pages of an NKS preset (.nksf) into a device map for the MPKReborn script.

Usage: python nks_to_map.py <preset.nksf> <out.json>
Put the .json in the script folder, under maps/. Only the NICA chunk (page names, parameter names
and ids) is read; sounds and plugin state are ignored. Mind the licence of the .nksf you convert.
"""
import struct
def unpack(b,i=0):
    t=b[i]
    if t<=0x7f: return t,i+1
    if 0x80<=t<=0x8f: return _map(b,i+1,t&15)
    if 0x90<=t<=0x9f: return _arr(b,i+1,t&15)
    if 0xa0<=t<=0xbf: n=t&31; return b[i+1:i+1+n].decode('utf-8','replace'),i+1+n
    if t>=0xe0: return t-256,i+1
    if t==0xc0: return None,i+1
    if t==0xc2: return False,i+1
    if t==0xc3: return True,i+1
    if t==0xca: return struct.unpack('>f',b[i+1:i+5])[0],i+5
    if t==0xcb: return struct.unpack('>d',b[i+1:i+9])[0],i+9
    if t==0xcc: return b[i+1],i+2
    if t==0xcd: return struct.unpack('>H',b[i+1:i+3])[0],i+3
    if t==0xce: return struct.unpack('>I',b[i+1:i+5])[0],i+5
    if t==0xd0: return struct.unpack('>b',b[i+1:i+2])[0],i+2
    if t==0xd1: return struct.unpack('>h',b[i+1:i+3])[0],i+3
    if t==0xd2: return struct.unpack('>i',b[i+1:i+5])[0],i+5
    if t==0xd9: n=b[i+1]; return b[i+2:i+2+n].decode('utf-8','replace'),i+2+n
    if t==0xda: n=struct.unpack('>H',b[i+1:i+3])[0]; return b[i+3:i+3+n].decode('utf-8','replace'),i+3+n
    if t==0xdc: return _arr(b,i+3,struct.unpack('>H',b[i+1:i+3])[0])
    if t==0xde: return _map(b,i+3,struct.unpack('>H',b[i+1:i+3])[0])
    if t==0xc4: n=b[i+1]; return b[i+2:i+2+n],i+2+n
    raise ValueError(hex(t))
def _arr(b,i,n):
    out=[]
    for _ in range(n):
        v,i=unpack(b,i); out.append(v)
    return out,i
def _map(b,i,n):
    out={}
    for _ in range(n):
        k,i=unpack(b,i); v,i=unpack(b,i); out[k]=v
    return out,i
def chunks(d):
    i=12; res={}
    while i<len(d):
        cid=d[i:i+4].decode(); n=struct.unpack('<I',d[i+4:i+8])[0]
        res[cid]=d[i+8:i+8+n]; i+=8+n+(n&1)
    return res
import sys, json

src, dst = sys.argv[1], sys.argv[2]
c = chunks(open(src,'rb').read())
plid = unpack(c['PLID'],4)[0]; nisi = unpack(c['NISI'],4)[0]
ni = unpack(c['NICA'],4)[0]['ni8']
def key(n):
    w = n.split()
    return ' '.join(w[:-1]) if len(w) > 1 else n
pages = []
for pg in ni:
    params = []; keys = []
    for e in pg:
        if e.get('id') is None or not e.get('name'):
            params.append(None); continue
        params.append({'name': e['name'], 'param': e['name'], 'id': e['id']})
        k = key(e['name'])
        if k not in keys: keys.append(k)
    # page name: groups, shared first word written once ("Osc A1 / A2")
    first = keys[0].split()[0] if keys else ''
    parts = [keys[0]] + [(k[len(first)+1:] if k.split()[0] == first and len(k.split()) > 1 else k) for k in keys[1:]]
    pages.append({'name': ' / '.join(parts), 'params': params})
out = {'devices': [plid.get('pluginName', nisi.get('name'))],
       'source': 'NKS controller mapping "%s" by %s (Native Instruments community NKS User Library), for personal use' % (nisi.get('name'), nisi.get('author')),
       'pages': pages}
open(dst,'w').write(json.dumps(out, indent=1, ensure_ascii=False))
for k, p in enumerate(pages): print(k+1, p['name'])
