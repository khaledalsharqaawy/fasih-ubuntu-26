#!/bin/bash
# ============================================================================
#  فصيح على أوبنتو ٢٦.٠٤ — حزمة تسطيب واحدة، من غير sudo
#  Fasih 1.1.1 + إصلاح الصوت والتشكيل على بايثون ٣.١٤
#
#  الاستخدام:
#     bash install.sh              تسطيب (أو إصلاح تسطيب موجود)
#     bash install.sh --check      فحص الحالة والصوت من غير أي تغيير
#     bash install.sh --uninstall  إزالة كاملة والرجوع زي الأول
#     bash install.sh --disable-broken-modules  يعطّل سطور موديولات مسجّلة وملفها مش موجود
#     bash install.sh --enable-voxin            يفتح سطر فوكسن جوه بلوك فصيح (مش افتراضي)
#     bash install.sh --help
#
#  بيعمل إيه بالترتيب:
#   ١. يتأكد إن الجهاز جاهز (مش روت، فيه بايثون، فيه speech-dispatcher)
#   ٢. يظبط صلاحيات ~/.config/speech-dispatcher لو كانت مملوكة للروت
#   ٣. يراجع speechd.conf: بلوك فصيح بس. أي موديول تاني بيتقال ومابيتلمسش (بعد نسخة احتياطية)
#   ٤. يثبّت numpy و onnxruntime المناسبين لنسخة بايثون اللي عندك (من غير إنترنت)
#   ٥. ينسخ ملفات فصيح ويسجّلها في خدمة النطق
#   ٦. يمسح كاش التشكيل ويعيد تشغيل خدمة النطق
#   ٧. يتأكد بنفسه إن التشكيل رجع شغال وإن الصوت طالع نضيف (بيقيس الذروة والضغط)
# ============================================================================
set -u

HERE="$(cd "$(dirname "${BASH_SOURCE[0]:-$0}")" && pwd)"
PAYLOAD="$HERE/payload/fasih-sd"
WHEELS="$HERE/wheels"
DEST="$HOME/.local/share/fasih-sd"
CONFD="$HOME/.config/speech-dispatcher"
MODCONF="$CONFD/modules/fasih.conf"
USERCONF="$CONFD/speechd.conf"
CACHE="${XDG_CACHE_HOME:-$HOME/.cache}/fasih-sd"
MYBACKUP="$HOME/.local/share/fasih-2604-backup"
STAMP="$(date +%Y%m%d-%H%M%S)"
LOG="$CACHE/install-2604.log"
OFFLINE=1
DO_CHECK=0
DO_UNINSTALL=0
DISABLE_BROKEN=0
ENABLE_VOXIN=0

# ---------- ألوان ومخرجات
if [ -t 1 ] && [ -z "${NO_COLOR:-}" ]; then
    B=$'\033[1m'; G=$'\033[32m'; Y=$'\033[33m'; R=$'\033[31m'; C=$'\033[36m'; N=$'\033[0m'
else
    B=""; G=""; Y=""; R=""; C=""; N=""
fi
say()  { printf '%s\n' "$*"; printf '%s\n' "$*" >> "$LOG" 2>/dev/null; }
step() { printf '\n%s==> %s%s\n' "$B$C" "$*" "$N"; printf '\n==> %s\n' "$*" >> "$LOG" 2>/dev/null; }
ok()   { printf '   %s✓%s %s\n' "$G" "$N" "$*"; printf '   OK %s\n' "$*" >> "$LOG" 2>/dev/null; }
warn() { printf '   %s!%s %s\n' "$Y" "$N" "$*"; printf '   WARN %s\n' "$*" >> "$LOG" 2>/dev/null; }
bad()  { printf '   %s✗%s %s\n' "$R" "$N" "$*"; printf '   FAIL %s\n' "$*" >> "$LOG" 2>/dev/null; }
die()  { printf '\n%sتوقف: %s%s\n' "$R" "$*" "$N"; printf 'FATAL %s\n' "$*" >> "$LOG" 2>/dev/null; exit 1; }
ask()  { # ask "سؤال" -> 0 لو أيوه
    [ -t 0 ] || return 1
    printf '   %s؟%s %s [y/N] ' "$Y" "$N" "$1"
    read -r a; case "$a" in y|Y|yes|نعم|أيوه|ايوة) return 0;; *) return 1;; esac
}

