#!/bin/bash
# تسطيب موديول فصيح في خدمة النطق للمستخدم الحالي، من غير صلاحيات مدير.
#
#   bash install.sh            التسطيب
#   bash install.sh --uninstall الإزالة والرجوع بايت-بايت
#   bash install.sh --status    الحالة
#   bash install.sh --repair    يصلّح ملف الإعداد ويشيل أي Include مكرر
#
# بيتكتب كمان ملف خدمة مستخدم اسمها fasih-resident، بس الخدمة بتفضل مقفولة:
# التسطيب مابيشغّلهاش ولا بيفعّلها. تشغيلها تجربة يدوية، وأوامرها بتظهر في
# آخر التسطيب. من غيرها فصيح شغال عادي على الطريق المباشر.
#
# اللي بيعمله: بينسخ الملفات في ~/.local/share/fasih-sd، بيكتب ملف إعداد
# الموديول في ~/.config/speech-dispatcher/modules/fasih.conf، وبيحط بلوك
# واحد معلّم في ~/.config/speech-dispatcher/speechd.conf فيه Include لملف
# النظام وسطر AddModule. قبل أي كتابة بيعمل نسخة من ملف المستخدم زي ما هو،
# وبيتحقق منها بالهاش عند الإزالة.
set -u

HERE="$(cd "$(dirname "$0")" && pwd)"
DEST="$HOME/.local/share/fasih-sd"
CONFD="$HOME/.config/speech-dispatcher"
MODCONF="$CONFD/modules/fasih.conf"
USERCONF="$CONFD/speechd.conf"
SYS="/etc/speech-dispatcher/speechd.conf"
# لو الإعداد في مكان تاني على توزيعة مختلفة
if [ ! -f "$SYS" ]; then
    for candidate in /etc/speech-dispatcher/speechd.conf /etc/speech-dispatcher.conf \
                     /usr/local/etc/speech-dispatcher/speechd.conf /etc/opt/speech-dispatcher/speechd.conf; do
        if [ -f "$candidate" ]; then SYS="$candidate"; break; fi
    done
fi
SDGENERIC="${FASIH_SD_GENERIC:-/usr/lib/speech-dispatcher-modules/sd_generic}"
BACKUP="$HOME/.local/share/fasih-sd-backup"
APPS="$HOME/.local/share/applications"
DESKTOP="$APPS/fasih-voices.desktop"
BEGIN="# fasih-sd-begin"
END="# fasih-sd-end"

say() { echo "$*"; }
fail() { echo "خطأ: $*" >&2; exit 1; }

hash_of() { [ -f "$1" ] && sha256sum "$1" | cut -d' ' -f1 || echo "absent"; }

SYSDIR="$(dirname "$SYS")/modules"

inline_system() {
    # بيطبع محتوى إعدادات النظام جاهز للنسخ جوّه ملف المستخدم: من غير Include،
    # وبمسارات كاملة لملفات الموديولات، وبترتيب ثابت.
    [ -f "$SYS" ] || return 1
    while IFS= read -r line; do
        case "$line" in
            ""|\#*) continue ;;
        esac
        if printf '%s' "$line" | grep -qi '^[[:space:]]*Include'; then
            continue
        fi
        if printf '%s' "$line" | grep -qi '^[[:space:]]*AddModule'; then
            conf="$(printf '%s' "$line" | sed -n 's/.*"\([^"]*\)"[[:space:]]*$/\1/p')"
            case "$conf" in
                ""|/*) : ;;
                *) [ -f "$SYSDIR/$conf" ] && line="$(printf '%s' "$line" | sed "s|\"$conf\"[[:space:]]*$|\"$SYSDIR/$conf\"|")" ;;
            esac
        fi
        printf '%s\n' "$line"
    done < "$SYS"
}

strip_ours() {
    # بيطبع ملف المستخدم من غير بلوك فصيح ومن غير سطور Include
    awk -v b="$BEGIN" -v e="$END" '
        index($0,b)==1 {skip=1}
        skip!=1 {print}
        index($0,e)==1 {skip=0}
    ' "$1" | grep -vi '^[[:space:]]*Include' || true
}

dedupe_modules() {
    # بيمنع تكرار نفس الموديول بالاسم، أول واحد بيفوز
    awk '
        /^[[:space:]]*AddModule/ {
            name=$0
            sub(/^[[:space:]]*AddModule[[:space:]]*"/, "", name)
            sub(/".*/, "", name)
            if (name in seen) next
            seen[name]=1
        }
        { print }
    '
}

