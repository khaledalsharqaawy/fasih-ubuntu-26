# -*- coding: utf-8 -*-
"""قلب أداة أصوات فصيح: القايمة، التنزيل، التحقق، التسطيب، والصوت النشط.

بيستخدمها الأمر النصّي (bin/fasih-voices) والنافذة الرسومية (bin/fasih-voices-gui)،
فالسلوك واحد في الاتنين.
"""

import base64
import hashlib
import io
import json
import os
import struct
import re
import shutil
import ssl
import subprocess
import sys
import tempfile
import time
import urllib.request
import zipfile

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
CATALOG = os.path.join(ROOT, "data", "voices-catalog.json")
VOICES = os.path.join(ROOT, "data", "voices")
ENGINE = os.path.join(ROOT, "bin", "RHVoice-test.real")
LIBDIR = os.path.join(ROOT, "lib")
DATADIR = os.path.join(ROOT, "data")
CONFDIR = os.path.join(ROOT, "config")
ACTIVE = os.path.join(CONFDIR, "voice-ar")
PUNCT = os.path.join(CONFDIR, "punctuation")   # "on" = الترقيم بيتنطق، وأي حاجة تانية = مقفول
MODCONF = os.path.join(os.path.expanduser("~"), ".config", "speech-dispatcher", "modules", "fasih.conf")
CACHE = os.path.join(os.environ.get("XDG_CACHE_HOME") or os.path.expanduser("~/.cache"), "fasih-sd")
LOG = os.path.join(CACHE, "voices.log")
ERRORS = os.path.join(CONFDIR, "download-errors.json")
SDGENERIC_CANDIDATES = (
    "/usr/lib/speech-dispatcher-modules/sd_generic",
    "/usr/lib64/speech-dispatcher-modules/sd_generic",
    "/usr/lib/x86_64-linux-gnu/speech-dispatcher-modules/sd_generic",
)
DEFAULT_AR = "Riad"
MB = 1048576.0


def log(message):
    try:
        os.makedirs(CACHE, exist_ok=True)
        with open(LOG, "a", encoding="utf-8") as handle:
            handle.write("%s %s\n" % (time.strftime("%H:%M:%S"), message))
    except OSError:
        pass


VARIANTS = os.path.join(ROOT, "data", "variants")
QUALITY_DEFAULTS = {"clarity": 50, "breathiness": "b0", "repair": False, "ms": True}


def quality_state():
    state = dict(QUALITY_DEFAULTS)
    data = settings()
    saved = data.get("quality") if isinstance(data.get("quality"), dict) else {}
    for key in ("clarity", "breathiness", "repair", "ms"):
        if key in saved:
            state[key] = saved[key]
    try:
        state["clarity"] = max(0, min(100, int(state["clarity"])))
    except (TypeError, ValueError):
        state["clarity"] = 50
    if state["breathiness"] not in ("b0", "b6", "b12", "b20"):
        state["breathiness"] = "b0"
    state["repair"] = bool(state["repair"])
    state["ms"] = bool(state["ms"])
    return state


def variants():
    """الأصوات اللي عندها ملفات بدائل (تصحيح الجودة)."""
    try:
        return sorted(name for name in os.listdir(VARIANTS)
                      if os.path.isdir(os.path.join(VARIANTS, name)))
    except OSError:
        return []


def _atomic_write(path, data):
    tmp = path + ".tmp"
    with open(tmp, "wb") as handle:
        handle.write(data)
    os.replace(tmp, path)


def apply_quality(state=None):
    """بيكتب ملفات الصوت حسب إعدادات الجودة. بيرجع (عدد اللي اتغيّر، نص الخطأ)."""
    state = state or quality_state()
    changed = 0
    beta = state["clarity"] * 0.6 / 100.0
    for name in variants():
        vdir = os.path.join(VARIANTS, name)
        base = os.path.join(vdir, "base.data")
        voice = os.path.join(ROOT, "data", "voices", name)
        if not os.path.isfile(base) or not os.path.isdir(voice):
            continue
        with open(base, "rb") as handle:
            data = bytearray(handle.read())
        order = []
        if state["breathiness"] != "b0":
            order.append(state["breathiness"] + ".patch")
        if state["repair"]:
            order.append("repair.patch")
        for patch in order:
            path = os.path.join(vdir, patch)
            if not os.path.isfile(path):
                continue
            with open(path, "rb") as handle:
                payload = handle.read()
            if payload[:4] != b"FPAT":
                continue
            count = struct.unpack_from("<I", payload, 4)[0]
            position = 8
            for _ in range(count):
                offset, length = struct.unpack_from("<QI", payload, position)
                position += 12
                data[offset:offset + length] = payload[position:position + length]
                position += length
        target = os.path.join(voice, "24000")
        os.makedirs(target, exist_ok=True)
        _atomic_write(os.path.join(target, "voice.data"), bytes(data))
        gain = 0.7
        try:
            with open(os.path.join(vdir, "gain.txt")) as handle:
                gain = float(handle.read().strip())
        except (OSError, ValueError):
            pass
        _atomic_write(os.path.join(voice, "voice.params"),
                      ("beta=%.3f\ngain=%.3f\n" % (beta, gain)).encode())
        ms_source = os.path.join(vdir, "ms_gain.txt")
        ms_target = os.path.join(target, "ms_gain.txt")
        if state["ms"] and os.path.isfile(ms_source):
            with open(ms_source, "rb") as handle:
                _atomic_write(ms_target, handle.read())
        elif os.path.exists(ms_target):
            os.remove(ms_target)
        changed += 1
    return changed, ""


