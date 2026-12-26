"""Is the Mac free enough to play?  Looks at the processor for 3 seconds before a game; ends with 1 (= do not start) if other programs
use too much of it, and names them.  It touches neither the phone, the mouse nor the other programs.
  python busy.py [--idle 50]      least share of the processor that must be free, in %"""
import re, subprocess, sys
need = float(sys.argv[sys.argv.index('--idle') + 1]) if '--idle' in sys.argv else 50
o = subprocess.run(['top', '-l', '2', '-s', '3', '-o', 'cpu', '-n', '6', '-stats', 'pid,cpu,command'], capture_output=True, text=True).stdout
o = o[o.rindex('CPU usage'):]                      # the second sample: the first one counts since the start
idle = float(re.search(r'([\d.]+)% idle', o).group(1))
top = [l.split(None, 2) for l in o.splitlines() if re.match(r'\s*\d+\S*\s+[\d.]+\s+\S', l)]
print('電腦空閒 %.0f%%（至少要 %.0f%%）' % (idle, need))
if idle < need:
    print('太忙了，畫面會跟不上，這局不開始，沒有花掉遊玩機會。最忙的程式：')
    for p, c, n in top: print('   %-28s %s%%' % (n.strip(), c))
    sys.exit(1)