# فوكسن: ممكن يكون متسطّب على الجهاز وسطره مقفول في الإعدادات، فالقايمة تطلعه ناقص.
# بنكشفه وبنفتحه في بلوكنا بدل ما نسيب المستخدم يدوّر بنفسه.
VOXIN_BIN=""
for vp in ${FASIH_SD_VOXIN:-} /usr/lib/speech-dispatcher-modules/sd_voxin \
          /usr/lib64/speech-dispatcher-modules/sd_voxin \
          /usr/lib/x86_64-linux-gnu/speech-dispatcher-modules/sd_voxin; do
    if [ -e "$vp" ]; then VOXIN_BIN="$vp"; break; fi
done
VOXIN_ON=0
voxin_on_in() { [ -f "$1" ] && grep -qi '^[[:space:]]*AddModule[[:space:]]*"voxin"' "$1"; }
# espeak-ng: لازم يكون موجود عشان يظهر في قايمة المحركات جنب فصيح
ESPEAK_BIN=""
for ep in /usr/lib/speech-dispatcher-modules/sd_espeak-ng /usr/lib64/speech-dispatcher-modules/sd_espeak-ng \
          /usr/lib/x86_64-linux-gnu/speech-dispatcher-modules/sd_espeak-ng \
          /usr/lib/speech-dispatcher-modules/sd_espeak; do
    if [ -e "$ep" ]; then ESPEAK_BIN="$ep"; break; fi
done

ensure_espeak() {
    # لو espeak-ng ناقص بنحاول نسطّبه، ولو مقدرناش بنقول الأمر بالظبط. التسطيب مابيفشلش بسببه.
    if [ -n "$ESPEAK_BIN" ]; then
        say "   espeak-ng: موجود ($ESPEAK_BIN)"
        return 0
    fi
    say "   espeak-ng: مش موجود على الجهاز. مش هسطّبه من هنا: تسطيب حزمة على النظام بيحتاج صلاحيات مدير، ومش من شغل الحزمة."
    # مفيش أي تسطيب على النظام افتراضيًا. الأمر الصريح: FASIH_APT_ESPEAK=1
    if [ "${FASIH_APT_ESPEAK:-0}" = "1" ] && command -v apt-get >/dev/null 2>&1; then
        if sudo -n true 2>/dev/null; then
            sudo -n apt-get install -y espeak-ng >/dev/null 2>&1
        fi
    fi
    for ep in /usr/lib/speech-dispatcher-modules/sd_espeak-ng /usr/lib64/speech-dispatcher-modules/sd_espeak-ng \
              /usr/lib/x86_64-linux-gnu/speech-dispatcher-modules/sd_espeak-ng; do
        if [ -e "$ep" ]; then ESPEAK_BIN="$ep"; break; fi
    done
    if [ -n "$ESPEAK_BIN" ]; then
        say "   espeak-ng: اتسطّب ($ESPEAK_BIN)"
    else
        say "   espeak-ng: مش متسطّب. شغّل الأمر ده لو عايزه في القايمة:"
        say "      sudo apt install espeak-ng"
        say "   وبعدها: bash install.sh --repair"
        say "   التسطيب كمّل عادي، وفصيح مش محتاج espeak عشان يشتغل."
    fi
    return 0
}

ENABLE_VOXIN=0
for a in "$@"; do
    case "$a" in
        --enable-voxin) ENABLE_VOXIN=1 ;;
    esac
done
[ "$ENABLE_VOXIN" = "1" ] && export FASIH_ENABLE_VOXIN=1

VOXIN_WAS_ON=0
if voxin_on_in "$USERCONF" || voxin_on_in "$SYS"; then VOXIN_WAS_ON=1; fi
# فصيح مابيفتحش سطر محرك تاني من نفسه. فتح سطر فوكسن جوه بلوك فصيح بيحصل
# بأمر صريح بس: --enable-voxin (أو FASIH_ENABLE_VOXIN=1).
if [ -n "$VOXIN_BIN" ] && [ "$VOXIN_WAS_ON" = "0" ]; then
    if [ "${FASIH_ENABLE_VOXIN:-0}" = "1" ]; then
        VOXIN_ON=1
    else
        say "   فوكسن: الموديول موجود على الجهاز ($VOXIN_BIN) وسطره مقفول في إعداداتك."
        say "   مش هفتحه من عندي، سطرك بيفضل زي ما هو بالحرف."
        say "   لو عايز فوكسن يظهر في القايمة: bash install.sh --enable-voxin"
    fi
