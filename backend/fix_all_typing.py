import os, re
all_types = ['List', 'Dict', 'Tuple', 'Optional', 'Literal', 'Callable', 'Awaitable', 'AsyncIterator', 'Set', 'Any']
def fix(fp):
    with open(fp, encoding='utf-8') as f:
        c = f.read()
    needed = []
    for t in all_types:
        if re.search('\\b' + t + r'\\b', c) and t not in ['List', 'Dict', 'Tuple']:
            needed.append(t)
    for t in ['List', 'Dict', 'Tuple']:
        if re.search('\\b' + t + r'\\[', c):
            needed.append(t)
    if not needed:
        return False
    imp_line = 'from typing import ' + ', '.join(sorted(set(needed)))
    # Check if already has complete import
    m = re.search(r'from typing import ([^\n]+)', c)
    if m:
        existing = [x.strip() for x in m.group(1).split(',')]
        has_all = all(n in existing for n in needed)
        if has_all:
            return False
        # Add missing
        for n in needed:
            if n not in existing:
                existing.append(n)
        new_imp = 'from typing import ' + ', '.join(existing)
        c = c[:m.start()] + new_imp + c[m.end():]
    else:
        # Add before __future__ or docstring
        ls = c.split('\n')
        new_ls = []
        done = False
        for l in ls:
            s = l.strip()
            q = s.startswith('\"\"\"') or s.startswith("'''")
            if not done and (s.startswith('from __future__') or q):
                new_ls.append(imp_line)
                done = True
            new_ls.append(l)
        if not done:
            new_ls.insert(0, imp_line)
        c = '\n'.join(new_ls)
    with open(fp, 'w', encoding='utf-8') as f:
        f.write(c)
    return True
cnt = 0
for dp, dns, fns in os.walk('/home/fxapp/agent-assist/agent-assist/backend/app'):
    for fn in fns:
        if fn.endswith('.py'):
            fp = os.path.join(dp, fn)
            if fix(fp):
                print('Fixed:', fp)
                cnt += 1
print('Done:', cnt)
