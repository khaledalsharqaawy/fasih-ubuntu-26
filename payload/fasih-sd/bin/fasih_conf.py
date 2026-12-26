#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""بيبني ملف إعداد خدمة النطق بتاع المستخدم: إعدادات النظام كاملة جوّه الملف نفسه،
من غير الاعتماد على Include (لأن نسخ speech-dispatcher القديمة بتتجاهله)، وبعدها سطور المستخدم،
وبعدها بلوك فصيح.

ليه؟ لما ملف المستخدم موجود، الخدمة عند بعض الناس بتقراه بدل ملف النظام، فكل الموديولات
(base و voxin) بتختفي. الحل إننا ننسخ محتوى النظام بالكامل، ومعاه أي ملفات بيضمها Include،
وبمسارات كاملة لملفات الموديولات.

الاستخدام:
  fasih_conf.py build --system /etc/speech-dispatcher/speechd.conf --user ~/.config/.../speechd.conf \
                      --out /tmp/new.conf --begin "# fasih-sd-begin" --end "# fasih-sd-end" \
                      --add 'AddModule "fasih" "/path/sd_generic" "/path/fasih.conf"'
  fasih_conf.py report --file /etc/speech-dispatcher/speechd.conf

المخرجات: سطر JSON فيه أرقام وإحصاءات، وكود الخروج 3 لو حصلت مشكلة تمنع الكتابة.
"""

import glob
import json
import os
import re
import sys

INCLUDE = re.compile(r'^\s*include\s+"?([^"\s]+)"?\s*$', re.IGNORECASE)
ADD = re.compile(r'^\s*addmodule\s+"([^"]+)"', re.IGNORECASE)
MODULE_CONF = re.compile(r'^\s*addmodule\s+"([^"]*)"\s+"([^"]*)"\s+"([^"]*)"\s*$', re.IGNORECASE)


def expand(path, depth=0, seen=None, stats=None):
    """بيرجع سطور الملف بعد فتح أي Include، وبمسارات كاملة لملفات الموديولات."""
    seen = seen if seen is not None else set()
    stats = stats if stats is not None else {"files": 0, "includes": 0, "modules": 0}
    real = os.path.realpath(path)
    if depth > 8 or real in seen:
        return []
    seen.add(real)
    try:
        with open(path, "r", encoding="utf-8", errors="replace") as handle:
            lines = handle.read().splitlines()
    except OSError as exc:
        stats.setdefault("errors", []).append("%s: %s" % (path, exc))
        return []
    stats["files"] += 1
    base = os.path.dirname(path)
    out = []
    for line in lines:
        match = INCLUDE.match(line)
        if match:
            target = match.group(1)
            if not os.path.isabs(target):
                target = os.path.join(base, target)
            found_list = sorted(glob.glob(target))
            if not found_list and os.path.isdir(target):
                found_list = [target]
            for found in found_list:
                stats["includes"] += 1
                if os.path.isdir(found):
                    # Include لمجلد: بناخد كل ملفاته بالترتيب، وأي Include جواه بيتم فتحه كمان
                    try:
                        inside = sorted(os.listdir(found))
                    except OSError as exc:
                        stats.setdefault("errors", []).append("%s: %s" % (found, exc))
                        continue
                    for name in inside:
                        full = os.path.join(found, name)
                        if os.path.isfile(full):
                            out.extend(expand(full, depth + 1, seen, stats))
                else:
                    out.extend(expand(found, depth + 1, seen, stats))
            continue
        module = MODULE_CONF.match(line)
        if module:
            name, binary, conf = module.groups()
            if conf and not os.path.isabs(conf):
                candidate = os.path.join(base, conf)
                if os.path.isfile(candidate):
                    line = 'AddModule "%s" "%s" "%s"' % (name, binary, candidate)
                else:
                    candidate = os.path.join("/etc/speech-dispatcher", conf)
                    if os.path.isfile(candidate):
                        line = 'AddModule "%s" "%s" "%s"' % (name, binary, candidate)
            stats["modules"] += 1
        out.append(line)
    return out


def strip_block(lines, begin, end, keep_includes=False):
    out = []
    skipping = False
    for line in lines:
        if line.startswith(begin):
            skipping = True
            continue
        if line.startswith(end):
            skipping = False
            continue
        if skipping:
            continue
        if INCLUDE.match(line) and not keep_includes:
            continue          # في وضع build بنستبدل سطر Include بمحتواه
        out.append(line)      # في وضع append سطر Include بتاع المستخدم بيفضل زي ما هو
    return out


def module_names(lines):
    names = []
    for line in lines:
        match = ADD.match(line)
        if match:
            names.append(match.group(1).lower())
    return names


def main(argv):
    if len(argv) < 2:
        print(json.dumps({"error": "مفيش أمر"}, ensure_ascii=False))
        return 2
    command = argv[1]
    options = {}
    extras = []
    index = 2
    while index < len(argv):
        key = argv[index]
        if key.startswith("--") and index + 1 < len(argv):
            if key[2:] == "extra":
                extras.append(argv[index + 1])
            else:
                options[key[2:]] = argv[index + 1]
            index += 2
        else:
            index += 1

    if command == "report":
        path = options.get("file", "/etc/speech-dispatcher/speechd.conf")
        stats = {"files": 0, "includes": 0, "modules": 0}
        lines = expand(path, stats=stats)
        stats["names"] = module_names(lines)
        stats["exists"] = os.path.isfile(path)
        print(json.dumps(stats, ensure_ascii=False))
        return 0

    if command == "append":
        # الطريقة الآمنة: منلمسش ولا سطر في ملف المستخدم. بنشيل بلوك فصيح القديم لو موجود،
        # وبنحط بلوكنا في الآخر. ولو مفيش ملف مستخدم أصلاً، بنعمل ملف فيه بلوكنا بس.
        user = options.get("user", "")
        out_path = options.get("out", "")
        begin = options.get("begin", "# fasih-sd-begin")
        end = options.get("end", "# fasih-sd-end")
        add = options.get("add", "")
        extras = [line for line in extras if line.strip()]
        if not out_path:
            print(json.dumps({"error": "مفيش مسار للمخرجات"}, ensure_ascii=False))
            return 2
        original = []
        existed = bool(user) and os.path.isfile(user)
        if existed:
            try:
                with open(user, "r", encoding="utf-8", errors="replace") as handle:
                    original = handle.read().splitlines()
            except OSError as exc:
                print(json.dumps({"error": "مش قادر أقرا ملف المستخدم: %s" % exc}, ensure_ascii=False))
                return 3
        kept = strip_block(original, begin, end, keep_includes=True)
        before = module_names(original)
        merged = list(kept)
        if merged and merged[-1].strip():
            merged.append("")
        merged.append(begin)
        if add:
            merged.append(add)
        merged.extend(extras)
        merged.append(end)
        after = module_names(merged)
        lost = [name for name in before if name not in after]
        if lost:
            print(json.dumps({"error": "موديولات كانت في ملفك وضاعت: %s" % ", ".join(lost),
                              "lost": lost}, ensure_ascii=False))
            return 3
        try:
            with open(out_path, "w", encoding="utf-8") as handle:
                handle.write("\n".join(merged) + "\n")
        except OSError as exc:
            print(json.dumps({"error": "الكتابة فشلت: %s" % exc}, ensure_ascii=False))
            return 3
        print(json.dumps({"ok": True, "existed": existed, "kept_lines": len(kept),
                          "before": before, "names": after, "lost": []}, ensure_ascii=False))
        return 0

    if command != "build":
        print(json.dumps({"error": "أمر مش معروف"}, ensure_ascii=False))
        return 2

    system = options.get("system", "/etc/speech-dispatcher/speechd.conf")
    user = options.get("user", "")
    out_path = options.get("out", "")
    begin = options.get("begin", "# fasih-sd-begin")
    end = options.get("end", "# fasih-sd-end")
    add = options.get("add", "")
    if not out_path:
        print(json.dumps({"error": "مفيش مسار للمخرجات"}, ensure_ascii=False))
        return 2

    stats = {"files": 0, "includes": 0, "modules": 0}
    system_lines = expand(system, stats=stats)
    system_names = module_names(system_lines)
    if not system_names:
        # شبكة أمان: لو الـInclude مش مقروء أو بيشاور على مكان مش موجود، بندوّر في المجلدات المعتادة
        fallback = []
        for folder in ("/etc/speech-dispatcher/modules.d", "/etc/speech-dispatcher/modules",
                       "/usr/share/speech-dispatcher/modules.d", "/usr/share/speech-dispatcher/modules"):
            if not os.path.isdir(folder):
                continue
            for name in sorted(os.listdir(folder)):
                if not name.endswith(".conf"):
                    continue
                path = os.path.join(folder, name)
                found = expand(path, stats={"files": 0, "includes": 0, "modules": 0})
                names_here = module_names(found)
                if names_here:
                    fallback.append("# من %s" % path)
                    fallback.extend(line for line in found if module_names([line]))
        if module_names(fallback):
            system_lines = fallback
            system_names = module_names(fallback)
            stats["fallback"] = True
    if not os.path.isfile(system):
        print(json.dumps({"error": "مش لاقي إعدادات النظام: %s" % system,
                          "modules": stats["modules"], "names": system_names}, ensure_ascii=False))
        return 3
    if not system_names:
        print(json.dumps({"error": "إعدادات النظام فيها صفر موديولات بعد فتح Include",
                          "modules": 0, "names": [], "files": stats["files"]}, ensure_ascii=False))
        return 3

    user_lines = []
    if user and os.path.isfile(user):
        try:
            with open(user, "r", encoding="utf-8", errors="replace") as handle:
                user_lines = strip_block(handle.read().splitlines(), begin, end)
        except OSError as exc:
            print(json.dumps({"error": "مش قادر أقرا ملف المستخدم: %s" % exc}, ensure_ascii=False))
            return 3

    merged = []
    seen = set()
    merged.append("# إعدادات خدمة النطق منسوخة من %s وقت التسطيب (بدل سطر Include)" % system)
    for line in system_lines:
        names = module_names([line])
        if names:
            if names[0] in seen:
                continue
            seen.add(names[0])
        merged.append(line)
    if user_lines:
        merged.append("# سطور كانت في ملف المستخدم")
        for line in user_lines:
            names = module_names([line])
            if names:
                if names[0] in seen:
                    continue
                seen.add(names[0])
            if not line.strip():
                continue
            merged.append(line)
    if add or extras:
        merged.append(begin)
        if add:
            merged.append(add)
        for line in extras:
            if line.strip():
                merged.append(line)
        merged.append(end)

    final_names = module_names(merged)
    lost = [name for name in system_names if name not in final_names]
    if lost:
        print(json.dumps({"error": "موديولات النظام ضاعت: %s" % ", ".join(lost),
                          "names": final_names, "lost": lost}, ensure_ascii=False))
        return 3

    try:
        with open(out_path, "w", encoding="utf-8") as handle:
            handle.write("\n".join(merged) + "\n")
    except OSError as exc:
        print(json.dumps({"error": "الكتابة فشلت: %s" % exc}, ensure_ascii=False))
        return 3

    print(json.dumps({"ok": True, "files": stats["files"], "includes": stats["includes"],
                      "system_modules": system_names, "names": final_names,
                      "lost": []}, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
