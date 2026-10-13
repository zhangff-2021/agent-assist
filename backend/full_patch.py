
import os, re, sys

# Simple union type mapping (run once)
def patch_union(content):
    # Replace "TYPE | None" -> "Optional[TYPE]"
    # Handle: str | None, int | None, datetime | None, dict | None, list | None, bool | None, float | None
    simple_types = ['str', 'int', 'bool', 'float', 'datetime', 'dict', 'list']
    for t in simple_types:
        content = re.sub(r'\b' + t + r' \| None\b', 'Optional[' + t + ']', content)
    return content

def patch_generic(content):
    # Replace bare list[...] -> List[...]
    content = re.sub(r'\blist\[', 'List[', content)
    content = re.sub(r'\bdict\[', 'Dict[', content)
    content = re.sub(r'\btuple\[', 'Tuple[', content)
    return content

def patch_file(filepath):
    with open(filepath, 'rb') as f:
        raw = f.read()
    # Try UTF-8, fall back to latin-1
    try:
        content = raw.decode('utf-8')
    except UnicodeDecodeError:
        content = raw.decode('latin-1')

    original = content

    # Step 1: patch generic types first (list[...] -> List[...])
    content = patch_generic(content)

    # Step 2: patch union types (str | None -> Optional[str])
    content = patch_union(content)

    # Step 3: add typing imports if needed
    needs = []
    for t in ['List', 'Dict', 'Tuple', 'Optional']:
        if t in content and 'from typing import' in content:
            # check if already imported
            if not re.search(r'from typing import [^\n]*\b' + t + r'\b', content):
                needs.append(t)
        elif t in content and 'from typing import' not in content:
            needs.append(t)

    if needs:
        imp = 'from typing import ' + ', '.join(needs)
        if 'from typing import' in content:
            content = re.sub(r'from typing import [^\n]*', imp, content)
        else:
            content = imp + '\n' + content

    if content != original:
        with open(filepath, 'w', encoding='utf-8') as f:
            f.write(content)
        return True
    return False

root_dir = sys.argv[1] if len(sys.argv) > 1 else '.'
count = 0
for dirpath, dirnames, filenames in os.walk(root_dir):
    dirnames[:] = [d for d in dirnames if d != '__pycache__' and not d.endswith('.pyc')]
    for fn in filenames:
        if fn.endswith('.py'):
            fp = os.path.join(dirpath, fn)
            if patch_file(fp):
                print('Patched:', fp)
                count += 1
print(f'Total: {count} files')