USER_DIC = os.path.join(CONFDIR, "user-dic.json")


def user_dictionary():
    """قاموس النطق: لستة من {original, replacement}."""
    try:
        with open(USER_DIC, "r", encoding="utf-8") as handle:
            data = json.load(handle)
        if isinstance(data, list):
            return [e for e in data if isinstance(e, dict) and e.get("original")]
    except OSError:
        pass
    except ValueError as exc:
        log("user-dic.json مش مقروء: %s" % (exc,))
    return []


def save_user_dictionary(entries):
    try:
        os.makedirs(CONFDIR, exist_ok=True)
        tmp = USER_DIC + ".tmp"
        with open(tmp, "w", encoding="utf-8") as handle:
            json.dump(entries, handle, ensure_ascii=False, indent=1)
        os.replace(tmp, USER_DIC)
        return ""
    except OSError as exc:
        return str(exc)


def punctuation_on():
    """هل نطق علامات الترقيم مفتوح؟ الافتراضي مقفول."""
    try:
        with open(PUNCT, "r", encoding="utf-8") as handle:
            return handle.read().strip().lower() in ("on", "1", "yes", "true")
    except OSError:
        return False


VOICE_EN_FILE = os.path.join(CONFDIR, "voice-en")


def english_voice_name():
    try:
        with open(VOICE_EN_FILE, "r", encoding="utf-8") as handle:
            name = handle.read().strip()
    except OSError:
        return "Bdl"
    return name or "Bdl"


def set_english_voice(name):
    try:
        os.makedirs(CONFDIR, exist_ok=True)
        with open(VOICE_EN_FILE, "w", encoding="utf-8") as handle:
            handle.write((name or "Bdl") + "\n")
        return ""
    except OSError as exc:
        return str(exc)


def english_voices():
    """الأصوات الإنجليزية المتسطبة، عشان يختار الصوت الثانوي."""
    names = []
    root = os.path.join(ROOT, "data", "voices")
    try:
        for name in sorted(os.listdir(root)):
            info = os.path.join(root, name, "voice.info")
            try:
                with open(info, "r", encoding="utf-8", errors="replace") as handle:
                    text = handle.read().lower()
            except OSError:
                continue
            if "english" in text or "en" in text.split():
                names.append(name)
    except OSError:
        pass
    return names


def set_punctuation(on):
    """بيحفظ الإعداد. بيرجع نص الخطأ، أو فاضي لو اتحفظ."""
    try:
        os.makedirs(CONFDIR, exist_ok=True)
        with open(PUNCT, "w", encoding="utf-8") as handle:
            handle.write("on\n" if on else "off\n")
        return ""
    except OSError as exc:
        return str(exc)


SETTINGS = os.path.join(CONFDIR, "settings.json")
DEFAULT_SETTINGS = {
    "textnorm": {"counted": True, "dates": True, "hijri": False, "times": True,
                 "currency": True, "abbrev": True, "honorifics": True, "phone": True},
    "pausal_ending": True,
    "full_case": False,
    "proofing": False,
    "read_emojis": True,
    "mixed_priority": "auto",
}


def settings():
    """إعدادات القراءة، بنفس ترتيب الإضافة. الافتراضي زي الإضافة بالظبط."""
    data = json.loads(json.dumps(DEFAULT_SETTINGS))
    try:
        with open(SETTINGS, "r", encoding="utf-8") as handle:
            saved = json.load(handle)
        if isinstance(saved, dict):
            for key, value in saved.items():
                if key == "textnorm" and isinstance(value, dict):
                    data["textnorm"].update({k: bool(v) for k, v in value.items()})
                elif key == "quality" and isinstance(value, dict):
                    data.setdefault("quality", {}).update(value)
                elif key in data:
                    data[key] = value
    except OSError:
        pass
    except ValueError as exc:
        log("settings.json مش مقروء: %s" % (exc,))
    return data


def save_settings(data):
    """بيحفظ الإعدادات كاملة. بيرجع نص الخطأ أو فاضي."""
    merged = settings()
    for key, value in (data or {}).items():
        if key == "textnorm" and isinstance(value, dict):
            merged["textnorm"].update({k: bool(v) for k, v in value.items()})
        elif key == "quality" and isinstance(value, dict):
            merged.setdefault("quality", {}).update(value)
        elif key in merged:
            merged[key] = value
    try:
        os.makedirs(CONFDIR, exist_ok=True)
        tmp = SETTINGS + ".tmp"
        with open(tmp, "w", encoding="utf-8") as handle:
            json.dump(merged, handle, ensure_ascii=False, indent=1)
        os.replace(tmp, SETTINGS)
        return ""
    except OSError as exc:
        return str(exc)


