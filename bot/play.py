"""Let the AI play the runner game on this Mac with the real mouse.

    python play.py            # find the iPhone Mirroring window and play
    python play.py --check    # only check permissions and the window, save a test picture
    python play.py --pick     # 3 s countdown, then use the window under the mouse pointer
    python play.py --app Safari

While it plays: move the mouse yourself and the AI lets go at once (it carries on once the
mouse has been left alone for a few seconds). Push the pointer into the top-left corner of the
screen, or press Ctrl+C in this window, to quit. What it learns is kept in memory.json.
"""
import argparse
import json
import os
import struct
import sys
import time
import zlib

import numpy as np

import macio

HERE = os.path.dirname(os.path.abspath(__file__))
if os.environ.get('XR_BRAIN_DIR'):         # a frozen, accepted version of the AI (hist/...), like testbench.py
    sys.path.insert(0, os.path.join(HERE, os.environ['XR_BRAIN_DIR']))
import brain as brain_mod
from brain import Brain
import flightrec

MEM = os.path.join(HERE, 'memory.json')


LOG = os.path.join(HERE, 'play.log')   # the same lines as on screen (plus a status line every 5 s)
REC_DIR = os.path.join(HERE, 'recordings')
REC = None                              # the recording of this session (bot/recorder.py)


def note(line):
    """Add a line to play.log only."""
    try:
        with open(LOG, 'a', encoding='utf-8') as f:
            f.write(line + '\n')
    except OSError:
        pass


def say(msg):
    line = time.strftime('%H:%M:%S ') + msg
    print(line, flush=True)
    note(line)
    if REC is not None:
        REC.log(time.perf_counter(), msg)


def start_log():
    """Keep play.log from growing without end: past 2 MB, keep its last 1 MB."""
    try:
        if os.path.getsize(LOG) > 2_000_000:
            with open(LOG, 'rb') as f:
                f.seek(-1_000_000, 2)
                tail = f.read()
            with open(LOG, 'wb') as f:
                f.write(tail[tail.find(b'\n') + 1:])
    except OSError:
        pass
    note('')
    note(time.strftime('===== %Y-%m-%d %H:%M:%S 開始 ====='))


def save_png(path, rgb):
    """Tiny PNG writer (no extra packages needed)."""
    h, w = rgb.shape[:2]
    raw = b''.join(b'\x00' + rgb[y].tobytes() for y in range(h))

    def chunk(tag, data):
        return struct.pack('>I', len(data)) + tag + data + struct.pack('>I', zlib.crc32(tag + data) & 0xffffffff)
    with open(path, 'wb') as f:
        f.write(b'\x89PNG\r\n\x1a\n' + chunk(b'IHDR', struct.pack('>IIBBBBB', w, h, 8, 2, 0, 0, 0))
                + chunk(b'IDAT', zlib.compress(raw, 6)) + chunk(b'IEND', b''))


def save_memory(brain):
    """Write what was learnt (via a temporary file, so a crash never leaves half a file)."""
    try:
        tmp = MEM + '.tmp'
        json.dump(brain.export(), open(tmp, 'w'))
        os.replace(tmp, MEM)
        return True
    except OSError:
        return False


def explain_permissions(cap, post):
    if cap and post:
        return True
    say('還缺權限：' + '、'.join(n for n, ok in (('螢幕錄製', cap), ('輔助使用', post)) if not ok))
    print('  請打開「系統設定 > 隱私權與安全性」：')
    if not cap:
        print('   ・「螢幕與系統錄音」(Screen Recording)：把「終端機」打開')
    if not post:
        print('   ・「輔助使用」(Accessibility)：把「終端機」打開')
    print('  打開後要把「終端機」完全結束（⌘Q）再重新開啟，權限才會生效。')
    return False


def pick_window(args):
    if args.pick:
        for k in (3, 2, 1):
            say(f'{k} 秒後抓滑鼠指著的視窗…')
            time.sleep(1)
        return macio.window_under_mouse()
    return macio.find_window(args.app)


