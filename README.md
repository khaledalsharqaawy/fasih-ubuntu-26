<div dir="rtl" align="right">

# فصيح على أوبونتو ٢٦.٠٤

**العربية** · [English](#english)

حزمة تُثبِّت **فصيح** — محرِّك النطق العربي — على أوبونتو **٢٦.٠٤** بأمر واحد، وتُصلح المشكلتين اللتين تواجهان كل من يستخدمه على هذه النسخة:

١. **الحركات (التشكيل) لا تعمل** — الحزمة الأصلية تحتوي على `numpy` و`onnxruntime` مبنيَّين لبايثون ٣.١٢، وأوبونتو ٢٦.٠٤ يأتي ببايثون ٣.١٤. والنتيجة أن خادم التشكيل يُرجِع `UNAVAILABLE`، ويُنطَق النص بغير حركات.
٢. **الصوت مشوَّش** — أوركا تُرسِل `volume=100`، والسكربت الأصلي يضرب الإشارة ×١٠، فيسحقها المحدِّد (limiter). وهذه الحزمة تضع سقفًا +٦ ديسيبل، فيعود الصوت نقيًّا.

وكل ذلك **بلا sudo**، و**بلا إنترنت**.

## لِمَن هذه الحزمة

- كل من يعمل على **أوبونتو ٢٦.٠٤** ويريد نطقًا عربيًّا طبيعيًّا في أوركا أو في أي برنامج يستخدم خدمة النطق (`speech-dispatcher`).
- الحزمة الأصلية تذكر أنها تعمل أيضًا على ٢٤.٠٤ و٢٥.٠٤. أما الإصلاحات نفسها فهي معنيَّة بمشاكل أوبونتو ٢٦.٠٤.

## المتطلبات

- أوبونتو ٢٦.٠٤، بمعمارية **x86_64** (٦٤ بت من إنتل أو AMD).
- خدمة النطق `speech-dispatcher` — موجودة أصلًا في أوبونتو المكتبي. فإن لم تكن موجودة: `sudo apt install speech-dispatcher`
- مساحة تقارب **٤٠٠ ميجابايت** في مجلد البيت.
- **لا تُشغِّلوها بـ sudo.** فصيح يُثبَّت في بيتك أنت، وإن ثبَّتَّه بحساب الجذر صارت إعدادات خدمة النطق مملوكة للجذر ولن تُكتب.

## التثبيت — أمر واحد

الأمر التالي يُنزِّل الملفَّين من صفحة الإصدارات ويُثبِّتهما بالترتيب الصحيح:

```bash
mkdir -p ~/fasih-install && cd ~/fasih-install && curl -sLO https://github.com/khaledalsharqaawy/fasih-ubuntu-26/releases/latest/download/fasih-2604.run && curl -sLO https://github.com/khaledalsharqaawy/fasih-ubuntu-26/releases/latest/download/fasih-mirror-patch.sh && bash fasih-2604.run && bash fasih-mirror-patch.sh
```

الملف الأول يُثبِّت فصيح ومعه كل ما يلزمه (الملفات، ومكتبات بايثون للنسخ ٣.١٢ و٣.١٣ و٣.١٤، فلا حاجة إلى إنترنت)، والثاني يجعل تنزيل الأصوات الإضافية يمر عبر وسيط أسرع بدلًا من جيت هاب. والتعديل **يحتاج أن يكون فصيح مثبَّتًا قبله**، ولهذا جاء ثانيًا في الأمر.

بعد انتهاء التثبيت، افتح **أوركا**: الإعدادات ← Voice ← Speech synthesizer ← **fasih**. وإن كانت أوركا تعمل، فأغلقها وأعد فتحها ليظهر فصيح في القائمة.

### الملفان الموجودان في صفحة الإصدارات

| الملف | الحجم | ما هو بالتحديد | أمره |
| --- | --- | --- | --- |
| `fasih-2604.run` | ١٥٤ ميجابايت | حزمة التثبيت الكاملة: فصيح ١.١.١ + مكتبات بايثون للنسخ ٣.١٢ و٣.١٣ و٣.١٤. **هذا هو الملف الذي يُثبَّت.** | `bash fasih-2604.run` |
| `fasih-mirror-patch.sh` | ٣.١ كيلوبايت | ليس برنامجًا، ولا يُثبَّت وحده. يعدِّل ملفًّا داخل فصيح المثبَّت ليمرَّ تنزيل الأصوات الإضافية عبر وسيط سريع بدلًا من جيت هاب. اختياري، ويحتاج أن يكون فصيح مثبَّتًا قبله. | `bash fasih-mirror-patch.sh` |

**الترتيب مهم:** أولًا `fasih-2604.run`، ثم `fasih-mirror-patch.sh`. فالتعديل يبحث عن فصيح مثبَّتًا في `~/.local/share/fasih-sd`، فإن شغَّلته قبل التثبيت قال لك «لم أجد الملف» ولم يفعل شيئًا. (ملف `فصيح 26.txt` الموجود في الزيب الأصلي يذكر الترتيب على عكسه.)

### تنزيل يدوي (إن لم ترغب في الأمر الواحد)

```bash
cd ~/fasih-install
curl -LO https://github.com/khaledalsharqaawy/fasih-ubuntu-26/releases/latest/download/fasih-2604.run
curl -LO https://github.com/khaledalsharqaawy/fasih-ubuntu-26/releases/latest/download/fasih-mirror-patch.sh
bash fasih-2604.run
bash fasih-mirror-patch.sh
```

أو نزِّلهما من [صفحة الإصدارات](../../releases/latest) بالفأرة.

### التثبيت من المستودع نفسه

إن نزَّلت المستودع بدلًا من الملف الجاهز:

```bash
git clone https://github.com/khaledalsharqaawy/fasih-ubuntu-26.git
cd fasih-ubuntu-26
bash install.sh
```

يبحث `install.sh` عن المكتبات في مجلد `wheels/` (وهو غير موجود في المستودع لضخامة حجمه). ومن دون `wheels/` سيحاول تنزيل `numpy` و`onnxruntime` من الإنترنت، فإن لم يوجد اتصال أخبرك بوضوح أن الحركات لن تعمل، وبالسبب، وبالحل.

## ما تفعله الحزمة بالترتيب

١. تتأكد من جهوزية الجهاز (ليست بحساب الجذر، وفيها بايثون، وفيها خدمة النطق).
٢. تضبط صلاحيات `~/.config/speech-dispatcher` إن كانت مملوكة للجذر.
٣. تراجع `speechd.conf` بعد أخذ نسخة احتياطية: تحذف **سطور فصيح القديمة الواقعة خارج كتلته** فقط، وتكتب كتلة فصيح واحدة معلَّمة (`# fasih-sd-begin` … `# fasih-sd-end`). ولا تمسّ أي موديول آخر (فوكسن، espeak، بايبر…)، وتبقى سطور `Include` الخاصة بك كما هي.
٤. تُثبِّت `numpy` و`onnxruntime` المناسبين لنسخة بايثون الموجودة عندك في `~/.local/share/fasih-sd/py/pylibs`.
٥. تنسخ ملفات فصيح إلى `~/.local/share/fasih-sd`، وتُسجِّل الموديول في `speechd.conf`، وتُنشئ اختصار «أصوات فصيح» في قائمة البرامج (وهو تطبيق إدارة الأصوات الموجود داخل الحزمة).
٦. تحذف ذاكرة التشكيل المؤقتة، وتُعيد تشغيل خدمة النطق.
٧. **تفحص بنفسها**: هل عاد التشكيل `OK`؟ وهل تولَّد الصوت؟ وتقيس الذروة ومعامل القمة (crest factor) وتتأكد من انعدام القطع (clipping).

## الفحص والإزالة

```bash
cd ~/fasih-install
bash fasih-2604.run --check # يفحص الحالة والصوت دون إجراء أي تغيير
bash fasih-2604.run --uninstall # يزيل فصيح وكتلته، ويعيد ملفات فصيح إلى ما كانت عليه

# اختياري: لأنه يغيّر شيئًا في محركات أخرى، فليس افتراضيًّا
bash fasih-2604.run --disable-broken-modules # يعطّل سطور الموديولات المسجَّلة التي لا يوجد ملفها
bash fasih-2604.run --enable-voxin # يفتح سطر فوكسن داخل كتلة فصيح
```

الإزالة تحذف كتلة فصيح وسطور فصيح وحدها. أما سطور أي محرِّك آخر فتبقى كما هي، والملف الذي كان عندك قبل التثبيت محفوظ في `~/.local/share/fasih-2604-backup/`.

ويطبع الفحص أرقامًا حقيقية: ذروة الصوت، والمتوسط، والفرق بينهما (معامل القمة). والصوت السليم يكون الفرق فيه بين ١٠ و١٣ ديسيبل. فإن نزل تحت ٨ فهو مضغوط.

## ملفات التعديل (`patches/`)

في المستودع تعديلان مختلفان، ولكل واحد وقته:

### ١) `patches/fasih_synth_clean_audio.patch`

هذا هو إصلاح الصوت المشوَّش نفسه (سقف +٦ ديسيبل، وملف WAV لكل جملة، ودعم `pw-play`). **وهو مطبَّق داخل الملف الجاهز أصلًا**، فلا حاجة إلى فعل شيء إن ثبَّتت من `fasih-2604.run`.

ولا تحتاجه إلا إن كانت عندك **نسخة فصيح قديمة مثبَّتة من قبل** وتريد إصلاحها بلا إعادة تثبيت:

```bash
patch -p1 -d ~/.local/share/fasih-sd < patches/fasih_synth_clean_audio.patch
```

ثم اخرج من الجلسة وادخل، أو نفِّذ `systemctl --user restart speech-dispatcher.service`.

### ٢) `patches/fasih-mirror-patch.sh`

هذا **ليس إصلاح عيب، بل تسريع**: يجعل فصيح ينزِّل الأصوات الإضافية من وسيط (`https://gh-proxy.com/`) بدلًا من جيت هاب المباشر، لأن التنزيل من جيت هاب يكون بطيئًا جدًّا على بعض الشبكات. وهو الملف الثاني في صفحة الإصدارات، ويحتاج أن يكون فصيح مثبَّتًا.

وما يفعله بالتحديد: يعدِّل `~/.local/share/fasih-sd/bin/fasih_voices_lib.py`، ويأخذ نسخة احتياطية بجانبه باسم `.bak-تاريخ-الوقت`، ويتأكد أن الملف ما زال يُترجَم (compile)، ويعيده كما كان إن حدث خطأ. وإن فشل الوسيط في أي تنزيل رجع إلى جيت هاب وحده.

وللإلغاء: أعِد النسخة الاحتياطية:

```bash
mv ~/.local/share/fasih-sd/bin/fasih_voices_lib.py.bak-* ~/.local/share/fasih-sd/bin/fasih_voices_lib.py
```

## ملاحظات مهمة

- **الوسيط `gh-proxy.com` طرف ثالث**، ليس تابعًا لجيت هاب ولا لفصيح. فإن طبَّقت تعديل التسريع مرَّت التنزيلات عبره، أي أنه هو من يُوصِّل الملفات. وإن لم ترتح لذلك فلا تطبِّقه؛ ففصيح يعمل عاديًّا من دونه، غير أن التنزيل قد يكون أبطأ.
- الحزمة تمسّ **كتلة فصيح في `speechd.conf` وحدها**. لا تحذف سطر محرِّك آخر، ولا تغيِّر ترتيب السطور، ولا تمسّ سطور `Include` الخاصة بك.
- إن لم يظهر فصيح في أوركا: اخرج من الجلسة وادخل، أو نفِّذ `systemctl --user restart speech-dispatcher.service`.
- السجل الكامل للتثبيت: `~/.cache/fasih-sd/install-2604.log`.
- على معمارية غير x86_64 (مثل ARM)، أو نسخة بايثون غير ٣.١٢ و٣.١٣ و٣.١٤، لا توجد مكتبات جاهزة داخل الحزمة، فتحتاج إلى اتصال بالإنترنت مرة واحدة لينزِّل `pip` كلًّا من `numpy` و`onnxruntime`.

## محتويات المستودع

| المسار | ما هو |
| --- | --- |
| `install.sh` | سكربت التثبيت. شغِّله مباشرة إن نزَّلت المستودع. |
| `patches/fasih_synth_clean_audio.patch` | إصلاح الصوت وحده، للنسخ المثبَّتة القديمة. |
| `patches/fasih-mirror-patch.sh` | تسريع تنزيل الأصوات من جيت هاب (اختياري). |
| `payload/fasih-sd/` | فصيح ١.١.١ كما هو، مع الإصلاحين مطبَّقين على `bin/fasih_synth.py`. |
| `LICENSE` | رخصة المشروع: GPL-3.0. |
| `LICENSES/` | نصوص تراخيص المكونات الموجودة في الحزمة (RHVoice، WORLD، Opus، numpy…). |
| `NOTICE` | اعتمادات كل مكوِّن وتراخيصه بالتفصيل. |
| `SOURCES.md` | مصدر كل جزء في الحزمة، وكيف يُبنى من الأصل. |

المكتبات الجاهزة (`wheels/`: numpy و onnxruntime لبايثون ٣.١٢ و٣.١٣ و٣.١٤) موجودة داخل الملف `fasih-2604.run` في صفحة الإصدارات، لا هنا، لأن حجمها ١٢٥ ميجابايت.

## الترخيص والاعتمادات

المشروع **GPL-3.0**، والرخصة الكاملة في `LICENSE`. وفصيح نفسه مشروع رياض عسوم ([riadassoum/Fasih](https://github.com/riadassoum/Fasih))، ويعمل على محرِّك RHVoice عبر `speech-dispatcher`. وللمكونات الأخرى داخل الحزمة (الموديلات، والأصوات، والمكتبات) تراخيصها المكتوبة في `NOTICE` و`LICENSES/`.

هذه الحزمة تغليف وإصلاح، وليست ملكًا لنا.

</div>

---

<a id="english"></a>

# Fasih on Ubuntu 26.04

[العربية](#فصيح-على-أوبونتو-٢٦٠٤) · **English**

This package installs **Fasih** — the Arabic speech engine — on Ubuntu **26.04** with a single command, and fixes the two problems anyone hits on this release:

1. **Diacritics (tashkeel) do not work** — the upstream package ships `numpy` and `onnxruntime` built for Python 3.12, while Ubuntu 26.04 comes with Python 3.14. As a result the diacritization server returns `UNAVAILABLE` and text is spoken without diacritics.
2. **The audio is harsh** — Orca sends `volume=100`, and the original script multiplies the signal by 10, so the limiter crushes it. This package caps the gain at +6 dB, and the audio comes back clean.

All of it **without sudo** and **without an internet connection**.

## Who it is for

- Anyone on **Ubuntu 26.04** who wants natural Arabic speech in Orca or in any program that uses the speech service (`speech-dispatcher`).
- The upstream package states that it also works on 24.04 and 25.04. The fixes here address the Ubuntu 26.04 problems specifically.

## Requirements

- Ubuntu 26.04 on **x86_64** (64-bit Intel or AMD).
- The `speech-dispatcher` speech service — already present on desktop Ubuntu. If it is missing: `sudo apt install speech-dispatcher`
- About **400 MB** free space in your home directory.
- **Do not run it with sudo.** Fasih installs into your own home directory; installing it as root leaves the speech service configuration owned by root, and it will not be written.

## Installation — one command

The command below downloads both files from the releases page and installs them in the correct order:

```bash
mkdir -p ~/fasih-install && cd ~/fasih-install && curl -sLO https://github.com/khaledalsharqaawy/fasih-ubuntu-26/releases/latest/download/fasih-2604.run && curl -sLO https://github.com/khaledalsharqaawy/fasih-ubuntu-26/releases/latest/download/fasih-mirror-patch.sh && bash fasih-2604.run && bash fasih-mirror-patch.sh
```

The first file installs Fasih with everything it needs (the files, plus Python libraries for 3.12, 3.13 and 3.14, so no internet is required). The second makes extra voice downloads go through a faster mirror instead of GitHub. The patch **requires Fasih to be installed first**, which is why it comes second in the command.

When it finishes, open **Orca**: Preferences ← Voice ← Speech synthesizer ← **fasih**. If Orca was already running, close it and open it again so Fasih appears in the list.

### The two files on the releases page

| File | Size | What it is exactly | Command |
| --- | --- | --- | --- |
| `fasih-2604.run` | 154 MB | The complete installation package: Fasih 1.1.1 plus Python libraries for 3.12, 3.13 and 3.14. **This is the file you install.** | `bash fasih-2604.run` |
| `fasih-mirror-patch.sh` | 3.1 KB | Not a program, and not installed on its own. It edits one file inside an installed Fasih so that extra voice downloads go through a fast mirror instead of GitHub. Optional, and it requires Fasih to be installed first. | `bash fasih-mirror-patch.sh` |

**Order matters:** `fasih-2604.run` first, then `fasih-mirror-patch.sh`. The patch looks for an installed Fasih in `~/.local/share/fasih-sd`, so running it before installing prints "file not found" and does nothing. (The `فصيح 26.txt` file inside the original zip states the order the other way round.)

### Manual download (if you would rather not use the one-liner)

```bash
cd ~/fasih-install
curl -LO https://github.com/khaledalsharqaawy/fasih-ubuntu-26/releases/latest/download/fasih-2604.run
curl -LO https://github.com/khaledalsharqaawy/fasih-ubuntu-26/releases/latest/download/fasih-mirror-patch.sh
bash fasih-2604.run
bash fasih-mirror-patch.sh
```

Or download both from the [releases page](../../releases/latest) with your mouse.

### Installing from the repository itself

If you downloaded the repository instead of the ready-made file:

```bash
git clone https://github.com/khaledalsharqaawy/fasih-ubuntu-26.git
cd fasih-ubuntu-26
bash install.sh
```

`install.sh` looks for the libraries in the `wheels/` directory (which is not in the repository, because of its size). Without `wheels/` it will try to download `numpy` and `onnxruntime` from the internet; if there is no connection it tells you plainly that diacritics will not work, why, and what to do.

## What it does, in order

1. Checks that the machine is ready (not root, has Python, has the speech service).
2. Fixes the permissions of `~/.config/speech-dispatcher` if root owns them.
3. Reviews `speechd.conf` after taking a backup: it removes only **old Fasih lines that sit outside its own block**, and writes a single marked Fasih block (`# fasih-sd-begin` … `# fasih-sd-end`). No other module (Voxin, espeak, Piper…) is touched, and your own `Include` lines stay as they are.
4. Installs the `numpy` and `onnxruntime` builds that match your Python version into `~/.local/share/fasih-sd/py/pylibs`.
5. Copies the Fasih files to `~/.local/share/fasih-sd`, registers the module in `speechd.conf`, and creates a "Fasih voices" entry in the applications menu (that is the voice manager shipped inside the package).
6. Clears the diacritization cache and restarts the speech service.
7. **Checks its own work**: did diacritization return `OK`? was audio produced? It measures peak and crest factor and confirms there is no clipping.

## Checking and uninstalling

```bash
cd ~/fasih-install
bash fasih-2604.run --check # checks status and audio without changing anything
bash fasih-2604.run --uninstall # removes Fasih and its block, restoring the Fasih files as they were

# optional: these change things in other engines, so they are not the default
bash fasih-2604.run --disable-broken-modules # disables lines of registered modules whose file is missing
bash fasih-2604.run --enable-voxin # enables the Voxin line inside the Fasih block
```

Uninstalling removes only the Fasih block and Fasih lines. Lines belonging to any other engine stay as they are, and the file you had before installing is kept in `~/.local/share/fasih-2604-backup/`.

The check prints real numbers: peak level, average level, and the difference between them (crest factor). Healthy audio has a difference between 10 and 13 dB. Below 8 means it is being compressed.

## Patch files (`patches/`)

The repository holds two different patches, each for a different moment:

### 1) `patches/fasih_synth_clean_audio.patch`

This is the harsh-audio fix itself (+6 dB cap, a WAV file per sentence, and `pw-play` support). **It is already applied inside the ready-made file**, so you need to do nothing if you installed from `fasih-2604.run`.

You need it only if you have an **older Fasih installation from before** and want to repair it without reinstalling:

```bash
patch -p1 -d ~/.local/share/fasih-sd < patches/fasih_synth_clean_audio.patch
```

Then log out and back in, or run `systemctl --user restart speech-dispatcher.service`.

### 2) `patches/fasih-mirror-patch.sh`

This is **not a bug fix but a speed-up**: it makes Fasih download extra voices from a mirror (`https://gh-proxy.com/`) instead of GitHub directly, because downloading from GitHub is very slow on some networks. It is the second file on the releases page, and it requires Fasih to be installed.

What it does exactly: it edits `~/.local/share/fasih-sd/bin/fasih_voices_lib.py`, keeps a backup beside it named `.bak-<timestamp>`, verifies the file still compiles, and restores it if anything goes wrong. If the mirror fails on any download, it falls back to GitHub on its own.

To undo it, restore the backup:

```bash
mv ~/.local/share/fasih-sd/bin/fasih_voices_lib.py.bak-* ~/.local/share/fasih-sd/bin/fasih_voices_lib.py
```

## Important notes

- **The `gh-proxy.com` mirror is a third party**, not affiliated with GitHub or with Fasih. If you apply the speed-up patch, downloads pass through it, which means it delivers the files. If you are not comfortable with that, do not apply it; Fasih works fine without the patch, though downloads may be slower.
- The package touches **only the Fasih block in `speechd.conf`**. It does not remove another engine's line, does not reorder lines, and does not touch your own `Include` lines.
- If Fasih does not appear in Orca: log out and back in, or run `systemctl --user restart speech-dispatcher.service`.
- Full installation log: `~/.cache/fasih-sd/install-2604.log`.
- On an architecture other than x86_64 (ARM, for example), or a Python version other than 3.12, 3.13 or 3.14, there are no ready-made libraries inside the package, so you need an internet connection once so that `pip` can download `numpy` and `onnxruntime`.

## What is in the repository

| Path | What it is |
| --- | --- |
| `install.sh` | The installation script. Run it directly if you downloaded the repository. |
| `patches/fasih_synth_clean_audio.patch` | The audio fix on its own, for older installations. |
| `patches/fasih-mirror-patch.sh` | Speeds up voice downloads from GitHub (optional). |
| `payload/fasih-sd/` | Fasih 1.1.1 as it is, with both fixes applied to `bin/fasih_synth.py`. |
| `LICENSE` | The project licence: GPL-3.0. |
| `LICENSES/` | The licence texts of the components inside the package (RHVoice, WORLD, Opus, numpy…). |
| `NOTICE` | Credits and licences for every component in detail. |
| `SOURCES.md` | Where each part of the package comes from, and how to build it from scratch. |

The ready-made libraries (`wheels/`: numpy and onnxruntime for Python 3.12, 3.13 and 3.14) are inside the `fasih-2604.run` file on the releases page, not here, because they total 125 MB.

## Licence and credits

The project is **GPL-3.0**, and the full licence is in `LICENSE`. Fasih itself is the project of Riad Assoum ([riadassoum/Fasih](https://github.com/riadassoum/Fasih)), and it runs on the RHVoice engine through `speech-dispatcher`. The other components inside the package (models, voices, libraries) carry their own licences, written in `NOTICE` and `LICENSES/`.

This package is packaging and repair work, and is not our own project.