def size_text(size):
    return "%.1f ميجا" % (size / MB)


UI_LANG = os.path.join(CONFDIR, "ui-language")
_UI_STRINGS = None


def ui_language():
    """لغة الواجهة: ar أو en. الافتراضي عربي."""
    try:
        with open(UI_LANG, encoding="utf-8") as handle:
            value = handle.read().strip()
        if value in ("ar", "en"):
            return value
    except OSError:
        pass
    return "ar"


def set_ui_language(value):
    os.makedirs(CONFDIR, exist_ok=True)
    with open(UI_LANG, "w", encoding="utf-8") as handle:
        handle.write("en" if value == "en" else "ar")


def ui_strings():
    global _UI_STRINGS
    if _UI_STRINGS is None:
        try:
            with open(os.path.join(DATADIR, "ui-strings.json"), encoding="utf-8") as handle:
                _UI_STRINGS = json.load(handle)
        except (OSError, ValueError):
            _UI_STRINGS = {}
    return _UI_STRINGS


def tr(text):
    """بيترجم نص الواجهة لو اللغة إنجليزي. أي نص مش في الجدول بيرجع زي ما هو."""
    if not text or ui_language() != "en":
        return text
    if not isinstance(text, str):
        return text
    return ui_strings().get(text, text)


def size_local(size):
    if ui_language() == "en":
        return "%.0f MB" % (size / MB)
    return "%.0f ميجا" % (size / MB)


def voice_label(voice):
    """اسم الصوت المعروض: عربي في الواجهة العربية، لاتيني في الإنجليزية."""
    if ui_language() == "en":
        return voice.get("name") or voice.get("name_ar") or ""
    return voice.get("name_ar") or voice.get("name") or ""


APP_VERSION = "1.1.1"

# ملف صغير فيه سطر واحد: الإصدار|رابط التنزيل|التاريخ
# بيتقرا من نفس المستضيف اللي الحزمة بتتنزل منه.
UPDATE_URL = "https://drive.google.com/uc?export=download&id=1V8fUZY94bKyRuZrElf5cMj-wSEV9uguo"


def _version_tuple(text):
    parts = []
    for piece in str(text).strip().replace("-", ".").split("."):
        digits = "".join(ch for ch in piece if ch.isdigit())
        parts.append(int(digits) if digits else 0)
    while len(parts) < 3:
        parts.append(0)
    return tuple(parts[:3])


def check_app_update(timeout=8):
    """بيسأل على آخر إصدار. بيرجع (الإصدار، رابط التنزيل، نص الخطأ)."""
    import urllib.request
    try:
        request = urllib.request.Request(UPDATE_URL, headers={"User-Agent": "fasih-sd"})
        with urllib.request.urlopen(request, timeout=timeout, context=_ssl_context()) as response:
            text = response.read(4096).decode("utf-8", "replace")
    except Exception as exc:
        return "", "", "تعذر الوصول لخادم التحديث: %s" % exc
    fields = [field.strip() for field in text.replace("\n", "|").split("|")]
    fields = [field for field in fields if field]
    if not fields:
        return "", "", "ملف التحديث فاضي"
    latest = fields[0]
    url = ""
    for field in fields[1:]:
        if field.lower().startswith("http"):
            url = field
            break
    return latest, url, ""


def app_update_available(latest):
    """فيه إصدار أحدث من اللي عندنا؟"""
    try:
        return _version_tuple(latest) > _version_tuple(APP_VERSION)
    except Exception:
        return False


CATALOG_URL = "https://github.com/riadassoum/Fasih/releases/download/voices/voices.json"
CATALOG_CACHE = os.path.join(CONFDIR, "catalog.json")
_LANG = {"ArabicEnglish": "عربي وإنجليزي", "English": "إنجليزي", "EnglishGB": "إنجليزي بريطاني",
         "French": "فرنسي", "German": "ألماني", "Norwegian": "نرويجي", "Turkish": "تركي"}
_QUALITY = {"compact": "عادي", "premium": "ممتاز"}