def check(args):
    cap, post = macio.permissions()
    say(f'螢幕錄製權限：{"有" if cap else "沒有"}；控制滑鼠權限：{"有" if post else "沒有"}')
    if not (cap and post):
        cap, post = macio.request_permissions()
    ok = explain_permissions(cap, post)
    win = pick_window(args)
    if win is None:
        say('找不到遊戲視窗。iPhone 鏡像輸出有開著嗎？（或用 --app 名稱、--pick 指定）')
        names = sorted({w['owner'] for w in macio.list_windows()})
        print('  目前看得到的 App：' + '、'.join(names[:25]))
        return 1
    say(f'找到視窗：{win["owner"]}「{win["title"]}」 位置 ({win["x"]:.0f},{win["y"]:.0f}) 大小 {win["w"]:.0f}×{win["h"]:.0f}')
    rgb = macio.Capture(win['id'], retina=args.retina).grab()
    if macio.looks_blank(rgb):
        say('擷取到的畫面是空的：多半是還沒有「螢幕錄製」權限。')
        return 1
    out = os.path.join(HERE, 'check.png')
    save_png(out, rgb)
    say(f'擷取成功 {rgb.shape[1]}×{rgb.shape[0]}，存了一張給你看：{out}')
    return 0 if ok else 1


def main():
    ap = argparse.ArgumentParser(description='讓 AI 用滑鼠玩畫面上的跑酷遊戲')
    ap.add_argument('--app', help='遊戲視窗所屬 App 名稱的一部分（預設找 iPhone 鏡像輸出）')
    ap.add_argument('--pick', action='store_true', help='倒數 3 秒，改用滑鼠指著的視窗')
    ap.add_argument('--check', action='store_true', help='只檢查權限和視窗，不動滑鼠')
    ap.add_argument('--minutes', type=float, default=0, help='玩幾分鐘後自動停（0 = 不限）')
    ap.add_argument('--fps', type=float, default=60, help='每秒最多看幾張畫面')
    ap.add_argument('--fresh', action='store_true', help='忘掉之前學到的東西重新學')
    ap.add_argument('--no-learn', action='store_true', help='不學新東西')
    ap.add_argument('--nn', default=None, help='神經網路檔案（預設 bot/vision/seg.pt，有這個檔就會用）')
    ap.add_argument('--no-nn', action='store_true', help='不用神經網路，只用手寫的規則看畫面')
    ap.add_argument('--no-haz', action='store_true', help='不用危險預測網路，用舊的方框規劃路線')
    ap.add_argument('--retina', action='store_true', help='用 Retina 全解析度擷取（比較慢）')
    ap.add_argument('--idle', type=float, default=1.5, help='你放開滑鼠幾秒後 AI 接手')
    ap.add_argument('--auto-start', action='store_true',
                    help='AI 看到遊戲在跑就自己按下去開始（預設要你先在遊戲裡按開始）')
    ap.add_argument('--watch', action='store_true',
                    help='只錄影：你自己玩，AI 完全不碰滑鼠、不接手、不改經驗檔；每張畫面都錄下來給之後分析和訓練')
    ap.add_argument('--no-record', action='store_true', help='不錄影（預設會把整個過程錄在 bot/recordings/）')
    ap.add_argument('--crf', type=int, default=16, help='錄影品質：0 = 跟 AI 看到的完全一樣（檔案最大）')
    ap.add_argument('--memory', default=None,
                    help='經驗存在哪個檔（預設 bot/memory.json）。不同的遊戲各用一個檔，學到的東西和校正才不會混在一起')
    ap.add_argument('--expect', default=None, help='驗收版的指紋檔：程式、模型或設定有任何不同就不開始')
    args = ap.parse_args()
    if args.expect:
        bad = flightrec.expect(os.path.join(HERE, args.expect), brain_mod.__file__)
        if bad:
            print('跟驗收過的版本不一樣，不開始：\n  ' + '\n  '.join(bad))
            return 1
        print(f'程式、模型、設定都跟驗收版一致（{args.expect}）')
    global MEM
    if args.memory:
        MEM = args.memory if os.path.isabs(args.memory) else os.path.join(HERE, args.memory)

    if args.check:
        return check(args)
    if args.watch and args.no_record:
        say('--watch 是只錄影模式，不能同時用 --no-record')
        return 1
    start_log()

    cap, post = macio.permissions()
    if not explain_permissions(cap, post):
        macio.request_permissions()
        return 1
    win = pick_window(args)
    if win is None:
        say('找不到遊戲視窗。先打開 iPhone 鏡像輸出（或用 --app、--pick），再執行一次。')
        return 1
    wid = win['id']
    bounds = (win['x'], win['y'], win['w'], win['h'])
    say(f'要玩的視窗：{win["owner"]} {win["w"]:.0f}×{win["h"]:.0f}')

    mem = None
    if not args.fresh and os.path.exists(MEM):
        try:
            mem = json.load(open(MEM))
            items = mem.get('items', []) if isinstance(mem, dict) else mem
            say(f'讀入之前學到的經驗：{len(items)} 種東西'
                + (f'，{len(mem.get("setups", {}))} 種畫面的校正' if isinstance(mem, dict) else ''))
        except (OSError, ValueError):
            mem = None
    if mem is None and not args.fresh:
        say(f'還沒有 {os.path.basename(MEM)}：從頭學起，第一局會先左右拖一下校正')
    seg = None
    if not args.no_nn:
        try:
            from vision.seg import Seg, DEFAULT
            path = args.nn or DEFAULT
            if os.path.exists(path):
                seg = Seg(path)
                say(f'用神經網路看畫面（{seg.dev}）')
            elif args.nn:
                say(f'找不到神經網路檔案 {path}，改用手寫規則')
        except ImportError:
            say('沒有安裝 PyTorch，改用手寫規則看畫面')
    haz = None
    if seg is not None and not args.no_haz:
        try:
            from hazard.net import Hazard, DEFAULT as HZ_DEFAULT
            if os.path.exists(HZ_DEFAULT):
                haz = Hazard(HZ_DEFAULT)
                say('用危險預測網路規劃路線')
        except ImportError:
            pass
    brain = Brain(memory=mem, log=say, learn=not (args.no_learn or args.watch), seg=seg, haz=haz)
    # you start each game; the AI takes over, and does not press on a start or end screen itself
    brain.safe = True
    brain.wait_user = not args.auto_start
    grab = macio.Capture(wid, retina=args.retina)
    mouse = macio.Mouse()
    global REC
    if not args.no_record:
        from recorder import Recorder
        folder = os.path.join(REC_DIR, time.strftime('%Y%m%d-%H%M%S'))
        REC = Recorder(folder, log=say, fps=60, crf=args.crf, info={
            'version': flightrec.versions(brain_mod.__file__, mem, vars(args), seg, haz),
            'window': {'owner': win['owner'], 'title': win['title'], 'w': win['w'], 'h': win['h']},
            'seg': seg is not None, 'hazard': haz is not None, 'retina': bool(args.retina)})
        say(f'整個過程會錄下來，存在 {folder}')

    fl = flightrec.Flight(brain_mod)
    macio.activate(win['pid'])
    time.sleep(0.6)
    if args.watch:
        say('只錄影模式：請你自己玩，AI 不會碰滑鼠。玩完把滑鼠推到螢幕左上角，或在這裡按 Ctrl+C 結束並存檔。')
    elif args.auto_start:
        say('開始！遊戲在跑時 AI 會自己接手。')
    else:
        say(f'開始！請在遊戲裡按開始（或動一下滑鼠），然後放開滑鼠：AI 會在 {args.idle:g} 秒後接手。')
    if not args.watch:
        say('要讓 AI 停手就動一下滑鼠；要結束就把滑鼠推到螢幕左上角，或在這裡按 Ctrl+C。')
    import signal

    def _stop(*_):
        raise KeyboardInterrupt
    signal.signal(signal.SIGTERM, _stop)
    signal.signal(signal.SIGHUP, _stop)
    seed = int(time.time()) & 0x7fffffff
    np.random.seed(seed)           # the road finder draws numbers: with the seed kept, the recording repeats the run (recheck.py)
    if REC is not None:
        REC.info['np_seed'] = seed
        REC._write_info()
    t_start = time.perf_counter()
    period = 1.0 / max(5.0, args.fps)
    user_since = None              # when the person last moved the mouse
    last_pos = macio.mouse_pos()
    n = 0
    t_save = t_start
    t_st, n_st = t_start, 0        # for the status line in play.log
    try:
        while True:
            t = time.perf_counter()
            if args.minutes and t - t_start > args.minutes * 60:
                say('時間到，結束')
                break
            px, py = macio.mouse_pos()
            if px < 4 and py < 4:
                say('滑鼠在左上角：結束')
                break
            if args.watch:
                # only look and record: never press, never take over, never learn
                rgb = grab.grab()
                if rgb is not None:
                    _, info = brain.step(rgb, t)
                    snap = brain.snapshot(info)
                    snap['state'] = 'user'
                    snap['watch'] = 1
                    REC.frame(rgb, t, snap)
                    n += 1
                    if n % 30 == 0:
                        b = macio.window_bounds(wid)
                        if b is None or b[2] < 50:
                            say('遊戲視窗不見了，結束')
                            break
                elif grab.fails > 60:
                    say('一直抓不到畫面（權限？視窗被縮小？），結束')
                    break
                dt = time.perf_counter() - t
                if dt < period:
                    time.sleep(period - dt)
                continue
            # the person moves the mouse: let go at once, and wait until it is left alone
            if mouse.pos is not None:
                user = mouse.moved_by_user()
            else:
                user = abs(px - last_pos[0]) > 3 or abs(py - last_pos[1]) > 3
            last_pos = (px, py)
            if user:
                if user_since is None:
                    mouse.release_at(px, py)
                    mouse.forget()
                    brain.hand_over(t)
                    say(f'你在用滑鼠，AI 先停手（滑鼠放著 {args.idle:g} 秒後接手）')
                user_since = t
            if user_since is not None:
                if t - user_since < args.idle:
                    rgb = grab.grab()
                    if rgb is not None:
                        # the AI keeps looking (it does not press while you have the mouse), so it
                        # can take over the moment you leave it alone
                        _, info = brain.step(rgb, t)
                        if REC is not None:
                            # what you do yourself (pressing "play", the dash) goes into the video too, every
                            # picture of it: the first metres decide how the run goes
                            snap = brain.snapshot(info)
                            snap.update(fl.extra(brain, info, t, (px, py)), state='user')
                            REC.frame(rgb, t, snap)
                    dt = time.perf_counter() - t
                    if dt < period:
                        time.sleep(period - dt)
                    continue
                user_since = None
                brain.resume(t)
                say('AI 接手')
                macio.activate(win['pid'])
            if n % 30 == 0:
                b = macio.window_bounds(wid)
                if b is None or b[2] < 50:
                    say('遊戲視窗不見了，結束')
                    break
                bounds = b
            n += 1
            rgb = grab.grab()
            if rgb is None:
                if grab.fails > 60:
                    say('一直抓不到畫面（權限？視窗被縮小？），結束')
                    break
                time.sleep(0.02)
                continue
            t_pic = time.perf_counter()
            acts, info = brain.step(rgb, t)
            t_dec = time.perf_counter()
            n_st += 1
            if t - t_st >= 5.0:
                # for looking back later: what state it was in and how the picture looked
                a_ = info.get('act')
                note(time.strftime('%H:%M:%S ') + f"[狀態] {info.get('state')} 每秒 {n_st / (t - t_st):.0f} 張 "
                     f"路面速度 {info.get('rate', 0):.1f} 畫面變化 {a_[0] if a_ else '-'}/{a_[1] if a_ else '-'} "
                     f"電量 {info.get('energy') if info.get('energy') is None else round(info.get('energy'), 2)}")
                t_st, n_st = t, 0
            sx = bounds[2] / rgb.shape[1]
            sy = bounds[3] / rgb.shape[0]
            for a in acts:
                if 'x' in a:
                    x = bounds[0] + a['x'] * sx
                    y = bounds[1] + a['y'] * sy
                if a['type'] == 'down':
                    # a last check before touching the phone: a press never starts near the
                    # window's edges or corners (the game's buttons, the phone's own swipes)
                    x = bounds[0] + float(np.clip((x - bounds[0]) / bounds[2], 0.1, 0.9)) * bounds[2]
                    y = bounds[1] + float(np.clip((y - bounds[1]) / bounds[3], 0.25, 0.9)) * bounds[3]
                    mouse.press(x, y)
                elif a['type'] == 'move':
                    mouse.move(x, y)
                elif a['type'] == 'up':
                    mouse.release()
            t_sent = time.perf_counter()
            if REC is not None:                 # after the moves are sent: recording never delays them
                snap = brain.snapshot(info)
                snap['acts'] = acts
                snap.update(fl.extra(brain, info, t, (px, py)))
                REC.frame(rgb, t, snap)
                fl.done(t_pic - t, t_dec - t, t_sent - t, time.perf_counter() - t)
            if t - t_save > 30:
                t_save = t
                save_memory(brain)
            dt = time.perf_counter() - t
            if dt < period:
                time.sleep(period - dt)
    except KeyboardInterrupt:
        say('收到 Ctrl+C，結束')
    finally:
        mouse.release()
        if not args.watch and save_memory(brain):
            say(f'經驗已存到 {MEM}（{len(brain.mem.L)} 種東西）')
        if REC is not None:
            rec, REC = REC, None
            print(time.strftime('%H:%M:%S ') + '正在存錄影…', flush=True)
            rec.close()
            say(f'錄影存好了：{rec.folder}（{rec.size_mb():.0f} MB）')
    return 0


if __name__ == '__main__':
    sys.exit(main())
