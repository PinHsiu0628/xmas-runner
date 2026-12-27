"""Record a play session, so a run that went wrong can be looked at frame by frame afterwards.

    rec = Recorder('bot/recordings/20261221-230713')
    rec.frame(rgb, t, brain.snapshot(info))    # every picture the AI looked at
    rec.log(t, 'text')                         # what it printed
    rec.close()

The folder gets:
    video.mp4       every picture, as an H.264 video at 30 frames a second (a picture that stays
                    on screen longer is repeated, so the video plays at the real speed; a gap of
                    more than 2 s, while you held the mouse, is cut short). A new window size
                    starts video_2.mp4 and so on.
    ai.jsonl.gz     one line per picture: {"i": picture, "v": first video frame, "vf": video
                    file number, "t": time, ...what the AI made of it}; and {"t", "log"} lines.
    info.json       window size, start time, models.

bot/replay.py turns a recording into a video with the AI's view drawn over the game.
Needs ffmpeg (Homebrew: brew install ffmpeg). Writing happens in a background thread, so the
AI is not slowed down; if the disk is nearly full (< 3 GB free) it stops recording pictures.
"""
import gzip
import json
import os
import queue
import shutil
import subprocess
import threading
import time

import numpy as np
from words import w as word

FPS = 30
GAP = 2.0          # seconds: a longer pause between pictures is cut short in the video
MIN_FREE = 3e9     # bytes left on the disk below which no more pictures are written


def find_ffmpeg():
    p = shutil.which('ffmpeg')
    if p:
        return p
    for p in ('/opt/homebrew/bin/ffmpeg', '/usr/local/bin/ffmpeg'):
        if os.path.exists(p):
            return p
    try:  # the copy that comes with the imageio-ffmpeg package (used on Windows)
        import imageio_ffmpeg
        return imageio_ffmpeg.get_ffmpeg_exe()
    except Exception:
        return None