def refresh_catalog():
    """بينزّل قايمة الأصوات من نفس مصدر الإضافة. بيرجع (عدد الجديد، عدد الكل، نص الخطأ)."""
    try:
        import urllib.request
        request = urllib.request.Request(CATALOG_URL, headers={"User-Agent": "fasih-sd"})
        with urllib.request.urlopen(request, timeout=20, context=_ssl_context()) as response:
            raw = response.read()
        data = json.loads(raw.decode("utf-8"))
    except Exception as exc:
        return 0, 0, str(exc)
    voices = data.get("voices") if isinstance(data, dict) else data
    if not isinstance(voices, list) or not voices:
        return 0, 0, "القايمة رجعت فاضية"
    entries = []
    for voice in voices:
        url = voice.get("dataUrl") or voice.get("url")
        md5 = voice.get("dataMd5") or voice.get("md5")
        if not url or not md5:
            continue
        entries.append({
            "id": voice.get("id"),
            "name": voice.get("name"),
            "name_ar": voice.get("name_ar") or voice.get("name"),
            "language": _LANG.get(voice.get("language") or "", "عربي"),
            "quality": _QUALITY.get(voice.get("quality", "compact"), "عادي"),
            "size": int(voice.get("size") or 0),
            "url": url,
            "md5": md5,
        })
    known = {v["id"] for v in catalog()}
    fresh = [e for e in entries if e["id"] not in known]
    try:
        os.makedirs(CONFDIR, exist_ok=True)
        with open(CATALOG_CACHE, "w", encoding="utf-8") as handle:
            json.dump({"voices": entries}, handle, ensure_ascii=False, indent=1)
    except OSError as exc:
        return len(fresh), len(entries), "اتنزلت بس مش اتخزنت: %s" % (exc,)
    return len(fresh), len(entries), ""


def catalog():
    cached = os.path.join(CONFDIR, "catalog.json")
    try:
        with open(cached, "r", encoding="utf-8") as handle:
            data = json.load(handle)
        voices = data.get("voices") if isinstance(data, dict) else data
        if isinstance(voices, list) and voices:
            return voices
    except OSError:
        pass
    except ValueError:
        pass
    return _bundled_catalog()


def _bundled_catalog():
    with open(CATALOG, encoding="utf-8") as handle:
        return json.load(handle)["voices"]


def installed():
    """{اسم الصوت: {"size": بايت, "language": نص, "folder": مجلد}}"""
    found = {}
    try:
        folders = os.listdir(VOICES)
    except OSError:
        return found
    for folder in folders:
        info = os.path.join(VOICES, folder, "voice.info")
        name = folder
        language = ""
        try:
            with open(info, encoding="utf-8") as handle:
                for line in handle:
                    if line.startswith("name="):
                        name = line.split("=", 1)[1].strip()
                    elif line.startswith("language="):
                        language = line.split("=", 1)[1].strip()
        except OSError:
            pass
        size = 0
        try:
            size = os.path.getsize(os.path.join(VOICES, folder, "24000", "voice.data"))
        except OSError:
            pass
        premium = (os.path.isfile(os.path.join(VOICES, folder, "units.bin"))
                   or os.path.isfile(os.path.join(VOICES, folder, "audio.opa")))
        if premium:
            size = 0
            for root, _dirs, files in os.walk(os.path.join(VOICES, folder)):
                for item in files:
                    try:
                        size += os.path.getsize(os.path.join(root, item))
                    except OSError:
                        pass
        found[name] = {"size": size, "language": language, "folder": folder,
                       "quality": "ممتاز" if premium else "عادي"}
    return found


def arabic_installed():
    names = [(name, info) for name, info in installed().items()
             if info["language"].lower() in ("arabic", "arabicenglish")]
    names.sort(key=lambda item: (item[0] != DEFAULT_AR, item[0]))
    return names


def active():
    try:
        with open(ACTIVE, encoding="utf-8") as handle:
            name = handle.read().strip()
        if name:
            return name
    except OSError:
        pass
    return DEFAULT_AR


def set_active(name):
    os.makedirs(CONFDIR, exist_ok=True)
    with open(ACTIVE, "w", encoding="utf-8") as handle:
        handle.write(name + "\n")


def _ssl_context():
    try:
        return ssl.create_default_context()
    except Exception:
        pass
    try:
        import certifi
        return ssl.create_default_context(cafile=certifi.where())
    except Exception:
        return None


DOWNLOAD_ATTEMPTS = 4
DOWNLOAD_TIMEOUT = 120
ENGINE_TIMEOUT = 240


def free_bytes(path):
    try:
        stat = os.statvfs(path)
        return stat.f_bavail * stat.f_frsize
    except OSError:
        return 0


