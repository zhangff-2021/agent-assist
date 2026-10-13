import os, re
def patch(filepath):
    with open(filepath, encoding='utf-8') as f:
        c = f.read()
    ns = set()
    for t in ['List','Dict','Tuple','Optional','Literal']:
        if re.search('\\b' + t + '\\[', c):
            ns.add(t)
    if not ns:
        return False
    imp = 'from typing import ' + ', '.join(sorted(ns))
    ls = c.split('\n')
    # 如果第一行已经是完整的 import，跳过
    if ls and ls[0].strip().startswith('from typing import'):
        if all(t in ls[0] for t in ns):
            return False
    # 找有没有已经在顶部的
    for i, l in enumerate(ls):
        if l.strip().startswith('from typing import'):
            # 移到第一行
            imp_line = ls.pop(i)
            ls.insert(0, imp_line)
            with open(filepath, 'w', encoding='utf-8') as f:
                f.write('\n'.join(ls))
            return True
    # 没有 import，在 docstring 之前插
    new = []
    done = False
    for l in ls:
        s = l.strip()
        q = s.startswith('"""') or s.startswith("'''")
        if not done and q and not new:
            new.append(imp)
            done = True
        new.append(l)
    if not done:
        new.insert(0, imp)
    nc = '\n'.join(new)
    if nc != c:
        with open(filepath, 'w', encoding='utf-8') as f:
            f.write(nc)
        return True
    return False
cnt = 0
for dp, dns, fns in os.walk('/home/fxapp/agent-assist/agent-assist/backend/app'):
    for fn in fns:
        if fn.endswith('.py'):
            fp = os.path.join(dp, fn)
            if patch(fp):
                print('Fixed:', fp)
                cnt += 1
print('Done:', cnt)
