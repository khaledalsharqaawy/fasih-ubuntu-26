#!/bin/bash
# fasih-mirror-patch — يخلّي فصيح ينزّل الأصوات من وسيط سريع بدل جيت هاب البطيء
# الاستخدام:  bash fasih-mirror-patch.sh
set -u
LIB="$HOME/.local/share/fasih-sd/bin/fasih_voices_lib.py"
[ -f "$LIB" ] || { printf '%s\n' "مش لاقي الملف: $LIB"; exit 1; }

python3 - "$LIB" <<'PY'
import io, sys, shutil, datetime, py_compile, os
p = sys.argv[1]
s = io.open(p, encoding='utf-8').read()
if 'def fast_url(' in s:
    print("الباتش متطبّق خلاص، مش هكرره.")
    raise SystemExit(0)

backup = p + ".bak-" + datetime.datetime.now().strftime("%Y%m%d-%H%M%S")
shutil.copy2(p, backup)

helper = '''APP_VERSION = "1.1.1"

# وسيط سريع لجيت هاب: التحميل المباشر من جيت هاب بيبقى بطيء جداً على بعض الشبكات.
MIRROR = "https://gh-proxy.com/"
_USE_MIRROR = True


def fast_url(url):
	"""بيحوّل رابط جيت هاب على الوسيط السريع، وبيرجع للأصل لو الوسيط فشل."""
	if _USE_MIRROR and isinstance(url, str) and url.startswith("https://github.com/"):
		return MIRROR + url
	return url
'''

edits = []
edits.append(('APP_VERSION = "1.1.1"', helper))
edits.append((
'''    context = _ssl_context()
    if context is None:
        raise RuntimeError("مفيش شهادات أمان على الجهاز، فمش هحمّل من غير تحقق")''',
'''    original_url = url
    url = fast_url(url)
    context = _ssl_context()
    if context is None:
        raise RuntimeError("مفيش شهادات أمان على الجهاز، فمش هحمّل من غير تحقق")'''))
edits.append((
'''        except Exception as exc:
            last = str(exc) or exc.__class__.__name__''',
'''        except Exception as exc:
            last = str(exc) or exc.__class__.__name__
            if _USE_MIRROR and original_url.startswith("https://github.com/"):
                globals()["_USE_MIRROR"] = False
                url = original_url
                log("mirror failed, back to github: %r" % (exc,))'''))
edits.append((
'''        request = urllib.request.Request(CATALOG_URL, headers={"User-Agent": "fasih-sd"})''',
'''        request = urllib.request.Request(fast_url(CATALOG_URL), headers={"User-Agent": "fasih-sd"})'''))
edits.append((
'''        url = voice.get("dataUrl") or voice.get("url")''',
'''        url = fast_url(voice.get("dataUrl") or voice.get("url"))'''))

missing = []
for old, new in edits:
    if s.count(old) != 1:
        missing.append(old.splitlines()[0][:60])
        continue
    s = s.replace(old, new, 1)

if missing:
    print("مش لاقي الأجزاء دي في الملف، مغيرتش حاجة:")
    for m in missing:
        print("   ", m)
    shutil.copy2(backup, p)
    raise SystemExit(1)

io.open(p, 'w', encoding='utf-8').write(s)
try:
    py_compile.compile(p, doraise=True)
except Exception as exc:
    shutil.copy2(backup, p)
    print("الملف بعد التعديل فيه غلط، رجّعته زي ما كان:", exc)
    raise SystemExit(1)

print("تم. النسخة القديمة محفوظة في:", os.path.basename(backup))
PY