def download(url, path, byte_progress=None, expected=0, attempts=0):
    """بينزّل الملف، ولو الوصلة قطعت بيكمّل من اللي نزل (Range) ويحاول تاني.

    expected = الحجم المفروض بالبايت من القايمة. لو الملف اللي نزل أقل منه، ده تنزيل
    ناقص مش ملف بايظ، فبنكمّل بدل ما نرميه ونبدأ من الأول.
    """
    context = _ssl_context()
    if context is None:
        raise RuntimeError("مفيش شهادات أمان على الجهاز، فمش هحمّل من غير تحقق")
    if not attempts:
        # الملف الكبير محتاج محاولات أكتر: كل محاولة بتكمّل من اللي نزل
        attempts = min(10, DOWNLOAD_ATTEMPTS + int((expected or 0) / (64 * MB)))
    last = ""
    for attempt in range(1, attempts + 1):
        start = 0
        if os.path.exists(path):
            start = os.path.getsize(path)
        if expected and start > expected:
            try:
                os.unlink(path)
            except OSError:
                pass
            start = 0
        if expected and start == expected:
            return start
        headers = {"User-Agent": "fasih-sd"}
        if start:
            headers["Range"] = "bytes=%d-" % start
        request = urllib.request.Request(url, headers=headers)
        try:
            with urllib.request.urlopen(request, timeout=DOWNLOAD_TIMEOUT, context=context) as response:
                mode = "wb"
                if start and getattr(response, "status", 200) == 206:
                    mode = "ab"
                else:
                    start = 0
                total = 0
                try:
                    total = int(response.headers.get("Content-Length") or 0)
                except (TypeError, ValueError):
                    total = 0
                total += start
                done = start
                with open(path, mode) as out:
                    while True:
                        chunk = response.read(262144)
                        if not chunk:
                            break
                        out.write(chunk)
                        done += len(chunk)
                        if byte_progress is not None:
                            try:
                                byte_progress(done, total)
                            except Exception:
                                pass
            got = os.path.getsize(path) if os.path.exists(path) else 0
            if expected and got != expected:
                last = "نزل %d بايت من %d" % (got, expected)
                log("download short %s attempt %d: %s" % (url, attempt, last))
                time.sleep(min(attempt, 4))
                continue
            return got
        except Exception as exc:
            last = str(exc) or exc.__class__.__name__
            if "416" in last and start:
                # الملف اللي عندنا أكبر من اللي على السيرفر أو خلص: نبدأ من الأول
                try:
                    os.unlink(path)
                except OSError:
                    pass
            log("download attempt %d failed %s: %r" % (attempt, url, exc))
            if attempt < attempts:
                time.sleep(min(2 * attempt, 8))
    raise IOError(last or "الوصلة قطعت")


def _unpack_premium(data_dir, name):
    """الصوت الممتاز: الملفات بتتحط مباشرة في مجلد الصوت، و units.bin.q بيتفك لـ units.bin."""
    target = os.path.join(VOICES, name)
    os.makedirs(target, exist_ok=True)
    for item in os.listdir(data_dir):
        source = os.path.join(data_dir, item)
        if not os.path.isfile(source) or item == "units.bin.q":
            continue
        shutil.copyfile(source, os.path.join(target, item))
    packed = os.path.join(data_dir, "units.bin.q")
    if not os.path.isfile(packed):
        return "الصوت الممتاز من غير ملف units.bin.q"
    converter = os.path.join(HERE, "fasih_unq.py")
    result = subprocess.run([sys.executable or "python3", converter, packed,
                             os.path.join(target, "units.bin")],
                            stdout=subprocess.PIPE, stderr=subprocess.STDOUT, timeout=300)
    if result.returncode != 0 or not os.path.isfile(os.path.join(target, "units.bin")):
        shutil.rmtree(target, ignore_errors=True)
        detail = (result.stdout or b"").decode("utf-8", "replace")[-200:]
        return "فكّ ضغط الصوت فشل: %s" % detail
    return ""


def _unpack_language(zip_path):
    """ملفات لغة (زي الألماني والنرويجي والتركي): بتتحط في data/languages مش في الأصوات."""
    temp = tempfile.mkdtemp(prefix="fasih-lang-")
    try:
        with zipfile.ZipFile(zip_path) as archive:
            archive.extractall(temp)
        data = os.path.join(temp, "data")
        name = ""
        info = os.path.join(data, "language.info")
        try:
            with open(info, encoding="utf-8") as handle:
                for line in handle:
                    if line.startswith("name="):
                        name = line.split("=", 1)[1].strip()
                        break
        except OSError:
            pass
        if not name:
            name = os.path.basename(os.path.dirname(zip_path)).split("-")[-1] or "Language"
        target = os.path.join(DATADIR, "languages", name)
        os.makedirs(target, exist_ok=True)
        copied = 0
        for item in os.listdir(data):
            source = os.path.join(data, item)
            if os.path.isfile(source):
                shutil.copyfile(source, os.path.join(target, item))
                copied += 1
        if not copied:
            shutil.rmtree(target, ignore_errors=True)
            return "", "ملفات اللغة جوه الملف مش موجودة"
        return name, ""
    finally:
        shutil.rmtree(temp, ignore_errors=True)


def is_language_pack(zip_path):
    try:
        with zipfile.ZipFile(zip_path) as archive:
            return any(name.endswith("data/language.info") for name in archive.namelist())
    except Exception:
        return False


