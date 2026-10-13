import wave, glob, sys
for p in sorted(glob.glob(r'D:\minimax-workspace\projects\transfer-20260901\agent-assist\test-env\audio\*.wav'))[:5]:
    try:
        with wave.open(p, 'rb') as wf:
            print(p.split('\\')[-1], 'sr=', wf.getframerate(), 'sw=', wf.getsampwidth(), 'ch=', wf.getnchannels(), 'frames=', wf.getnframes(), 'dur=%.1fs' % (wf.getnframes()/wf.getframerate()))
    except Exception as e:
        print(p, 'ERR', e)
print('total:', len(glob.glob(r'D:\minimax-workspace\projects\transfer-20260901\agent-assist\test-env\audio\*.wav')))
