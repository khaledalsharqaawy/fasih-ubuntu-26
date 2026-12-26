#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""خدمة فصيح المقيمة.

بتحمّل خط المعالجة العربي والإعدادات وصوت فصيح مرة واحدة وقت التشغيل، وتقعد
مستنية على مقبس محلي. كل طلب بياخد النص وبيرجّع مسار ملف wav جاهز.

الفايدة: الموديول ما بقاش يدفع تكلفة تحميل خط المعالجة في كل جملة (حوالي ٢٣٠
مللي في أول جملة)، ولا تكلفة البدء البايتوني في كل جملة.

الأمان: لو الخدمة دي مش شغالة أو ماتت، الموديول بيرجع لطريقه القديم لوحده.
الخدمة ما بتلمسش فوكسل ولا أي حاجة برّه مجلد فصيح.
"""

import json
import os
import signal
import socket
import socketserver
import sys
import threading
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

import fasih_synth as F

SOCKET_PATH = F.resident_socket_path()
PID_PATH = SOCKET_PATH[:-len(".sock")] + ".pid"
OUT_DIR = os.path.join(F.CACHE, "resident")
_counter = 0
_counter_lock = threading.Lock()

# ذاكرة صغيرة للنصوص المتكررة: الحروف والأرقام اللي أوركا بتنطقها وهي بيكتب،
# والسطور اللي بتتكرر. مفتاحها النص مع الإعدادات، فلو الإعدادات اتغيرت مفيش خلط.
CACHE_LIMIT = 400
_cache = {}
_cache_lock = threading.Lock()


def next_output():
    global _counter
    with _counter_lock:
        _counter += 1
        number = _counter
    return os.path.join(OUT_DIR, "w-%d-%d.wav" % (os.getpid(), number))


def cleanup(older_than=3600):
    """بيشيل ملفات wav القديمة اللي العملاء ما وصلوش لمسحها."""
    try:
        now = time.time()
        for name in os.listdir(OUT_DIR):
            path = os.path.join(OUT_DIR, name)
            try:
                if now - os.path.getmtime(path) > older_than:
                    os.unlink(path)
            except OSError:
                pass
    except OSError:
        pass


def voice_fingerprint():
    """بصمة ملفات الصوت والإعدادات: لو اتغيرت، الكاش القديم مايتستخدمش.

    من غير دي، لو المستخدم غيّر الصوت أو الجودة، الخدمة كانت هتفضل ترجّع
    الجمل المحفوظة بالصوت القديم."""
    parts = []
    for relative in (os.path.join("data", "voices"),):
        base = os.path.join(F.ROOT, relative)
        try:
            names = sorted(os.listdir(base))
        except OSError:
            continue
        for name in names:
            for item in ("voice.params", os.path.join("24000", "voice.data"),
                         os.path.join("24000", "ms_gain.txt")):
                path = os.path.join(base, name, item)
                try:
                    info = os.stat(path)
                    parts.append("%s/%s:%d:%d" % (name, item, int(info.st_mtime),
                                                  info.st_size))
                except OSError:
                    parts.append("%s/%s:-" % (name, item))
    for extra in (F.SETTINGS, F.ACTIVE):
        try:
            info = os.stat(extra)
            parts.append("%s:%d:%d" % (os.path.basename(extra), int(info.st_mtime),
                                       info.st_size))
        except OSError:
            parts.append("%s:-" % os.path.basename(extra))
    return "|".join(parts)


def cache_key(request):
    return (request.get("text") or "", str(request.get("volume")),
            str(request.get("rate")), str(request.get("pitch")),
            request.get("voice") or "", voice_fingerprint())


def cache_get(key):
    with _cache_lock:
        path = _cache.get(key)
    if path and os.path.exists(path):
        return path
    with _cache_lock:
        _cache.pop(key, None)
    return None


def cache_put(key, path):
    with _cache_lock:
        _cache[key] = path
        if len(_cache) > CACHE_LIMIT:
            for old_key, old_path in list(_cache.items())[:max(1, CACHE_LIMIT // 10)]:
                _cache.pop(old_key, None)
                try:
                    os.unlink(old_path)
                except OSError:
                    pass


class Handler(socketserver.StreamRequestHandler):
    def handle(self):
        try:
            line = self.rfile.readline(1 << 20)
        except OSError:
            return
        if not line:
            return
        try:
            request = json.loads(line.decode("utf-8", "replace"))
        except Exception:
            self.reply({"ok": False, "error": "bad request"})
            return
        text = request.get("text") or ""
        if not text.strip():
            self.reply({"ok": False, "error": "empty"})
            return
        self.reply({"ok": True, "status": "working"})
        key = cache_key(request)
        cached = cache_get(key)
        if cached:
            self.reply({"ok": True, "path": cached, "segments": 0, "cached": True})
            return
        out = next_output()
        # الملف بيتكتب جنب مكانه وبعدين بيتنقل باسمه النهائي، فالعميل مايشوفش
        # ملف نصّه مكتوب أبدًا.
        partial = out + ".part"
        started = time.time()
        try:
            count, error = F.render_to_wav(text,
                                           request.get("volume", F.DEFAULT_VOLUME),
                                           request.get("rate", "0"),
                                           request.get("pitch", "0"),
                                           request.get("voice", ""),
                                           partial)
        except Exception as exc:
            F.log("RESIDENT error: %r" % (exc,))
            count, error = 0, "exception"
        if error:
            try:
                os.unlink(partial)
            except OSError:
                pass
            self.reply({"ok": False, "error": error})
            return
        try:
            os.replace(partial, out)
        except OSError as exc:
            self.reply({"ok": False, "error": "rename failed: %s" % exc})
            return
        if len(text) <= 400:
            cache_put(key, out)
        self.reply({"ok": True, "path": out, "segments": count,
                    "ms": int((time.time() - started) * 1000)})

    def reply(self, payload):
        try:
            self.wfile.write((json.dumps(payload) + "\n").encode("utf-8"))
            self.wfile.flush()
        except OSError:
            pass


class Server(socketserver.ThreadingUnixStreamServer):
    daemon_threads = True
    allow_reuse_address = True


def alive(path):
    """في خدمة شغالة على المقبس ده؟"""
    try:
        sock = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        sock.settimeout(0.3)
        sock.connect(path)
        sock.close()
        return True
    except OSError:
        return False


def prewarm():
    """تحميل خط المعالجة وتوليد كلمة صغيرة، عشان أول جملة حقيقية تكون سريعة."""
    started = time.time()
    try:
        F.prepare("مرحبا")
    except Exception as exc:
        F.log("RESIDENT prewarm prepare failed: %r" % (exc,))
    try:
        warm_path = os.path.join(OUT_DIR, "warm.wav")
        F.synth("Riad", "أهلا", warm_path, "0", "0")
        try:
            os.unlink(warm_path)
        except OSError:
            pass
    except Exception as exc:
        F.log("RESIDENT prewarm synth failed: %r" % (exc,))
    F.log("RESIDENT ready in %.0f ms" % ((time.time() - started) * 1000))


def serve():
    os.makedirs(OUT_DIR, exist_ok=True)
    os.makedirs(os.path.dirname(SOCKET_PATH), mode=0o700, exist_ok=True)
    if os.path.exists(SOCKET_PATH):
        if alive(SOCKET_PATH):
            F.log("RESIDENT already running, leaving it alone")
            return 0
        try:
            os.unlink(SOCKET_PATH)
        except OSError:
            pass
    try:
        server = Server(SOCKET_PATH, Handler)
    except OSError as exc:
        F.log("RESIDENT cannot listen: %r" % (exc,))
        return 1
    try:
        os.chmod(SOCKET_PATH, 0o600)
    except OSError:
        pass
    cleanup()
    prewarm()
    try:
        with open(PID_PATH, "w") as handle:
            handle.write("%d\n" % os.getpid())
    except OSError:
        pass
    F.log("RESIDENT listening on %s (pid %d)" % (SOCKET_PATH, os.getpid()))

    def stop(signum, frame):
        F.log("RESIDENT stopping")
        threading.Thread(target=server.shutdown, daemon=True).start()

    for number in (signal.SIGTERM, signal.SIGINT):
        try:
            signal.signal(number, stop)
        except Exception:
            pass
    try:
        server.serve_forever(poll_interval=0.5)
    finally:
        try:
            server.server_close()
        except Exception:
            pass
        try:
            os.unlink(SOCKET_PATH)
        except OSError:
            pass
        try:
            os.unlink(PID_PATH)
        except OSError:
            pass
    return 0


def main(argv):
    if "--serve" in argv or len(argv) == 1:
        return serve()
    if "--status" in argv:
        running = alive(SOCKET_PATH)
        print("running" if running else "stopped", SOCKET_PATH)
        return 0 if running else 1
    if "--stop" in argv:
        pid = 0
        try:
            pid = int(open(PID_PATH).read().strip() or 0)
        except Exception:
            pid = 0
        if pid:
            try:
                os.kill(pid, signal.SIGTERM)
                print("stopped %d" % pid)
            except OSError as exc:
                print("stop failed: %s" % exc)
        try:
            os.unlink(SOCKET_PATH)
        except OSError:
            pass
        return 0
    print("usage: fasih_srv.py [--serve|--status|--stop]")
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv))