def _unpack(zip_path):
    if is_language_pack(zip_path):
        return _unpack_language(zip_path)
    temp = tempfile.mkdtemp(prefix="fasih-voice-")
    try:
        with zipfile.ZipFile(zip_path) as archive:
            archive.extractall(temp)
        data = os.path.join(temp, "data")
        variants = os.path.join(temp, "variants")
        info = os.path.join(data, "voice.info")
        base = os.path.join(variants, "base.data")
        if os.path.isfile(os.path.join(data, "units.bin.q")):
            name = None
            try:
                with open(info, encoding="utf-8") as handle:
                    for line in handle:
                        if line.startswith("name="):
                            name = line.split("=", 1)[1].strip()
                            break
            except OSError:
                pass
            if not name:
                return None, "الصوت من غير اسم"
            error = _unpack_premium(data, name)
            if error:
                return None, error
            return name, ""
        if not (os.path.isfile(info) and os.path.isfile(base)):
            return None, "الملف اللي نزل مش صوت فصيح معروف"
        name = None
        with open(info, encoding="utf-8") as handle:
            for line in handle:
                if line.startswith("name="):
                    name = line.split("=", 1)[1].strip()
                    break
        if not name:
            return None, "الصوت من غير اسم"
        gain = 0.7
        try:
            with open(os.path.join(variants, "gain.txt"), encoding="utf-8") as handle:
                gain = float(handle.read().strip())
        except (OSError, ValueError):
            pass
        target = os.path.join(VOICES, name)
        os.makedirs(os.path.join(target, "24000"), exist_ok=True)
        shutil.copyfile(info, os.path.join(target, "voice.info"))
        with open(os.path.join(target, "voice.params"), "w", encoding="utf-8") as handle:
            handle.write("beta=0.300\ngain=%.3f\n" % gain)
        shutil.copyfile(base, os.path.join(target, "24000", "voice.data"))
        for source, destination in (
                (os.path.join(data, "24000", "bpf.txt"), os.path.join(target, "24000", "bpf.txt")),
                (os.path.join(variants, "ms_gain.txt"), os.path.join(target, "24000", "ms_gain.txt"))):
            if os.path.isfile(source):
                shutil.copyfile(source, destination)
        # بدائل الصوت (النَّفَس وإصلاح الحروف) عشان إعدادات الجودة تشتغل عليه كمان
        keep = os.path.join(VARIANTS, name)
        try:
            os.makedirs(keep, exist_ok=True)
            for item in os.listdir(variants):
                source = os.path.join(variants, item)
                if os.path.isfile(source):
                    shutil.copyfile(source, os.path.join(keep, item))
        except OSError as exc:
            log("variants مش اتنسخت: %s" % (exc,))
        return name, ""
    finally:
        shutil.rmtree(temp, ignore_errors=True)


SYNTH = os.path.join(HERE, "fasih_synth.py")


def convert_text(text, voice, out_path, progress=None, cancelled=None):
    """بيحوّل نص لملف WAV بصوت معيّن. بيرجع (عدد المقاطع، نص الخطأ)."""
    import wave
    try:
        import book_text
    except Exception as exc:
        return 0, "قارئ الملفات مش موجود: %s" % (exc,)
    chunks = book_text.pieces(text or "")
    if not chunks:
        return 0, "مفيش نص في الملف"
    params = None
    done = 0
    temp = out_path + ".part"
    try:
        with wave.open(temp, "wb") as out:
            for index, item in enumerate(chunks):
                chunk = item[0] if isinstance(item, tuple) else item
                if cancelled is not None and cancelled():
                    raise RuntimeError("اتلغى")
                env = dict(os.environ)
                env["FASIH_SD_STDOUT"] = "1"
                env["PYTHONPATH"] = HERE + (":" + env["PYTHONPATH"] if env.get("PYTHONPATH") else "")
                result = subprocess.run([sys.executable or "python3", SYNTH, chunk, "--voice", voice],
                                        stdout=subprocess.PIPE, stderr=subprocess.PIPE, env=env, timeout=180)
                data = result.stdout or b""
                if not data:
                    detail = (result.stderr or b"").decode("utf-8", "replace").strip()[-160:]
                    raise RuntimeError("مقطع %d فشل: %s" % (index + 1, detail or "مفيش صوت"))
                handle = wave.open(io.BytesIO(data), "rb")
                if params is None:
                    params = (handle.getnchannels(), handle.getsampwidth(), handle.getframerate())
                    out.setnchannels(params[0])
                    out.setsampwidth(params[1])
                    out.setframerate(params[2])
                out.writeframes(handle.readframes(handle.getnframes()))
                handle.close()
                done += 1
                if progress is not None:
                    progress(done, len(chunks))
        os.replace(temp, out_path)
        return done, ""
    except Exception as exc:
        try:
            os.unlink(temp)
        except OSError:
            pass
        return done, str(exc)


PROBE_AR = "فحص الصوت"
PROBE_EN = "voice check"


def voice_language(voice_name):
    try:
        with open(os.path.join(VOICES, voice_name, "voice.info"), encoding="utf-8") as handle:
            for line in handle:
                if line.startswith("language="):
                    return line.split("=", 1)[1].strip()
    except OSError:
        pass
    return ""


