"""Is the Mac calm enough to play?  In the simulator, stalls of .2 s made him run into things five times as often, so this looks for what causes
them: how late a thread wakes up during 3 s, how much memory lies on the disk, and which program uses most.  It only looks; it stops nothing."""
import re, subprocess, sys, time
from words import w as _
def sh(*a): return subprocess.run(a, capture_output=True, text=True).stdout
def look(secs=3.0):
    end = time.perf_counter() + secs; late = []
    while time.perf_counter() < end: a = time.perf_counter(); time.sleep(.004); late.append(time.perf_counter() - a - .004)
    m = re.search(r'used = ([\d.]+)M', sh('sysctl', 'vm.swapusage')); P = [l.split(None, 2) for l in sh('ps', '-axo', '%cpu=,rss=,comm=').splitlines()]; P = [(float(c), int(r) / 1048576, n.rsplit('/', 1)[-1].strip()) for c, r, n in P]
    return max(late), float(m.group(1)) / 1024 if m else 0.0, P
def main():
    late, swap, P = look(); bad = []
    if late > .05: bad.append(_('這 3 秒內，電腦最久頓了 %.0f 毫秒', 'in these 3 seconds the computer froze for up to %.0f ms') % (1e3 * late))
    if swap > 8: bad.append(_('記憶體不夠，有 %.1f GB 被搬到硬碟上：最有效的是重新開機', 'not enough memory, %.1f GB moved to disk: a restart helps most') % swap)
    bad += [_('「%s」佔用 %.0f%% 處理器', '"%s" uses %.0f%% of a processor') % (n, c) for c, r, n in sorted(P, reverse=True)[:3] if c > 60] + [_('「%s」佔用 %.1f GB 記憶體', '"%s" uses %.1f GB of memory') % (n, r) for c, r, n in P if r > 5]
    if not bad: print(_('電腦夠順，可以玩。', 'This Mac is running smoothly, ready to play.')); return 0
    print(_('\n注意：這台 Mac 現在容易頓一下，頓了就容易撞。', '\nWarning: this Mac may stutter right now, and stutters cause crashes.')); [print('  - ' + b) for b in bad]; up = time.time() - float(re.search(r'sec = (\d+)', sh('sysctl', 'kern.boottime')).group(1)); print(_('建議先重新開機，只留 iPhone 鏡像輸出，再開始。', 'Restart first and keep only iPhone Mirroring open.') if swap > 8 or any(r > 5 for c, r, n in P) else _('剛開機，系統還在整理檔案：等幾分鐘再試一次。', 'The Mac has just started and is still tidying up: wait a few minutes and try again.') if up < 3600 else _('先關掉上面的程式，或等它忙完再試一次。', 'Close the programs above, or wait until they are done, and try again.')); return 1
if __name__ == '__main__': sys.exit(main())