mkdir -p "$CACHE" 2>/dev/null || true
: > "$LOG" 2>/dev/null || LOG=/dev/null

usage() { sed -n '2,22p' "${BASH_SOURCE[0]:-$0}" | sed 's/^#  \{0,1\}//'; }

for arg in "$@"; do
    case "$arg" in
        --check|--status) DO_CHECK=1 ;;
        --uninstall) DO_UNINSTALL=1 ;;
        --offline) OFFLINE=1 ;;
        --online) OFFLINE=0 ;;
        --disable-broken-modules) DISABLE_BROKEN=1 ;;
        --enable-voxin) ENABLE_VOXIN=1 ;;
        --python=*) FASIH_PYTHON="${arg#--python=}" ;;
        --help|-h) usage; exit 0 ;;
        *) die "أمر مش معروف: $arg (شوف: bash install.sh --help)" ;;
    esac
done
PY="${FASIH_PYTHON:-python3}"
SELFNAME="${FASIH_SELF:-${0##*/}}"

# ---------- ١. الجهاز
preflight() {
    step "١) فحص الجهاز"

    if [ "$(id -u)" = "0" ]; then
        bad "إنت شغّال بـ sudo أو كـ root."
        say "   فصيح لازم يتسطّب بحسابك العادي، لأن إعداداته بتتكتب في بيتك إنت."
        say "   لو سطّبته بـ sudo، ملف ~/.config/speech-dispatcher بيبقى مملوك للروت وما بيتكتبش."
        die "شيل sudo وأعد الأمر: bash $SELFNAME"
    fi

    command -v "$PY" >/dev/null 2>&1 || die "مش لاقي $PY. سطّب بايثون: sudo apt install python3"
    PYVER="$("$PY" -c 'import sys;print("%d.%d"%sys.version_info[:2])' 2>/dev/null)" || die "بايثون مش شغال"
    ABITAG="$("$PY" -c 'import sys;print("cp%d%d"%sys.version_info[:2])' 2>/dev/null)"
    if "$PY" -c 'import sysconfig,sys;sys.exit(0 if sysconfig.get_config_var("Py_GIL_DISABLED") else 1)' 2>/dev/null; then
        ABITAG="${ABITAG}t"
    fi
    ARCH="$(uname -m)"
    ok "بايثون $PYVER ($ABITAG) على $ARCH"

    # خدمة النطق
    SD_GENERIC=""
    for cand in "${FASIH_SD_GENERIC:-}" \
                /usr/lib/speech-dispatcher-modules/sd_generic \
                /usr/libexec/speech-dispatcher-modules/sd_generic \
                /usr/lib/x86_64-linux-gnu/speech-dispatcher-modules/sd_generic \
                /usr/lib64/speech-dispatcher-modules/sd_generic; do
        [ -n "$cand" ] && [ -x "$cand" ] && { SD_GENERIC="$cand"; break; }
    done
    if [ -z "$SD_GENERIC" ]; then
        bad "مفيش speech-dispatcher على الجهاز (sd_generic مش موجود)."
        say "   ده البرنامج اللي فصيح بيركب عليه. سطّبه بالأمر ده وبعدين ارجع للحزمة:"
        say "      sudo apt install speech-dispatcher"
        die "محتاج speech-dispatcher الأول"
    fi
    ok "خدمة النطق موجودة ($SD_GENERIC)"

    if command -v spd-say >/dev/null 2>&1; then
        ok "أداة spd-say موجودة"
    else
        warn "أداة spd-say مش موجودة — الفحص الآلي للصوت هيبقى محدود (فصيح نفسه هيشتغل عادي)"
    fi

    [ -d "$PAYLOAD/bin" ] || die "ملفات الحزمة ناقصة (payload/fasih-sd/bin). نزّل الحزمة تاني."
    ok "ملفات الحزمة كاملة"
}

