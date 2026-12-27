"""Is the Mac calm enough to play?  In the simulator, stalls of .2 s made him run into things five times as often, so this looks for what causes
them: how late a thread wakes up during 3 s, how much memory lies on the disk, and which program uses most.  It only looks; it stops nothing."""
import re, subprocess, sys, time
def sh(*a): return subprocess.run(a, capture_output=True, text=True).stdout
def look(secs=3.0):
    end = time.perf_counter() + secs; late = []
    while time.perf_counter() < end: a = time.perf_counter(); time.sleep(.004); late.append(time.perf_counter() - a - .004)
    m = re.search(r'used = ([\d.]+)M', sh('sysctl', 'vm.swapusage')); P = [l.split(None, 2) for l in sh('ps', '-axo', '%cpu=,rss=,comm=').splitlines()]; P = [(float(c), int(r) / 1048576, n.rsplit('/', 1)[-1].strip()) for c, r, n in P]
    return max(late), float(m.group(1)) / 1024 if m else 0.0, P
def main():
    late, swap, P = look(); bad = []
    if late > .05: bad.append('這 3 秒內，電腦最久頓了 %.0f 毫秒' % (1e3 * late))
    if swap > 8: bad.append('記憶體不夠，有 %.1f GB 被搬到硬碟上：最有效的是重新開機' % swap)
    bad += ['「%s」佔用 %.0f%% 處理器' % (n, c) for c, r, n in sorted(P, reverse=True)[:3] if c > 60] + ['「%s」佔用 %.1f GB 記憶體' % (n, r) for c, r, n in P if r > 5]
    if not bad: print('電腦夠順，可以玩。'); return 0
    print('\n注意：這台 Mac 現在容易頓一下，頓了就容易撞。'); [print('  - ' + b) for b in bad]; up = time.time() - float(re.search(r'sec = (\d+)', sh('sysctl', 'kern.boottime')).group(1)); print('建議先重新開機，只留 iPhone 鏡像輸出，再開始。' if swap > 8 or any(r > 5 for c, r, n in P) else '剛開機，系統還在整理檔案：等幾分鐘再試一次。' if up < 3600 else '先關掉上面的程式，或等它忙完再試一次。'); return 1
if __name__ == '__main__': sys.exit(main())
