
import os, re

def fix_file(filepath):
    with open(filepath, encoding='utf-8') as f:
        content = f.read()

    # Remove any bad "from typing import" placed before docstring
    # If docstring is at start, typing import should NOT be before it

    # Find all needed imports
    needed = set()
    if re.search(r'\bList\[', content): needed.add('List')
    if re.search(r'\bDict\[', content): needed.add('Dict')
    if re.search(r'\bTuple\[', content): needed.add('Tuple')
    if re.search(r'\bOptional\[', content): needed.add('Optional')
    if re.search(r'\bLiteral\[', content): needed.add('Literal')
    if re.search(r'\bAsyncIterator\[', content): needed.add('AsyncIterator')
    if re.search(r'\bAwaitable\[', content): needed.add('Awaitable')

    if not needed:
        return False

    import_line = 'from typing import ' + ', '.join(sorted(needed))

    # Check if already has correct typing import
    if re.search(r'from typing import ' + ', '.join(sorted(needed)), content):
        # Check it's not before docstring
        lines = content.split('\n')
        for i, line in enumerate(lines):
            if line.startswith('from typing import'):
                # This is the import line
                # Check if it's at the top or after docstring
                if i == 0 and not lines[0].startswith('"""'):
                    return False  # already at top, ok
                elif i > 0:
                    # Import is not at very top - remove it
                    # Find correct position
                    lines_clean = [l for l in lines if not l.strip().startswith('from typing import')]
                    content = '\n'.join(lines_clean)
        # Re-check
        if not re.search(r'from typing import', content):
            pass  # removed, will add fresh
        else:
            return False

    # Remove any misplaced typing imports (before docstring)
    lines = content.split('\n')
    new_lines = []
    import_added = False
    for i, line in enumerate(lines):
        stripped = line.strip()
        # Skip misplaced typing import
        if stripped.startswith('from typing import') and i == 0:
            # Don't add yet, we'll add after docstring
            continue
        new_lines.append(line)
        # Add import after docstring
        if not import_added:
            if stripped.startswith('"""') or stripped.startswith('#') or (stripped == '' and i > 2):
                # This is after docstring or header comments
                new_lines.append(import_line)
                import_added = True

    if not import_added:
        # Add at top (after any single-line module stuff)
        new_lines.insert(0, import_line)

    new_content = '\n'.join(new_lines)
    if new_content != content:
        with open(filepath, 'w', encoding='utf-8') as f:
            f.write(new_content)
        return True
    return False

count = 0
for dirpath, dirnames, filenames in os.walk('/home/fxapp/agent-assist/agent-assist/backend/app'):
    for fn in filenames:
        if fn.endswith('.py'):
            fp = os.path.join(dirpath, fn)
            if fix_file(fp):
                print('Fixed:', fp)
                count += 1
print(f'Done: {count} files')
