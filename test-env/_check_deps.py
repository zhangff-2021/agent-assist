import sys
sys.stdout.reconfigure(encoding='utf-8')

mods = ['dashscope', 'websockets', 'aiohttp', 'soundfile', 'numpy']
for m in mods:
    try:
        mod = __import__(m)
        ver = getattr(mod, '__version__', 'unknown')
        print(f'OK {m} {ver}')
    except Exception as e:
        print(f'FAIL {m}: {e}')