# ---------- ٢. صلاحيات مجلد الإعدادات
fix_config_perms() {
    step "٢) إعدادات خدمة النطق"

    if [ -d "$CONFD" ] && [ ! -w "$CONFD" ]; then
        bad "$CONFD مش قابل للكتابة بحسابك (غالبًا اتسطّب فصيح قبل كده بـ sudo)."
        say "   المالك الحالي: $(ls -ld "$CONFD" | awk '{print $3":"$4}')، وإنت: $(id -un)"
        say "   الإصلاح أمر واحد بيرجّع المجلد ليك:"
        say "      ${B}sudo chown -R \"\$USER\":\"\$USER\" ~/.config/speech-dispatcher${N}"
        if command -v sudo >/dev/null 2>&1 && ask "أشغّلهالك دلوقتي (هيطلب كلمة سر المدير)؟"; then
            sudo chown -R "$(id -u):$(id -g)" "$CONFD" || die "الصلاحيات ما اتظبطتش"
            [ -w "$CONFD" ] && ok "الصلاحيات اتظبطت" || die "لسه مش قادر أكتب في المجلد"
        else
            say "   شغّل الأمر اللي فوق، وبعدين ارجع شغّل الحزمة تاني. مفيش أي حاجة اتغيّرت."
            exit 3
        fi
    elif [ ! -d "$CONFD" ]; then
        mkdir -p "$CONFD/modules" || die "ما قدرتش أعمل $CONFD"
        ok "عملت $CONFD"
    else
        ok "$CONFD تحت إيدك"
    fi

    if [ -e "$USERCONF" ] && [ ! -w "$USERCONF" ]; then
        bad "$USERCONF مملوك لحساب تاني (غالبًا تسطيب قديم بـ sudo)."
        say "   الإصلاح: sudo chown \"\$USER\" \"$USERCONF\""
        if command -v sudo >/dev/null 2>&1 && ask "أشغّلهالك دلوقتي؟"; then
            sudo chown "$(id -u):$(id -g)" "$USERCONF" || die "ما قدرتش أغيّر المالك"
        else
            exit 3
        fi
    fi

    mkdir -p "$MYBACKUP" 2>/dev/null || true
}

# ---------- ٣. مراجعة إعداد خدمة النطق
module_dir_of() { dirname "$SD_GENERIC"; }

module_exists() { # module_exists <اسم أو مسار الموديول>
    local m="$1" d
    [ -n "$m" ] || return 0
    case "$m" in
        /*) [ -e "$m" ] && return 0; return 1 ;;
    esac
    for d in "$(module_dir_of)" /usr/lib/speech-dispatcher-modules \
             /usr/libexec/speech-dispatcher-modules \
             /usr/lib/x86_64-linux-gnu/speech-dispatcher-modules \
             /usr/lib/aarch64-linux-gnu/speech-dispatcher-modules \
             /usr/lib64/speech-dispatcher-modules; do
        [ -e "$d/$m" ] && return 0
    done
    # ممكن الموديول متسطّب باسم تاني أو في مسار مختلف: بنبص على إعداداته في /etc كمان
    for d in /etc/speech-dispatcher/modules /etc/speech-dispatcher/modules.d; do
        [ -e "$d/$m.conf" ] && return 0
    done
    command -v "$m" >/dev/null 2>&1 && return 0
    return 1
}

# سطور AddModule في ملف: الاسم <TAB> الموديول <TAB> رقم السطر
addmodule_lines() {
    awk '
        /^[[:space:]]*[Aa][Dd][Dd][Mm][Oo][Dd][Uu][Ll][Ee][[:space:]]*"/ {
            n = split($0, parts, "\"")
            if (n >= 2) {
                name = parts[2]
                mod = (n >= 4 ? parts[4] : "")
                printf "%s\t%s\t%d\n", name, mod, NR
            }
        }' "$1"
}

# بيشيل سطور فصيح اللي برّه البلوك بتاعنا وبس. مابيلمسش أي سطر تاني خالص.
strip_foreign_fasih() {
    awk '
        index($0, "# fasih-sd-begin") == 1 { inblock = 1; print; next }
        index($0, "# fasih-sd-end") == 1   { inblock = 0; print; next }
        inblock != 1 && /^[[:space:]]*[Aa][Dd][Dd][Mm][Oo][Dd][Uu][Ll][Ee][[:space:]]*"/ {
            l = $0
            sub(/^[[:space:]]*[Aa][Dd][Dd][Mm][Oo][Dd][Uu][Ll][Ee][[:space:]]*"/, "", l)
            sub(/".*/, "", l)
            if (tolower(l) == "fasih") next
        }
        { print }' "$1" > "$2"
}