fi

write_user_conf() {
    # منلمسش ملف المستخدم: بنشيل بلوك فصيح القديم بس، وبنضيف بلوكنا في الآخر.
    # كل سطر تاني بيفضل زي ما هو، ولو الملف مش موجود بنعمله.
    local src="$1" out="$2"
    local result
    local args
    args=(append --user "$src" --out "$out"
          --begin "$BEGIN" --end "$END"
          --add "AddModule \"fasih\" \"$SDGENERIC\" \"$MODCONF\""
          --extra "LanguageDefaultModule \"ar\" \"fasih\"")
    if [ "$VOXIN_ON" = "1" ]; then
        args+=(--extra "AddModule \"voxin\" \"sd_voxin\" \"voxin.conf\"")
    fi
    result="$(python3 "$HERE/bin/fasih_conf.py" "${args[@]}" 2>&1)"
    say "   بناء الملف: $result"
    printf '%s' "$result" | grep -q '"ok": *true' || return 1
    return 0
}

do_status() {
    say "المجلد: $DEST $([ -d "$DEST" ] && echo '(موجود)' || echo '(مش موجود)')"
    say "إعداد الموديول: $MODCONF $([ -f "$MODCONF" ] && echo '(موجود)' || echo '(مش موجود)')"
    if grep -q "$BEGIN" "$USERCONF" 2>/dev/null; then
        say "البلوك في ملف المستخدم: موجود"
    else
        say "البلوك في ملف المستخدم: مش موجود"
    fi
    say "sd_generic: $SDGENERIC $([ -x "$SDGENERIC" ] && echo '(موجود)' || echo '(مش موجود)')"
    say "الموديولات اللي الخدمة الشغالة بتعلنها: $(timeout 10 spd-say -O 2>/dev/null | tr '\n' ' ')"
    if timeout 10 spd-say -O 2>/dev/null | grep -qw fasih; then
        say "fasih: ظاهر في القايمة"
    else
        say "fasih: مش ظاهر. غالباً الخدمة القديمة لسه شغالة. جرّب: systemctl --user restart speech-dispatcher.service"
    fi
    if [ -d "$DEST/py" ]; then
        DIAC="$(timeout 120 python3 "$DEST/bin/fasih_diacd.py" --selftest 2>&1 | head -1)"
        case "$DIAC" in
            OK*)          say "التشكيل: شغال ($DIAC)" ;;
            UNAVAILABLE*) say "التشكيل: مش متاح على نسخة البايثون اللي عندك ($(python3 -V 2>&1)). الصوت هيشتغل من غير حركات." ;;
            *)            say "التشكيل: مش شغال ($DIAC)" ;;
        esac
    else
        say "التشكيل: ملفات التشكيل مش موجودة"
    fi
    say "خادم التشكيل الشغال: $(pgrep -af 'fasih_diacd.py' | head -1)"
    say "عملية الخدمة: $(pgrep -a speech-dispatcher | head -1)"
    exit 0
}