def probe_text(voice_name):
    """المحرك مابيطلعش صوت لو النص بلغة غير لغة الصوت، فالفحص لازم يكون بلغة الصوت نفسه."""
    language = voice_language(voice_name).lower()
    if language.startswith("arab"):
        return PROBE_AR
    return PROBE_EN


LAST_ENGINE_ERROR = ""


def _engine_writes(voice_name, text):
    env = dict(os.environ)
    env["LD_LIBRARY_PATH"] = LIBDIR + (":" + env["LD_LIBRARY_PATH"] if env.get("LD_LIBRARY_PATH") else "")
    env["RHVOICE_DATA_PATH"] = DATADIR
    env["RHVOICE_CONFIG_PATH"] = CONFDIR
    handle, path = tempfile.mkstemp(suffix=".wav")
    os.close(handle)
    try:
        global LAST_ENGINE_ERROR
        result = subprocess.run([ENGINE, "-p", voice_name, "-v", "200", "-o", path],
                                input=text + "\n", text=True, env=env, timeout=ENGINE_TIMEOUT,
                                stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)
        if os.path.getsize(path) > 44:
            return True
        LAST_ENGINE_ERROR = (result.stderr or "").strip()[-200:] or "المحرك مطلّعش صوت"
        return False
    except Exception as exc:
        LAST_ENGINE_ERROR = str(exc)[-200:]
        return False
    finally:
        try:
            os.unlink(path)
        except OSError:
            pass


def engine_ok(voice_name):
    text = probe_text(voice_name)
    if _engine_writes(voice_name, text):
        return True
    # جرّب النص التاني قبل ما نحكم إن المحرك رافض الصوت
    other = PROBE_EN if text == PROBE_AR else PROBE_AR
    return _engine_writes(voice_name, other)


def _sd_generic():
    for path in SDGENERIC_CANDIDATES:
        if os.access(path, os.X_OK):
            return path
    return None


def module_voices(conf):
    module = _sd_generic()
    if module is None:
        return None
    try:
        result = subprocess.run([module, conf], input="INIT\nLIST VOICES\nQUIT\n", text=True,
                                env=dict(os.environ), timeout=20, stdout=subprocess.PIPE,
                                stderr=subprocess.DEVNULL)
    except Exception:
        return None
    names = []
    for line in result.stdout.splitlines():
        if line.startswith("200-"):
            names.append(line[4:].split("\t")[0])
    return names or None


def rename_slot(voice_name):
    """بيخلّي اسم الصوت العربي المعلن في الموديول هو الصوت النشط، وبيرجّع الإعداد لو الموديول رفضه."""
    if not voice_language(voice_name).lower().startswith("arab"):
        # مكان الصوت العربي ما يتغيّرش لصوت بلغة تانية، وإلا العربي بيخرس
        return False, "الصوت ده مش عربي، فمش هياخد مكان الصوت العربي"
    if not os.path.isfile(MODCONF):
        return True, ""
    try:
        with open(MODCONF, encoding="utf-8") as handle:
            original = handle.read()
    except OSError:
        return True, ""
    lines = original.splitlines()
    changed = False
    for index, line in enumerate(lines):
        if re.match(r'^\s*AddVoice\s+"ar"\s+"male1"\s', line):
            new = 'AddVoice "ar" "male1" "%s"' % voice_name
            if line != new:
                lines[index] = new
                changed = True
            break
    if not changed:
        return True, ""
    try:
        with open(MODCONF, "w", encoding="utf-8") as handle:
            handle.write("\n".join(lines) + "\n")
    except OSError:
        return True, ""
    names = module_voices(MODCONF)
    if names is not None and voice_name not in names:
        try:
            with open(MODCONF, "w", encoding="utf-8") as handle:
                handle.write(original)
        except OSError:
            pass
        return False, "الموديول مش قبل الاسم الجديد، فرجّعت الإعداد زي ما كان"
    return True, ""


def install_from_file(zip_path):
    """تركيب صوت من ملف zip نزّله المستخدم. بيرجع (الاسم، نص الخطأ)."""
    try:
        name, error = _unpack(zip_path)
    except Exception as exc:
        return None, str(exc)
    return name, error


def save_error(voice_id, text):
    """بيسجّل سبب آخر فشل لكل صوت عشان النافذة تقوله من غير ما يفتح سجل."""
    if not voice_id:
        return
    data = {}
    try:
        with open(ERRORS, encoding="utf-8") as handle:
            data = json.load(handle)
        if not isinstance(data, dict):
            data = {}
    except (OSError, ValueError):
        data = {}
    if text:
        data[voice_id] = {"time": time.strftime("%Y-%m-%d %H:%M"), "text": text}
    else:
        data.pop(voice_id, None)
    try:
        os.makedirs(CONFDIR, exist_ok=True)
        with open(ERRORS, "w", encoding="utf-8") as handle:
            json.dump(data, handle, ensure_ascii=False, indent=1)
    except OSError as exc:
        log("error store failed: %r" % (exc,))


