import os, re
def fix(fp):
    with open(fp, encoding='utf-8') as f:
        c = f.read()
    if 'Optional' not in c:
        return False
    if re.search(r'from typing import [^\n]*\bOptional\b', c):
        return False
    # find typing import line and add Optional
    m = re.search(r'from typing import ([^\n]+)', c)
    if m:
        c = c.replace(m.group(0), m.group(0) + ', Optional')
    else:
        # add at top
        ls = c.split('\n')
        ins = False
        new = []
        for l in ls:
            s = l.strip()
            if not ins and (s.startswith('"""') or s.startswith("'''") or s.startswith('#')):
                new.append('from typing import Optional')
                ins = True
            new.append(l)
        if not ins:
            new.insert(0, 'from typing import Optional')
        c = '\n'.join(new)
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