do_diagnose() {
    say "١) ملف إعداد النظام: $SYS"
    if [ -f "$SYS" ]; then
        say "   موجود، وفيه $(grep -ci '^[[:space:]]*AddModule' "$SYS") موديول، و$(grep -ci '^[[:space:]]*Include' "$SYS") سطر Include"
    else
        say "   مش موجود"
    fi
    say "٢) ملف المستخدم: $USERCONF"
    if [ -f "$USERCONF" ]; then
        say "   موجود، وفيه: $(sed -n 's/^[[:space:]]*[Aa]dd[Mm]odule[[:space:]]*"\([^"]*\)".*/\1/p' "$USERCONF" | tr '\n' ' ')"
    else
        say "   مش موجود"
    fi
    say "٢.١) الموديولات المكتوبة في ملف المستخدم: $(sed -n 's/^[[:space:]]*[Aa]dd[Mm]odule[[:space:]]*"\([^"]*\)".*/\1/p' "$USERCONF" 2>/dev/null | tr '\n' ' ')"
    say "٢.٢) عدد سطور ملف المستخدم: $(wc -l < "$USERCONF" 2>/dev/null || echo 0)، وفيه بلوك فصيح: $(grep -c 'fasih-sd-begin' "$USERCONF" 2>/dev/null || echo 0)"
    say "٢.٣) فوكسن: $([ -n "$VOXIN_BIN" ] && echo "الموديول موجود: $VOXIN_BIN" || echo "الموديول مش موجود على الجهاز")، $([ -n "$VOXIN_BIN" ] && { voxin_on_in "$USERCONF" || voxin_on_in "$SYS"; } && echo "وسطره مفتوح في الإعدادات" || echo "وسطره مقفول أو مش مكتوب")"
    say "٣) الخدمة شايفة: $(timeout 10 spd-say -O 2>/dev/null | tr '\n' ' ')"
    LOGF="${XDG_CACHE_HOME:-$HOME/.cache}/fasih-sd/synth.log"
    if [ -f "$LOGF" ]; then
        say "٤) آخر تلات نصوص وصلوا للتوليد:"
        grep -a ' TEXT ' "$LOGF" | tail -3 | while IFS= read -r line; do say "     $line"; done
    else
        say "٤) مفيش سجل توليد لسه"
    fi
    say "٥) الترقيم: ملف الإعداد $([ -f "$DEST/config/punctuation" ] && cat "$DEST/config/punctuation" || echo مقفول)"
}

do_uninstall() {
    say "١) بشيل البلوك من ملف إعداد المستخدم..."
    if [ -f "$BACKUP/state" ] && [ "$(cat "$BACKUP/state")" = "backup" ]; then
        cp -p "$BACKUP/speechd.conf.orig" "$USERCONF" || fail "ما قدرتش أرجّع الملف"
        got="$(hash_of "$USERCONF")"
        want="$(hash_of "$BACKUP/speechd.conf.orig")"
        [ "$got" = "$want" ] && say "   رجع بايت-بايت، الهاش: $got" || fail "الهاش مش مطابق: $got مقابل $want"
    elif [ -f "$BACKUP/state" ] && [ "$(cat "$BACKUP/state")" = "absent" ]; then
        rm -f "$USERCONF"
        say "   الملف ما كانش موجود قبل التسطيب، فاتشال زي الأول"
    else
        fail "مفيش نسخة احتياطية في $BACKUP، مش هلمس ملفك"
    fi
    say "٢) بشيل إعداد الموديول والملفات..."
    remove_resident_service
    pkill -f "$DEST/bin/fasih_diacd.py" 2>/dev/null
    rm -f "$MODCONF"
    rm -f "$DESKTOP"
    rm -rf "$DEST"
    say "٣) بشيل النسخة الاحتياطية..."
    rm -rf "$BACKUP"
    say "خلصت. خدمة النطق هتحتاج إعادة تشغيل عشان الموديول يختفي من القايمة."
    exit 0
}

do_repair() {
    say "١) نسخة أمان من ملفك الحالي"
    STAMP=$(date +%Y%m%d-%H%M%S)
    SAFE="$HOME/speechd.conf.before-repair-$STAMP"
    if [ -f "$USERCONF" ]; then
        cp -p "$USERCONF" "$SAFE" || fail "ما قدرتش أعمل نسخة أمان"
        say "   $SAFE"
    else
        say "   مفيش ملف مستخدم أصلاً"
    fi

    say "٢) بكتب ملف نضيف: إعدادات النظام منسوخة جوّه الملف + بلوك فصيح"
    TMP="$USERCONF.fasih-repair"
    write_user_conf "$USERCONF" "$TMP" || fail "التجهيز فشل"
    mv "$TMP" "$USERCONF" || fail "استبدال الملف فشل"

    say "٣) الملف بقى كده:"
    sed 's/^/     /' "$USERCONF"
    say "٤) إعادة تشغيل خدمة النطق"
    if systemctl --user restart speech-dispatcher.service 2>/dev/null; then
        sleep 2
        say "   خدمة النطق اتعادت"
    else
        say "   ما قدرتش أعيد الخدمة من هنا. شغّل: systemctl --user restart speech-dispatcher.service"
    fi
    say "٥) الموديولات اللي الخدمة بتعلنها دلوقتي:"
    MODS_NOW="$(timeout 15 spd-say -O 2>/dev/null | tr '\n' ' ')"
    say "   $MODS_NOW"
    case "$MODS_NOW" in
        *voxin*) say "   فوكسن موجود في القايمة" ;;
        "")     say "   خدمة النطق مش شغالة دلوقتي، فمفيش قايمة. شغّل أمر إعادة التشغيل وبعدها spd-say -O." ;;
        *)      say "   فوكسن مش في القايمة. ابعتلي الملف اللي فوق والنتيجة دي." ;;
    esac
    exit 0
}

install_resident_service() {
    if [ ! -f "$DEST/bin/fasih_srv.py" ]; then
        say "   ملف الخدمة مش موجود، هنسيبها."
        return 0
    fi
    chmod +x "$DEST/bin/fasih_srv.py" 2>/dev/null
    if ! command -v systemctl >/dev/null 2>&1; then
        say "   مفيش systemd على الجهاز. الخدمة هتشتغل لوحدها أول ما فصيح يتكلم."
        return 0
    fi
    UNIT_DIR="${XDG_CONFIG_HOME:-$HOME/.config}/systemd/user"
    mkdir -p "$UNIT_DIR" || { say "   مش قدرت أعمل مجلد الخدمات."; return 0; }
    cat > "$UNIT_DIR/fasih-resident.service" <<UNIT
[Unit]
Description=Fasih resident synthesis (starts speech faster)
After=speech-dispatcher.service

[Service]
Type=simple
ExecStart=/usr/bin/python3 $DEST/bin/fasih_srv.py --serve
Restart=on-failure
RestartSec=2

[Install]
WantedBy=default.target
UNIT
    systemctl --user daemon-reload >/dev/null 2>&1 || true
    say "   الملف اتكتب، والخدمة مقفولة زي ما هي. فصيح بيشتغل من غيرها."
    say "   لو عايز تجرّبها بنفسك:"
    say "      echo on > \"$DEST/config/resident\" && systemctl --user start fasih-resident.service"
    say "   عشان تقفلها تاني:"
    say "      echo off > \"$DEST/config/resident\" && systemctl --user disable --now fasih-resident.service"
}

remove_resident_service() {
    systemctl --user disable --now fasih-resident.service >/dev/null 2>&1 || true
    rm -f "${XDG_CONFIG_HOME:-$HOME/.config}/systemd/user/fasih-resident.service"
    systemctl --user daemon-reload >/dev/null 2>&1 || true
    rm -rf "${XDG_CACHE_HOME:-$HOME/.cache}/fasih-sd/resident"
}

do_install() {
    [ -x "$SDGENERIC" ] || fail "مش لاقي $SDGENERIC. ده جزء من حزمة speech-dispatcher."
    [ -f "$HERE/bin/fasih_synth.py" ] || fail "ملفات الحزمة ناقصة: bin/fasih_synth.py"

    say "١) نسخ الملفات إلى $DEST"
    mkdir -p "$DEST" "$CONFD/modules" || fail "ما قدرتش أعمل المجلدات"
    cp -a "$HERE/bin" "$HERE/lib" "$HERE/data" "$HERE/config" "$HERE/py" "$DEST"/ || fail "النسخ فشل"
    # نسخة أصلية من ملفات الصوت، عشان إعدادات جودة الصوت تترجع بايت-بايت
    for vdir in "$DEST"/data/variants/*/; do
        [ -d "$vdir" ] || continue
        name="$(basename "$vdir")"
        if [ ! -f "$vdir/base.data" ] && [ -f "$DEST/data/voices/$name/24000/voice.data" ]; then
            cp -p "$DEST/data/voices/$name/24000/voice.data" "$vdir/base.data" || fail "نسخة الصوت الأصلية فشلت: $name"
        fi
    done
    chmod +x "$DEST/bin/fasih-fix" "$DEST/bin/fasih_synth.py" "$DEST/bin/fasih_diacd.py" "$DEST/bin/fasih-voices" "$DEST/bin/fasih-voices-gui" "$DEST/bin/RHVoice-test.real" || fail "chmod فشل"

    say "١.١) مدخل في قايمة البرامج: أصوات فصيح"
    mkdir -p "$APPS" || fail "ما قدرتش أعمل مجلد البرامج"
    cat > "$DESKTOP" <<DESK
[Desktop Entry]
Type=Application
Name=أصوات فصيح
Name[en]=Fasih voices
Comment=تنزيل أصوات فصيح وإدارتها
Exec=$DEST/bin/fasih-voices-gui
Icon=audio-speakers
Terminal=false
Categories=AudioVideo;
Keywords=fasih;voices;أصوات;فصيح;
DESK
    command -v desktop-file-validate >/dev/null 2>&1 && desktop-file-validate "$DESKTOP" || true
    say "   اتعمل: $DESKTOP"

    say "٢) كتابة إعداد الموديول"
    sed "s|@DEST@|$DEST|g" "$HERE/modules/fasih.conf" > "$MODCONF" || fail "كتابة إعداد الموديول فشلت"

    say "٣) نسخة احتياطية من ملف إعداد خدمة النطق"
    mkdir -p "$BACKUP" || fail "ما قدرتش أعمل مجلد النسخة"
    if [ -f "$BACKUP/state" ]; then
        say "   فيه نسخة احتياطية من تسطيب سابق، هسيبها زي ما هي"
    elif [ -f "$USERCONF" ]; then
        cp -p "$USERCONF" "$BACKUP/speechd.conf.orig" || fail "النسخة الاحتياطية فشلت"
        echo "backup" > "$BACKUP/state"
        say "   اتحفظ: $BACKUP/speechd.conf.orig (هاش $(hash_of "$BACKUP/speechd.conf.orig"))"
    else
        echo "absent" > "$BACKUP/state"
        say "   الملف ما كانش موجود، هيتعمل جديد وهيتشال عند الإزالة"
    fi

    say "٤) كتابة البلوك، من غير لمس أي سطر تاني"
    TMP="$USERCONF.fasih-tmp"
    MODS_BEFORE="$BACKUP/addmodule-before"
    MODS_AFTER="$BACKUP/addmodule-after"
    # المقارنة باسم الموديول مش بنص السطر: إعداد النظام ممكن يكون فيه مسار كامل
    # لنفس الموديول، والسطر بيتشال من ملف المستخدم لأنه مكرر بالاسم.
    names() { sed -n 's/^[[:space:]]*[Aa][Dd][Dd][Mm][Oo][Dd][Uu][Ll][Ee][[:space:]]*"\([^"]*\)".*/\1/p' | tr 'A-Z' 'a-z' | sort -u ; }
    if [ -f "$USERCONF" ]; then
        names < "$USERCONF" > "$MODS_BEFORE" 2>/dev/null || : > "$MODS_BEFORE"
    else
        : > "$MODS_BEFORE"
    fi
    write_user_conf "$USERCONF" "$TMP" || fail "تجهيز الملف فشل"
    names < "$TMP" > "$MODS_AFTER" 2>/dev/null || : > "$MODS_AFTER"
    LOST="$(comm -23 "$MODS_BEFORE" "$MODS_AFTER" | head -3)"
    if [ -n "$LOST" ]; then
        rm -f "$TMP"
        say "   سطر كان موجود ومش هيفضل:"
        say "$LOST" | sed 's/^/     /'
        fail "مش هلمس ملفك. الإعداد زي ما هو."
    fi
    FASIH_LINES="$(grep -ci 'AddModule[[:space:]]*"fasih"' "$TMP" 2>/dev/null || echo 0)"
    [ "$FASIH_LINES" = "1" ] || { rm -f "$TMP"; fail "عدد سطور فصيح طلع $FASIH_LINES مش 1، مش هلمس ملفك"; }
    if cmp -s "$TMP" "$USERCONF" 2>/dev/null; then
        rm -f "$TMP"
        say "   الملف زي ما هو، مفيش تغيير"
    else
        mv "$TMP" "$USERCONF" || fail "استبدال الملف فشل"
    fi
    say "   موديولات النظام اتنسخت جوّه ملفك: $(grep -c '^[[:space:]]*AddModule' "$USERCONF") سطر AddModule"
    if [ "$VOXIN_WAS_ON" = "1" ]; then
        say "   فوكسن: متسطّب ومفتوح في الإعدادات (سطرك زي ما هو)"
    elif [ -n "$VOXIN_BIN" ] && [ "$VOXIN_ON" = "1" ]; then
        say "   فوكسن: فتحته في بلوك فصيح بأمر منك (--enable-voxin). سطرك الأصلي بيفضل زي ما هو، وده بيتشال مع البلوك لو شلت فصيح."
        say "   عشان يظهر في القايمة، خدمة النطق لازم تتعاد: systemctl --user restart speech-dispatcher.service"
    elif [ -n "$VOXIN_BIN" ]; then
        say "   فوكسن: الموديول موجود على الجهاز ($VOXIN_BIN) وسطره مقفول في إعداداتك. سايبه زي ما هو، ومش هفتحه من عندي."
    else
        say "   فوكسن: مش متسطّب على الجهاز. فوكسن برنامج مرخّص من voxin.org وبيتسطّب من عندهم بمفتاح ترخيص، فإحنا مش بنسطّبه ولا بنحمّله."
        say "   لو سطّبته بعدين من voxin.org، شغّل: bash install.sh --repair وهيكشفه ويفتح سطره في إعدادات النطق لوحده."
        say "   التسطيب كمّل عادي، وفصيح بيشتغل من غير فوكسن."
    fi

    say "٤.٣) espeak-ng"
    ensure_espeak

    say "٣.١) الموديولات اللي اتكتبت في ملفك: $(sed -n 's/^[[:space:]]*[Aa]dd[Mm]odule[[:space:]]*"\([^"]*\)".*/\1/p' "$USERCONF" 2>/dev/null | tr '\n' ' ')"
    say "٤.٠) فحص القايمة اللي الخدمة شايفاها دلوقتي"
    LIVE="$(timeout 10 spd-say -O 2>/dev/null | tr '\n' ' ')"
    if [ -n "$LIVE" ]; then
        say "   الخدمة شايفة: $LIVE"
        case "$LIVE" in
            *voxin*|*base1*) : ;;
            *) say "   تحذير: الخدمة لسه مش شايفة موديولات النظام. شغّل: systemctl --user restart speech-dispatcher.service وبعدين: spd-say -O" ;;
        esac
    else
        say "   مش قدرت أسأل الخدمة عن القايمة (spd-say -O). جرّب بعد ما تسجّل الخروج وتدخل تاني."
    fi

    say "٤.١) فحص محرك التشكيل (أول مرة بياخد ثانية أو اتنين)"
    DIAC="$(timeout 120 python3 "$DEST/bin/fasih_diacd.py" --selftest 2>&1 | head -1)"
    case "$DIAC" in
        OK*) say "   التشكيل شغال: $DIAC" ;;
        UNAVAILABLE*) say "   التشكيل: مش متاح على نسخة البايثون اللي عندك ($(python3 -V 2>&1 | cut -d" " -f2)). الصوت شغال، بس من غير حركات." ;;
        *)   say "   تحذير: التشكيل مش شغال، الصوت هيطلع من غير حركات. ($DIAC)" ;;
    esac

    say "٥) فحص سريع للتوليد"
    if FASIH_NO_DIAC=1 "$DEST/bin/fasih_synth.py" "فحص سريع" > /dev/null 2>&1; then
        say "   التوليد شغال"
    else
        say "   تحذير: التوليد ما اشتغلش. شوف ~/.cache/fasih-sd/synth.log"
    fi

    say "٦) إعادة تشغيل خدمة النطق"
    if systemctl --user restart speech-dispatcher.service 2>/dev/null; then
        sleep 2
        say "   الخدمة اتعادت"
        say "   الموديولات دلوقتي: $(timeout 10 spd-say -O 2>/dev/null | tr '\n' ' ')"
    else
        say "   ما قدرتش أعيدها من هنا."
    fi

    say "٤.٥) خدمة فصيح المقيمة (مقفولة، تجربة يدوية)"
    install_resident_service

    say
    say "خلص التسطيب."
    say "عشان الموديول يظهر في قايمة المحركات، خدمة النطق لازم تتعاد:"
    say "   systemctl --user restart speech-dispatcher.service   (أو خروج ودخول)"
    say "وبعدها بيتختار من أوركا: الإعدادات، Voice، Speech synthesizer، fasih."
    say "فوكسن بيفضل في القايمة جنب فصيح، وإحنا مش بنشيل سطره ولا بنستبدل ملف الإعداد كله."
    say "أصوات فصيح: موجودة في قايمة البرامج، وفيها تنزيل الأصوات واختيار الصوت النشط."
    say "للإزالة: bash install.sh --uninstall"
}

case "${1:---install}" in
    --enable-voxin) do_install ;;
    --install) do_install ;;
    --uninstall) do_uninstall ;;
    --diagnose) do_diagnose; exit 0 ;;
    --fix) exec bash "$HERE/bin/fasih-fix" ;;
    --status) do_status ;;
    --repair) do_repair ;;
    -h|--help) sed -n '2,12p' "$0" ;;
    *) fail "أمر غير معروف: $1" ;;
esac
