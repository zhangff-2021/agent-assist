
import os, re, sys

def patch_file(filepath):
    with open(filepath, encoding='utf-8') as f:
        content = f.read()

    original = content

    # Add typing imports
    needed = []
    if re.search(r'\bList\[', content): needed.append('List')
    if re.search(r'\bDict\[', content): needed.append('Dict')
    if re.search(r'\bTuple\[', content): needed.append('Tuple')
    if re.search(r' \| None\b', content): needed.append('Optional')

    if needed:
        needed_str = ', '.join(needed)
        if 'from typing import' in content:
            # Add to existing import
            def add_to_import(m):
                existing = m.group(1)
                # avoid duplicates
                parts = [p.strip() for p in existing.split(',')]
                for n in needed:
                    if n not in parts:
                        parts.append(n)
                return 'from typing import ' + ', '.join(parts)
            content = re.sub(r'from typing import [^\n]+', add_to_import, content)
        else:
            content = 'from typing import ' + needed_str + '\n' + content

    # Replace union syntax: TYPE | None -> Optional[TYPE]
    def replace_union(m):
        t = m.group(1).strip()
        return f'Optional[{t}]'
    content = re.sub(r'(\w+(?:\[\w+(?:, \w+)*\])?) \| None', replace_union, content)

    # Replace list[...] -> List[...] (only bare list, not List)
    def replace_list(m):
        inner = m.group(1)
        return f'List[{inner}]'
    content = re.sub(r'\blist\[([^\]]+)\]', replace_list, content)

    # Replace dict[...] -> Dict[...]
    def replace_dict(m):
        inner = m.group(1)
        return f'Dict[{inner}]'
    content = re.sub(r'\bdict\[([^\]]+)\]', replace_dict, content)

    # Replace tuple[...] -> Tuple[...]
    def replace_tuple(m):
        inner = m.group(1)
        return f'Tuple[{inner}]'
    content = re.sub(r'\btuple\[([^\]]+)\]', replace_tuple, content)

    if content != original:
        with open(filepath, 'w', encoding='utf-8') as f:
            f.write(content)
        return True
    return False

# Patch all py files
count = 0
for root, dirs, files in os.walk(sys.argv[1] if len(sys.argv) > 1 else '.'):
    for fn in files:
        if fn.endswith('.py'):
            fp = os.path.join(root, fn)
            if patch_file(fp):
                print('Patched:', fp)
                count += 1
print(f'Done: {count} files patched')