# فوكسن: بنقول بس. مابنفتحش سطر محرك تاني من عندنا.
voxin_notice() {
    [ "${ENABLE_VOXIN:-0}" = "1" ] && return 0
    local vxbin="" d
    for d in "$(module_dir_of)" /usr/lib/speech-dispatcher-modules \
             /usr/libexec/speech-dispatcher-modules \
             /usr/lib/x86_64-linux-gnu/speech-dispatcher-modules \
             /usr/lib/aarch64-linux-gnu/speech-dispatcher-modules \
             /usr/lib64/speech-dispatcher-modules; do
        [ -e "$d/sd_voxin" ] && { vxbin="$d/sd_voxin"; break; }
    done
    [ -n "$vxbin" ] || return 0
    if [ -f "$USERCONF" ] && grep -qi '^[[:space:]]*AddModule[[:space:]]*"voxin"' "$USERCONF"; then
        return 0
    fi
    warn "فوكسن متسطّب عندك ($vxbin) وسطره مقفول في ملفك — مش هفتحه من عندي، سطرك بيفضل زي ما هو"
    say "   لو عايز فوكسن يظهر في القايمة: أعد الأمر بـ ${B}--enable-voxin${N}"
}

clean_config() {
    step "٣) مراجعة إعداد خدمة النطق"
    voxin_notice
    [ -f "$USERCONF" ] || { ok "مفيش ملف مستخدم لسه — هيتعمل جديد"; return 0; }

    local bak="$MYBACKUP/speechd.conf.$STAMP"
    cp -p "$USERCONF" "$bak" || die "ما قدرتش أعمل نسخة احتياطية"
    ok "نسخة احتياطية: $bak"

    # ٣.١ فصيح: ده المحرك الوحيد اللي من حقنا نلمسه. التسطيب بيكتب بلوك واحد
    #     معلّم (# fasih-sd-begin .. # fasih-sd-end)، وأي سطر فصيح برّه البلوك
    #     بيتشال — وإلا يبقى فيه سطرين فصيح والخدمة بتتلخبط.
    local fasih_outside tmp
    fasih_outside="$(awk '
        index($0, "# fasih-sd-begin") == 1 { inblock = 1; next }
        index($0, "# fasih-sd-end") == 1   { inblock = 0; next }
        inblock != 1 && /^[[:space:]]*[Aa][Dd][Dd][Mm][Oo][Dd][Uu][Ll][Ee][[:space:]]*"/ {
            l = $0
            sub(/^[[:space:]]*[Aa][Dd][Dd][Mm][Oo][Dd][Uu][Ll][Ee][[:space:]]*"/, "", l)
            sub(/".*/, "", l)
            if (tolower(l) == "fasih") c++
        }
        END { print c + 0 }' "$USERCONF")"
    if [ "${fasih_outside:-0}" -gt 0 ]; then
        tmp="$USERCONF.fasih2604"
        strip_foreign_fasih "$USERCONF" "$tmp" || die "تعديل الملف فشل"
        if cmp -s "$tmp" "$USERCONF"; then
            rm -f "$tmp"
            ok "مفيش سطور فصيح برّه البلوك"
        else
            mv "$tmp" "$USERCONF" || die "استبدال الملف فشل"
            ok "شلت $fasih_outside سطر فصيح قديم كان برّه البلوك (النسخة القديمة في $bak)"
        fi
    else
        ok "مفيش سطور فصيح قديمة برّه البلوك"
    fi

    # ٣.٢ موديولات تانية: بنعدّها وبنقول، ومابنلمسهاش. لا بنشيل تكرار ولا بنعلّق سطر.
    local others_dup
    others_dup="$(addmodule_lines "$USERCONF" | awk -F'\t' '
        tolower($1) != "fasih" { c[tolower($1)]++ }
        END { for (n in c) if (c[n] > 1) printf "%s (×%d) ", n, c[n] }')"
    if [ -n "$others_dup" ]; then
        warn "فيه موديولات مكررة في ملفك: $others_dup— سايبها زي ما هي (مش بتاعتنا)"
    fi

    # ٣.٣ موديولات مسجّلة وملفها مش موجود
    local dangling=() name mod lineno
    while IFS=$'\t' read -r name mod lineno; do
        [ -n "${name:-}" ] || continue
        [ "$(printf '%s' "$name" | tr 'A-Z' 'a-z')" = "fasih" ] && continue
        [ -n "${mod:-}" ] || continue
        module_exists "$mod" && continue
        dangling+=("$name|$mod|$lineno")
    done <<< "$(addmodule_lines "$USERCONF")"

    if [ "${#dangling[@]}" -eq 0 ]; then
        ok "كل الموديولات التانية المسجّلة ملفها موجود"
        return 0
    fi

    if [ "${DISABLE_BROKEN:-0}" != "1" ]; then
        local item
        for item in "${dangling[@]}"; do
            IFS='|' read -r name mod lineno <<< "$item"
            warn "الموديول \"$name\" مسجّل في ملفك بس ملفه مش موجود ($mod) — سطر $lineno. سايبه زي ما هو"
        done
        say "   الحزمة مابتعطّلش سطر محرك تاني من نفسها: مسار الموديول عندك ممكن يكون مختلف."
        say "   لو عايزها تعطّل السطور دي، أعد الأمر بـ ${B}--disable-broken-modules${N}"
        say "   (بتاخد نسخة احتياطية الأول، وكل سطر بيتعطّل بيتعلّم بتعليق واضح)."
        return 0
    fi

    # ٣.٤ تعطيل صريح بـ --disable-broken-modules: بيتعلّم وبيتحفظ في النسخة الاحتياطية
    tmp="$USERCONF.fasih2604"
    cp -p "$USERCONF" "$tmp" || die "ما قدرتش أجهّز نسخة للتعديل"
    local esc n_disabled=0 item2
    for item2 in "${dangling[@]}"; do
        IFS='|' read -r name mod lineno <<< "$item2"
        esc="$(printf '%s' "$name" | sed 's/[][\\.*^$/&]/\\&/g')"
        sed -i "s|^\([[:space:]]*AddModule[[:space:]]*\"$esc\".*\)|# fasih-2604: معطّل — الموديول \"$name\" مش موجود ($mod) — \1|" "$tmp"
        n_disabled=$((n_disabled + 1))
    done
    mv "$tmp" "$USERCONF" || die "استبدال الملف فشل"
    ok "اتعطّل $n_disabled سطر، وكل واحد معلّم بـ «# fasih-2604: معطّل» (النسخة الأصلية في $bak)"
}

# ---------- ٤. numpy و onnxruntime
install_pylibs() {
    step "٤) مكتبات بايثون اللي خادم التشكيل محتاجها"
    local py="$DEST/py/pylibs"
    mkdir -p "$DEST/py" || die "ما قدرتش أعمل $DEST/py"

    local w_np="" w_ort=""
    if [ "$ARCH" = "x86_64" ]; then
        for f in "$WHEELS"/numpy-*-"$ABITAG"-"$ABITAG"-manylinux*x86_64.whl; do
            [ -f "$f" ] && { w_np="$f"; break; }
        done
        for f in "$WHEELS"/onnxruntime-*-"$ABITAG"-"$ABITAG"-manylinux*x86_64.whl; do
            [ -f "$f" ] && { w_ort="$f"; break; }
        done
    fi

    if [ -n "$w_np" ] && [ -n "$w_ort" ]; then
        ok "النسخ الجاهزة لبايثون $PYVER موجودة جوه الحزمة (من غير إنترنت)"
        rm -rf "$py"
        mkdir -p "$py"
        unpack_wheel "$w_np" "$py" || die "فك numpy فشل"
        unpack_wheel "$w_ort" "$py" || die "فك onnxruntime فشل"
        if verify_pylibs "$py"; then
            ok "numpy و onnxruntime اتثبّتوا وبيتحمّلوا على بايثون $PYVER"
            return 0
        fi
        bad "المكتبات اتفكّت بس ما اتحمّلتش على بايثون $PYVER"
        rm -rf "$py"
    else
        warn "مفيش نسخة جاهزة لبايثون $PYVER ($ABITAG/$ARCH) جوه الحزمة"
    fi

    # مسار الإنترنت
    if [ "$OFFLINE" = "1" ]; then
        warn "بجرّب الإنترنت كخطة بديلة"
    fi
    if "$PY" -m pip --version >/dev/null 2>&1; then
        say "   بسطّب numpy و onnxruntime من الإنترنت..."
        if "$PY" -m pip install --quiet --upgrade --target "$py" --break-system-packages numpy onnxruntime >>"$LOG" 2>&1 \
           && verify_pylibs "$py"; then
            ok "اتسطّبوا من الإنترنت"
            return 0
        fi
        warn "التسطيب من الإنترنت فشل"
    else
        warn "pip مش متسطّب، فمفيش طريقة أسطّب بيها المكتبات"
    fi
    rm -rf "$py"
    bad "خادم التشكيل مش هشتغل على بايثون $PYVER: محتاج numpy و onnxruntime مبنيين لـ$ABITAG."
    say "   فصيح هينطق عادي بس من غير حركات (زي المشكلة الأصلية)."
    say "   الحل: وصّل الإنترنت وشغّل الحزمة تاني، أو نزّل النسخ من pypi.org:"
    say "      $PY -m pip install --target \"$DEST/py/pylibs\" --break-system-packages numpy onnxruntime"
    return 1
}

unpack_wheel() {
    "$PY" - "$1" "$2" <<'PYEOF'
import sys, os, zipfile, shutil
whl, dest = sys.argv[1], sys.argv[2]
os.makedirs(dest, exist_ok=True)
with zipfile.ZipFile(whl) as z:
    z.extractall(dest)
for name in os.listdir(dest):
    if name.endswith(".data"):
        base = os.path.join(dest, name)
        for sub in ("purelib", "platlib"):
            src = os.path.join(base, sub)
            if os.path.isdir(src):
                for item in os.listdir(src):
                    shutil.move(os.path.join(src, item), os.path.join(dest, item))
        shutil.rmtree(base, ignore_errors=True)
PYEOF
}

verify_pylibs() {
    "$PY" - "$1" <<'PYEOF' 2>>"$LOG"
import sys
sys.path.insert(0, sys.argv[1])
import numpy, onnxruntime
print("numpy %s / onnxruntime %s" % (numpy.__version__, onnxruntime.__version__))
PYEOF
}

# ---------- ٥. تسطيب فصيح نفسه
install_fasih() {
    step "٥) تسطيب فصيح وتسجيله في خدمة النطق"

    local fresh=1
    [ -d "$DEST/bin" ] && fresh=0

    # نحافظ على اختيارات المستخدم (الصوت النشط وإعداداته) قبل ما ننسخ
    local keepdir=""
    if [ "$fresh" = "0" ] && [ -d "$DEST/config" ]; then
        keepdir="$(mktemp -d)"
        for f in voice-ar voice-en punctuation settings.json resident; do
            [ -f "$DEST/config/$f" ] && cp -p "$DEST/config/$f" "$keepdir/" 2>/dev/null
        done
    fi

    if [ "$fresh" = "0" ]; then
        say "   فيه تسطيب قديم في $DEST — هحدّثه وأصلّحه"
    else
        say "   تسطيب جديد في $DEST"
    fi

    local vx=""
    [ "$ENABLE_VOXIN" = "1" ] && vx="--enable-voxin"
    ( cd "$PAYLOAD" && FASIH_SD_GENERIC="$SD_GENERIC" FASIH_SD_VOXIN="${FASIH_SD_VOXIN:-}" \
        bash "$PAYLOAD/install.sh" $vx ) >>"$LOG" 2>&1
    local rc=$?
    if [ $rc -ne 0 ]; then
        bad "تسطيب فصيح فشل (كود $rc). آخر السطور من السجل:"
        tail -12 "$LOG" | sed 's/^/      /'
        die "شوف السجل كامل: $LOG"
    fi
    ok "ملفات فصيح اتنقلت واتسجلت"

    # نرجّع اختيارات المستخدم
    if [ -n "$keepdir" ]; then
        for f in voice-ar voice-en punctuation settings.json resident; do
            [ -f "$keepdir/$f" ] && cp -p "$keepdir/$f" "$DEST/config/$f" 2>/dev/null
        done
        rm -rf "$keepdir"
        ok "اختياراتك القديمة (الصوت النشط والإعدادات) رجعت زي ما هي"
    fi

    # اتأكد إن سطر فصيح موجود مرة واحدة بس
    local n
    n="$(grep -ci '^[[:space:]]*AddModule[[:space:]]*"fasih"' "$USERCONF" 2>/dev/null || echo 0)"
    [ "$n" = "1" ] && ok "سطر فصيح في speechd.conf: مرة واحدة" || warn "سطور فصيح في speechd.conf: $n (المفروض 1)"

    # اتأكد إن الإصلاح الصوتي اللي في الحزمة هو اللي اتسطّب
    if grep -q 'min(2.0, 10 \*\* (value / 100.0))' "$DEST/bin/fasih_synth.py" 2>/dev/null; then
        ok "إصلاح سقف الصوت (+6 ديسيبل) موجود"
    else
        warn "إصلاح سقف الصوت مش موجود في الملفات المسطّبة — الحزمة ممكن تكون قديمة"
    fi
}

# ---------- ٦. كاش وإعادة تشغيل
restart_service() {
    step "٦) كاش التشكيل وإعادة تشغيل خدمة النطق"
    rm -f "$CACHE/diac-off" 2>/dev/null && ok "كاش التشكيل اتمسح (diac-off)"
    pkill -f 'fasih_diacd.py' >/dev/null 2>&1 && ok "خادم التشكيل القديم اتقفل"
    rm -f "${XDG_RUNTIME_DIR:-/tmp}"/fasih-sd/diac-*.sock 2>/dev/null
    pkill -f 'fasih_srv.py' >/dev/null 2>&1

    if systemctl --user restart speech-dispatcher.service >/dev/null 2>&1; then
        sleep 2
        ok "خدمة النطق اتعادت (systemctl)"
    elif command -v pkill >/dev/null 2>&1; then
        pkill -f speech-dispatcher >/dev/null 2>&1
        sleep 2
        warn "systemctl مش متاح — قفلت العملية القديمة، والخدمة هتقوم لوحدها مع أول كلام"
    else
        warn "ما قدرتش أعيد خدمة النطق — اعمل خروج ودخول للحساب"
    fi
}

# ---------- ٧. الفحص
check_all() {
    local fail=0
    step "٧) الفحص النهائي"

    # ٧.١ التشكيل
    local diac
    diac="$(timeout 180 "$PY" "$DEST/bin/fasih_diacd.py" --selftest 2>&1 | head -1)"
    case "$diac" in
        OK*) ok "التشكيل شغال: ${diac:0:60}" ;;
        *)   bad "التشكيل مش شغال: ${diac:0:120}"; fail=1 ;;
    esac

    # ٧.٢ التوليد
    local wav="$CACHE/selftest-2604.wav"
    rm -f "$wav"
    if FASIH_SD_STDOUT=1 timeout 180 "$PY" "$DEST/bin/fasih_synth.py" \
        "السلام عليكم ورحمة الله وبركاته" --volume 100 > "$wav" 2>>"$LOG" && [ -s "$wav" ]; then
        ok "الصوت اتولّد ($(stat -c%s "$wav") بايت)"
    else
        bad "التوليد فشل — شوف $CACHE/synth.log"; fail=1
    fi

    # ٧.٣ جودة الصوت: الذروة والضغط
    if [ -s "$wav" ]; then
        local m
        m="$("$PY" - "$wav" <<'PYEOF'