def last_error(voice_id):
    try:
        with open(ERRORS, encoding="utf-8") as handle:
            data = json.load(handle)
        item = data.get(voice_id) or {}
        return item.get("text") or ""
    except (OSError, ValueError):
        return ""


def fetch_and_install(voice, progress=None, byte_progress=None):
    """بينزّل ويسطّب، ويسجّل سبب أي فشل عشان يتقال تاني من غير سجل."""
    name, error = _fetch_and_install(voice, progress, byte_progress)
    save_error(voice.get("id") or "", error)
    return name, error


def _fetch_and_install(voice, progress=None, byte_progress=None):
    """بينزّل صوت واحد بس، بيتحقق من البصمة، بيركّبه، وبيخلّيه نشط. بيرجع (اسم، رسالة خطأ)."""
    os.makedirs(CACHE, exist_ok=True)
    label = voice.get("name_ar") or voice["name"]
    size = int(voice.get("size") or 0)
    # الصوت محتاج مكان للملف اللي بينزل + الفك + الصوت نفسه
    need = size * 3 + 50 * MB
    free = free_bytes(CACHE)
    if size and free < need:
        return None, "المساحة مش كفاية لصوت %s: محتاج %.0f ميجا فاضية، وفيه %.0f ميجا بس." % (
            label, need / MB, free / MB)
    archive = os.path.join(CACHE, "download-%s.zip" % voice["id"])
    if progress:
        progress("بينزّل %s، %s" % (label, size_text(size)))
    error = ""
    attempts = min(10, DOWNLOAD_ATTEMPTS + int(size / (64 * MB)))
    for round_no in (1, 2):
        try:
            download(voice["url"], archive, byte_progress=byte_progress, expected=size, attempts=attempts)
        except Exception as exc:
            log("download failed %s: %r" % (voice["id"], exc))
            try:
                os.unlink(archive)
            except OSError:
                pass
            return None, "التحميل ما كمّلش بعد %d محاولات: %s. جرّب تاني بعد شوية، والتنزيل بيكمّل من اللي نزل." % (attempts, exc)
        digest = base64.b64encode(hashlib.md5(open(archive, "rb").read()).digest()).decode()
        if digest == voice["md5"]:
            error = ""
            break
        log("md5 mismatch %s round %d: %s" % (voice["id"], round_no, digest))
        error = "الملف نزل %.0f ميجا بس البصمة مش مطابقة، يعني التحميل اتلخبط." % (
            os.path.getsize(archive) / MB)
        try:
            os.unlink(archive)
        except OSError:
            pass
        if round_no == 1 and progress:
            progress("الملف مش مطابق، بننزّله تاني من الأول")
    if error:
        return None, error + " جرّب تاني، ولو اتكرر ابعتلي الملف ده: %s" % LOG
    if progress:
        progress("بيفكّ الصوت ويركّبه")
    language_pack = is_language_pack(archive)
    name, error = _unpack(archive)
    if not error and language_pack:
        try:
            os.unlink(archive)
        except OSError:
            pass
        log("installed language pack %s (%s)" % (name, voice["id"]))
        return name, ""
    if error:
        try:
            os.unlink(archive)
        except OSError:
            pass
        return None, error
    language = voice_language(name)
    language_dir = os.path.join(DATADIR, "languages", language)
    if language and not os.path.isdir(language_dir):
        log("missing language data %s for %s" % (language, name))
        shutil.rmtree(os.path.join(VOICES, name), ignore_errors=True)
        try:
            os.unlink(archive)
        except OSError:
            pass
        return None, ("الصوت نزل، بس محتاج ملفات لغة %s ودي مش موجودة في الحزمة، "
                      "فرجّعته. مفيش حاجة اتسطّبت." % language)
    ok = engine_ok(name)
    if not ok:
        if progress:
            progress("الصوت اتسطّب، بنجرّب نشغّله تاني")
        ok = engine_ok(name)
    if not ok:
        log("engine rejected %s: %s" % (name, LAST_ENGINE_ERROR))
        shutil.rmtree(os.path.join(VOICES, name), ignore_errors=True)
        try:
            os.unlink(archive)
        except OSError:
            pass
        detail = LAST_ENGINE_ERROR or "من غير رسالة"
        return None, ("الصوت نزل وفكّ، بس المحرك مطلّعش صوت منه، فرجّعته. "
                      "رسالة المحرك: %s" % detail)
    # صوت إنجليزي ما ياخدش مكان الصوت العربي: ده اللي كان بيخرّس العربي بعد أي تنزيل
    language = voice_language(name).lower()
    if language.startswith("arab"):
        rename_slot(name)
        set_active(name)
    else:
        log("installed non-arabic %s (%s) without touching the arabic slot" % (name, voice["id"]))
    try:
        os.unlink(archive)
    except OSError:
        pass
    log("installed %s (%s) active" % (name, voice["id"]))
    return name, ""
