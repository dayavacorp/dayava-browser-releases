#!/usr/bin/env python3
"""Собирает списки Adblock Plus в компактный формат для движка ext/engine.js.
   python3 compile_filters.py <папка со списками> <куда писать>"""
import re, sys, os, json, collections
src, out = sys.argv[1], sys.argv[2]
TYPES = {'script':'s','image':'i','stylesheet':'c','object':'o','xmlhttprequest':'x','subdocument':'f',
         'ping':'p','websocket':'w','media':'m','font':'t','other':'z','popup':'P','document':'D'}
SKIP = {'csp','rewrite','redirect','removeparam','replace','header','webrtc','genericblock','sitekey','permissions'}
dom, dom3 = set(), set()
net, exc = [], []
gen, spec, gexc = [], [], []
nohide = set()
bad = collections.Counter()
HOST = re.compile(r'^[a-z0-9.\-]+$')

def lines():
    for n in ('easylist.txt','ruadlist.txt'):
        yield from open(os.path.join(src,n), encoding='utf-8')
    use = False
    for l in open(os.path.join(src,'easyprivacy.txt'), encoding='utf-8'):
        m = re.match(r'!-+ \*\*\* (\S+) \*\*\*', l) or re.match(r'! \*\*\* (\S+) \*\*\*', l)
        if m: use = 'cname' not in m.group(1) and 'mining' not in m.group(1)
        elif use or l.startswith('@@'): yield l

def tokens(p, start_anch, end_anch):
    r = []
    for m in re.finditer(r'[a-z0-9%]{3,}', p):
        a, b = m.start(), m.end()
        if a == 0 and not start_anch: continue
        if a > 0 and p[a-1] == '*': continue
        if b == len(p) and not end_anch: continue
        if b < len(p) and p[b] == '*': continue
        r.append(m.group(0))
    return r

seen = set()
for l in lines():
    l = l.strip()
    if not l or l[0] in '![' or l in seen: continue
    seen.add(l)
    m = re.match(r'^([^#\s]*)#(@?)#(.+)$', l)
    if m and '#?#' not in l and '#$#' not in l:
        d, ex, sel = m.groups()
        if ':-abp-' in sel or '+js(' in sel or sel.startswith('^') or ':style(' in sel or '{' in sel: bad['cosm']+=1; continue
        if ex: gexc.append((d, sel)); continue
        pos = [x for x in d.split(',') if x and x[0] != '~']
        if pos: spec.append((d, sel))
        else:
            mm = re.match(r'^([.#])((?:[\w-]|\\.)+)', sel)
            if mm and '\\' not in mm.group(2) and not d: gen.append((mm.group(1)+mm.group(2), sel))
            else: bad['gen-complex']+=1
        continue
    if re.search(r'#[@?$%]*#|#\$#|#\?#', l) and '||' not in l[:4]: bad['ext']+=1; continue
    ex = l.startswith('@@')
    if ex: l = l[2:]
    opts = ''
    m = re.search(r'\$(~?[\w-]+(?:=[^$]*)?(?:,~?[\w-]+(?:=[^$]*)?)*)$', l)
    if m and not (l.startswith('/') and l.endswith('/')): opts, l = m.group(1), l[:m.start()]
    inc, neg, third, doms, imp, drop, hideonly = '', '', 0, '', 0, False, False
    for o in filter(None, opts.split(',')):
        n = o[0]=='~'; k, _, v = o.lstrip('~').partition('=')
        k = k.lower()
        if k in ('third-party','3p'): third = -1 if n else 1
        elif k == 'domain': doms = v.lower()
        elif k == 'important': imp = 1
        elif k == 'match-case': pass
        elif k in ('elemhide','generichide','ehide','ghide'): hideonly = True
        elif k in TYPES:
            if n: neg += TYPES[k]
            else: inc += TYPES[k]
        else: drop = True
    if drop: bad['opt']+=1; continue
    p = l.lower()
    if hideonly and not inc:
        h = p.replace('|','').rstrip('^')
        if ex and HOST.match(h): nohide.add(h)
        continue
    if ex and inc == 'D':
        h = p.replace('|','').rstrip('^')
        if HOST.match(h): nohide.add('!'+h)
        continue
    pure = re.match(r'^\|\|([a-z0-9.\-]+)\^?$', p)
    if pure and not ex and not doms and not inc and not neg and not imp and '.' in pure.group(1) and p.endswith('^'):
        if third == 1: dom3.add(pure.group(1)); continue
        if third == 0: dom.add(pure.group(1)); continue
    if len(p.strip('*|^')) < 3 and not doms: bad['short']+=1; continue
    (exc if ex else net).append((p, inc, neg, third, doms))

# домены, уже накрытые родителем, не нужны
def slim(s, *parents):
    r = set()
    for d in s:
        parts = d.split('.')
        if not any('.'.join(parts[i:]) in q for q in (s,)+parents for i in range(1, len(parts)-1)): r.add(d)
    return r
dom = slim(dom); dom3 = slim(dom3, dom) - dom

hist = collections.Counter()
def tk(p):
    if p.startswith('/') and p.endswith('/') and len(p) > 2: return None
    sa = p.startswith('|'); ea = p.endswith('|')
    return tokens(p.lstrip('|').rstrip('|'), sa, ea)
alltk = [(f, tk(f[0])) for f in net], [(f, tk(f[0])) for f in exc]
for g in alltk:
    for f, t in g:
        for x in t or (): hist[x] += 1
for x in ('com','www','http','https','net','org','html','php','images','static'): hist[x] += 10**6
def dump(g):
    r = []
    for f, t in g:
        best = min(t, key=lambda x: (hist[x], -len(x))) if t else ''
        r.append('\t'.join([best, f[0], f[1], f[2], {0:'',1:'1',-1:'0'}[f[3]], f[4]]))
    return sorted(set(r))
os.makedirs(out, exist_ok=True)
def w(n, rows):
    with open(os.path.join(out,n),'w',encoding='utf-8') as fh: fh.write('\n'.join(rows))
    print(f'{n:12} {len(rows):6}  {os.path.getsize(os.path.join(out,n))//1024} КБ')
w('dom.txt', sorted(dom)); w('dom3.txt', sorted(dom3))
w('net.txt', dump(alltk[0])); w('exc.txt', dump(alltk[1]))
w('gen.txt', sorted({a+'\t'+('' if a==b else b) for a,b in gen}))
w('spec.txt', sorted({a+'\t'+b for a,b in spec})); w('gexc.txt', sorted({a+'\t'+b for a,b in gexc}))
w('nohide.txt', sorted(nohide)); print('пропущено:', dict(bad))

import datetime
v = datetime.datetime.utcnow().strftime('%Y%m%d')
open(os.path.join(out,'version.txt'),'w').write(v)
if len(sys.argv) > 3:   # единый файл для автообновления
    os.makedirs(sys.argv[3], exist_ok=True)
    with open(os.path.join(sys.argv[3],'filters.txt'),'w',encoding='utf-8') as fh:
        for n in ('dom','dom3','net','exc','gen','spec','gexc','nohide'): fh.write('@@@'+n+'\n'+open(os.path.join(out,n+'.txt'),encoding='utf-8').read()+'\n')
    open(os.path.join(sys.argv[3],'version.txt'),'w').write(v)