import sys, wave, array, math
try:
    w = wave.open(sys.argv[1], "rb")
except Exception as exc:
    print("ERR %s" % exc); raise SystemExit(0)
n = w.getnframes(); a = array.array("h"); a.frombytes(w.readframes(n))
if not n:
    print("ERR فاضي"); raise SystemExit(0)
peak = max(max(a), -min(a)); rms = math.sqrt(sum(float(x) * x for x in a) / len(a))
pk = 20 * math.log10(max(peak, 1) / 32768.0)
rm = 20 * math.log10(max(rms, 1e-9) / 32768.0)
clip = sum(1 for x in a if abs(x) >= 32767)
print("DATA %.2f %.2f %.2f %d %.2f" % (pk, rm, pk - rm, clip, n / w.getframerate()))
PYEOF
)"
        if [ "${m%% *}" = "DATA" ]; then
            set -- $m
            local pk="$2" rm="$3" crest="$4" clip="$5" dur="$6"
            say "   ذروة ${pk} dBFS · متوسط ${rm} dBFS · الفرق (crest) ${crest} dB · عيّنات مقصوصة ${clip} · مدة ${dur} ثانية"
            awk -v c="$crest" 'BEGIN{exit !(c+0 < 8)}' && { bad "الصوت مضغوط (crest أقل من 8 dB) — متوقع 10-13"; fail=1; } || ok "الصوت مش مضغوط (crest طبيعي)"
            awk -v p="$pk" 'BEGIN{exit !(p+0 > -0.1)}' && { bad "الذروة عند الحد الأقصى — ممكن يحصل قص"; fail=1; } || ok "الذروة تحت الحد (مفيش clipping)"
            [ "$clip" = "0" ] && ok "مفيش أي عيّنة مقصوصة" || { bad "فيه $clip عيّنة مقصوصة"; fail=1; }
        else
            warn "ما قدرتش أقيس الصوت: $m"
        fi
    fi

    # ٧.٤ الموديول ظاهر للخدمة
    if command -v spd-say >/dev/null 2>&1; then
        local mods
        mods="$(timeout 15 spd-say -O 2>/dev/null | tr '\n' ' ')"
        case "$mods" in
            *fasih*) ok "فصيح ظاهر في قايمة المحركات" ;;
            *) warn "فصيح لسه مش ظاهر في قايمة الخدمة. اعمل خروج ودخول، وبعدين: spd-say -O" ;;
        esac
    fi

    return $fail
}

