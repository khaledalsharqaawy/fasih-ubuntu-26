#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""خادم التشكيل لفصيح: بيحمّل موديل التشكيل مرة واحدة وبيخدم الطلبات على مقبس محلي.

ليه خادم؟ تحميل الموديل بياخد وقت، ولو حمّلناه مع كل جملة الصوت هيتأخر.
الخادم بيفضل صاحي، وبيقفل نفسه لوحده بعد نص ساعة من غير استخدام.

البروتوكول: سطر واحد داخل، سطر واحد خارج. "PING" بيرجع "READY".
"""

import os
import select
import socket
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
PYDIR = os.path.join(ROOT, "py")

IDLE_SECONDS = 1800
CACHE = os.path.join(os.environ.get("XDG_CACHE_HOME") or
                     os.path.expanduser("~/.cache"), "fasih-sd")
LOG = os.path.join(CACHE, "diac.log")


def log(message):
    try:
        os.makedirs(CACHE, exist_ok=True)
        with open(LOG, "a", encoding="utf-8") as handle:
            handle.write("%s %s\n" % (time.strftime("%H:%M:%S"), message))
    except OSError:
        pass


def socket_path():
    base = os.environ.get("XDG_RUNTIME_DIR") or "/tmp"
    folder = os.path.join(base, "fasih-sd")
    try:
        os.makedirs(folder, mode=0o700, exist_ok=True)
    except OSError:
        folder = "/tmp"
    return os.path.join(folder, "diac-%d.sock" % os.getuid())


def load_model():
    sys.path.insert(0, PYDIR)
    sys.path.insert(0, os.path.join(PYDIR, "pylibs"))
    import fasih_prep
    fasih_prep.prep("بسم الله")
    return fasih_prep.prep


def main(argv):
    if "--selftest" in argv:
        try:
            prep = load_model()
            out = prep("بسم الله الرحمن الرحيم")
            ok = any("\u064b" <= char <= "\u0652" for char in out)
            print("OK %s" % out)
            return 0 if ok else 1
        except ImportError as exc:
            # مفيش onnxruntime متوافق مع نسخة البايثون دي: الصوت شغال، الحركات لأ
            print("UNAVAILABLE %s" % (" ".join(str(exc).split())[:120],))
            return 3
        except BaseException as exc:
            print("FAILED %r" % (exc,))
            return 1

    path = socket_path()
    try:
        prep = load_model()
    except BaseException as exc:
        log("MODEL FAILED %r" % (exc,))
        return 2

    if os.path.exists(path):
        try:
            os.unlink(path)
        except OSError:
            pass
    server = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
    try:
        server.bind(path)
    except OSError as exc:
        log("BIND FAILED %r" % (exc,))
        return 0
    try:
        os.chmod(path, 0o600)
        server.listen(8)
        log("READY %s" % path)
        last = time.time()
        while True:
            ready, _, _ = select.select([server], [], [], 60)
            if not ready:
                if time.time() - last > IDLE_SECONDS:
                    log("IDLE EXIT")
                    break
                continue
            try:
                conn, _ = server.accept()
            except OSError as exc:
                log("ACCEPT FAILED %r" % (exc,))
                continue
            conn.settimeout(15)
            try:
                buf = b""
                while b"\n" not in buf:
                    chunk = conn.recv(65536)
                    if not chunk:
                        break
                    buf += chunk
                line = buf.split(b"\n", 1)[0].decode("utf-8", "replace")
                if not line.strip():
                    answer = ""
                elif line.strip() == "PING":
                    answer = "READY"
                else:
                    try:
                        answer = prep(line)
                    except BaseException as exc:
                        log("PREP FAILED %r" % (exc,))
                        answer = line
                conn.sendall((answer.replace("\n", " ") + "\n").encode("utf-8"))
            except Exception as exc:
                log("CONN ERROR %r" % (exc,))
            finally:
                try:
                    conn.close()
                except OSError:
                    pass
            last = time.time()
    finally:
        try:
            os.unlink(path)
        except OSError:
            pass
        log("EXIT")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
