import os, re
def fix(fp):
    with open(fp, encoding='utf-8') as f:
        c = f.read()
    ls = c.split('\n')
    future_line = None
    typing_line = None
    new_ls = []
    for l in ls:
        s = l.strip()
        if s.startswith('from __future__ import'):
            future_line = l
        elif s.startswith('from typing import') and 'Optional' in s:
            typing_line = l
        else:
            new_ls.append(l)
    # rebuild: future first, then typing, then rest
    result = []
    if future_line:
        result.append(future_line)
    if typing_line:
        result.append(typing_line)
    result.extend(new_ls)
    nc = '\n'.join(result)
    if nc != c:
        with open(fp, 'w', encoding='utf-8') as f:
            f.write(nc)
        return True
    return False
cnt = 0
for dp, dns, fns in os.walk('/home/fxapp/agent-assist/agent-assist/backend/app'):
    for fn in fns:
        if fn.endswith('.py'):
            fp = os.path.join(dp, fn)
            if fix(fp):
                print('Fixed:', fp)
                cnt += 1
print('Done:', cnt)