# ---------- الأوضاع
do_check() {
    step "فحص الحالة"
    say "   المجلد: $DEST $([ -d "$DEST" ] && echo '(موجود)' || echo '(مش موجود)')"
    say "   إعداد الموديول: $MODCONF $([ -f "$MODCONF" ] && echo '(موجود)' || echo '(مش موجود)')"
    say "   سطور فصيح في speechd.conf: $(grep -ci '^[[:space:]]*AddModule[[:space:]]*"fasih"' "$USERCONF" 2>/dev/null || echo 0)"
    say "   مكتبات بايثون: $([ -d "$DEST/py/pylibs/numpy" ] && echo 'موجودة' || echo 'ناقصة')"
    if [ -x "$DEST/bin/fasih_diacd.py" ] || [ -f "$DEST/bin/fasih_diacd.py" ]; then
        check_all
        exit $?
    fi
    exit 1
}

do_uninstall() {
    step "إزالة فصيح"
    if [ -f "$PAYLOAD/install.sh" ] && [ -d "$DEST" ]; then
        ( cd "$PAYLOAD" && bash "$PAYLOAD/install.sh" --uninstall )
        rc=$?
        pkill -f 'fasih_diacd.py' >/dev/null 2>&1
        rm -rf "$CACHE"
        LOG=/dev/null
        systemctl --user restart speech-dispatcher.service >/dev/null 2>&1
        say "خلصت."
        if [ -d "$MYBACKUP" ]; then
            say "نسخة إعداداتك القديمة سايبها في: $MYBACKUP (امسحها لو مش محتاجها)."
        fi
        exit $rc
    fi
    die "مفيش تسطيب فصيح في $DEST"
}