class Recorder:
    def __init__(self, folder, info=None, log=print, fps=FPS, crf=24):
        self.fps, self.crf = fps, crf
        self.folder = folder
        self.say = log
        self.ffmpeg = find_ffmpeg()
        os.makedirs(folder, exist_ok=True)
        self.jl = gzip.open(os.path.join(folder, 'ai.jsonl.gz'), 'wt', encoding='utf-8', compresslevel=5)
        self.info = dict(info or {}, started=time.strftime('%Y-%m-%d %H:%M:%S'), fps=fps)
        self.q = queue.Queue(maxsize=120)
        self.dropped = 0
        self.frames = 0
        self.closed = False
        self.video_ok = self.ffmpeg is not None
        if not self.video_ok:
            self.say(word('沒有找到 ffmpeg，只記錄 AI 的判斷，不錄畫面（brew install ffmpeg 之後就會錄）', 'ffmpeg not found: only the decisions are logged, no video (brew install ffmpeg to get it)'))
        self.proc = None
        self.vsize = None
        self.vfile = 0
        self.vframes = 0          # frames written to the current video file
        self.vt0 = None           # time of the first picture in it
        self.last_t = None
        self.t_disk = 0.0
        self.t_flush = 0.0
        self._write_info()
        self.thread = threading.Thread(target=self._run, name='recorder', daemon=True)
        self.thread.start()

    # ------------------------------------------------------------ called by the player
    def frame(self, rgb, t, snap=None):
        if self.closed:
            return
        try:
            self.q.put_nowait(('f', rgb, float(t), snap or {}))
        except queue.Full:
            self.dropped += 1

    def log(self, t, text):
        if self.closed:
            return
        try:
            self.q.put(('l', float(t), str(text)), timeout=0.2)
        except queue.Full:
            pass

    def close(self):
        """Finish the files (waits for what is still queued, at most about 20 s)."""
        if self.closed:
            return
        self.closed = True
        try:
            self.q.put(('end',), timeout=5)
        except queue.Full:
            pass
        self.thread.join(timeout=20)
        self._close_video()
        try:
            self.jl.close()
        except OSError:
            pass
        self.info.update(frames=self.frames, dropped=self.dropped, video_files=self.vfile,
                         ended=time.strftime('%Y-%m-%d %H:%M:%S'))
        self._write_info()

    def size_mb(self):
        tot = 0
        for n in os.listdir(self.folder):
            try:
                tot += os.path.getsize(os.path.join(self.folder, n))
            except OSError:
                pass
        return tot / 1e6

    # ------------------------------------------------------------ writer thread
    def _write_info(self):
        try:
            with open(os.path.join(self.folder, 'info.json'), 'w', encoding='utf-8') as f:
                json.dump(self.info, f, ensure_ascii=False, indent=1)
        except OSError:
            pass

    def _run(self):
        while True:
            item = self.q.get()
            if item[0] == 'end':
                break
            try:
                if item[0] == 'l':
                    self.jl.write(json.dumps({'t': round(item[1], 3), 'log': item[2]}, ensure_ascii=False) + '\n')
                else:
                    self._frame(*item[1:])
            except Exception as e:          # a broken pipe, a full disk: keep the AI playing
                self.say(word('錄影出錯，之後不再錄畫面：', 'Recording failed, no more video: ') + str(e))
                self.video_ok = False
                self._close_video()

    def _frame(self, rgb, t, snap):
        rec = {'i': self.frames, 't': round(t, 7)}
        self.frames += 1
        if self.video_ok and t - self.t_disk > 30:
            self.t_disk = t
            if shutil.disk_usage(self.folder).free < MIN_FREE:
                self.say(word('磁碟快滿了（剩不到 3 GB），之後不再錄畫面，只記錄 AI 的判斷', 'The disk is almost full (under 3 GB left): no more video, only the decisions are logged'))
                self.video_ok = False
                self._close_video()
        if self.video_ok and rgb is not None:
            h, w = rgb.shape[:2]
            h2, w2 = h - h % 2, w - w % 2          # H.264 wants even sizes
            if self.proc is None or self.vsize != (w2, h2):
                self._open_video(w2, h2, t)
            # repeat a picture for as long as it was on screen, so the video plays at the real
            # speed; a long gap (the person held the mouse) is cut short
            if self.last_t is not None and t - self.last_t > GAP:
                self.vt0 = t - self.vframes / self.fps
            n = min(int(round((t - self.vt0) * self.fps)) + 1 - self.vframes, int(GAP * self.fps))
            if self.fps >= 60:
                n = max(1, n)            # no picture is ever left out (the video may run a picture ahead and then waits)
            rec['vf'] = self.vfile
            if n <= 0:
                # more pictures a second than the video has: this one is not in the video, the one before is
                rec['v'] = max(0, self.vframes - 1)
            else:
                rec['v'] = self.vframes
                buf = np.ascontiguousarray(rgb[:h2, :w2, :3]).tobytes()
                for _ in range(n):
                    self.proc.stdin.write(buf)
                self.vframes += n
        self.last_t = t
        rec.update(snap)
        self.jl.write(json.dumps(rec, ensure_ascii=False, separators=(',', ':')) + '\n')
        if t - self.t_flush > 1:
            # readable up to here even if the program is killed
            self.t_flush = t
            self.jl.flush()

    def _open_video(self, w, h, t):
        self._close_video()
        self.vfile += 1
        name = 'video.mp4' if self.vfile == 1 else f'video_{self.vfile}.mp4'
        cmd = [self.ffmpeg, '-hide_banner', '-loglevel', 'error', '-y',
               '-f', 'rawvideo', '-pix_fmt', 'rgb24', '-s', f'{w}x{h}', '-framerate', str(self.fps), '-i', '-',
               *(['-c:v', 'libx264rgb', '-preset', 'ultrafast', '-qp', '0'] if self.crf == 0 else      # exactly the pictures the AI got
                 ['-c:v', 'libx264', '-preset', 'veryfast', '-crf', str(self.crf), '-pix_fmt', 'yuv420p']), '-g', str(self.fps),
               # written in pieces, so the file can be played even if the program is killed
               '-movflags', '+frag_keyframe+empty_moov+default_base_moof',
               os.path.join(self.folder, name)]
        # its own process group: Ctrl+C in the window stops the player, which then closes the
        # video properly, instead of killing ffmpeg half way
        self.proc = subprocess.Popen(cmd, stdin=subprocess.PIPE, stdout=subprocess.DEVNULL,
                                     stderr=open(os.path.join(self.folder, 'ffmpeg.log'), 'ab'),
                                     start_new_session=True)
        self.vsize = (w, h)
        self.vframes = 0
        self.vt0 = t
        self.info.setdefault('videos', []).append({'file': name, 'w': w, 'h': h})
        self._write_info()

    def _close_video(self):
        p, self.proc = self.proc, None
        if p is None:
            return
        try:
            p.stdin.close()
        except OSError:
            pass
        try:
            p.wait(timeout=20)
        except subprocess.TimeoutExpired:
            p.kill()