printf '%s\n' "${B}فصيح على أوبنتو ٢٦.٠٤ — حزمة واحدة${N}"
printf '%s\n' "السجل: $LOG"

[ "$DO_CHECK" = "1" ] && do_check
[ "$DO_UNINSTALL" = "1" ] && do_uninstall

preflight
fix_config_perms
clean_config

PILIBS_OK=1
install_pylibs || PILIBS_OK=0

install_fasih
restart_service

check_all
CHECK_RC=$?

say ""
if [ "$CHECK_RC" = "0" ] && [ "$PILIBS_OK" = "1" ]; then
    printf '%s\n' "${G}${B}تمام، فصيح اتسطّب وشغال.${N}"
    say ""
    say "الخطوة الأخيرة في أوركا: الإعدادات ← Voice ← Speech synthesizer ← fasih."
    say "ولو أوركا شغالة، اقفلها وافتحها تاني عشان تشوف فصيح في القايمة."
    say ""
    say "أي وقت تحب تطمن: bash $SELFNAME --check"
    say "للإزالة:            bash $SELFNAME --uninstall"
    exit 0
elif [ "$PILIBS_OK" = "0" ]; then
    printf '%s\n' "${Y}${B}فصيح اتسطّب، بس التشكيل (الحركات) لسه مش شغال.${N}"
    say "الصوت هينطق، بس من غير حركات. الحل في الخطوة ٤ فوق (محتاج إنترنت مرة واحدة)."
    exit 2
else
    printf '%s\n' "${R}${B}فيه حاجة في الفحص محتاجة نظرة.${N}"
    say "التفاصيل فوق، والسجل الكامل: $LOG"
    exit 1
fi
