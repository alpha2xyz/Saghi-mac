<div dir="rtl">

<p align="center"><a href="#saghi-mac-arabic">العربية</a> · <a href="#saghi-mac-english">English</a></p>

<p align="center"><img src="docs/assets/saghi-launch-apple-1600x900.png" alt="صاغي: كتابة صوتية عربية على الماك"></p>

<a id="saghi-mac-arabic"></a>
# Saghi-mac (صاغي لنظام Mac)

**كتابة صوتية عربية مجانية للماك، تشتغل من شريط القوائم وبدون إنترنت.**

## ليش صاغي؟

- **بدون إنترنت:** التفريغ كله يصير على جهازك. الإنترنت يلزم وقت التثبيت فقط.
- **صوتك ما يغادر جهازك:** لا سحابة ولا حساب ولا إرسال لأي خادم.
- **سريع:** النموذج السريع (الافتراضي) يكتب دقيقة الكلام في حوالي 3 ثواني.
- **تفريغ الملفات والاجتماعات محلياً:** ملفات صوت وفيديو، ومحاضر اجتماعات بنموذج محلي، مع تصدير نص وSRT وWebVTT.
- **عامية وفصحى:** يفهم اللهجة السعودية والفصحى. أرقام الدقة المقاسة في [docs/TRANSCRIBE2_EVAL.md](docs/TRANSCRIBE2_EVAL.md).

▶️ [شاهد العرض (12 ثانية)](docs/assets/saghi-demo-apple-12s.mp4)

**ليش التنزيل حوالي 4.8 GB؟** لأن نموذج الكلام كامل ينزل على جهازك، وهذا اللي يخليه يشتغل بدون إنترنت وبدون ما يطلع صوتك.

> **Saghi-mac نسخة Mac مستقلة ومجانية من المجتمع. ليست التطبيق الرسمي، وليست مرتبطة بأسلس AI أو معتمدة منها.**

## كيف يشتغل

كتابة صوتية عربية مجانية لأجهزة Mac بمعالج Apple silicon. تعمل بالكامل دون إنترنت وعلى جهازك، وصوتك لا يغادر الجهاز.

اضغط الاختصار مرة، تكلّم بالعربية، ثم اضغطه مرة ثانية. يحوّل Saghi-mac كلامك إلى نص منظّف ويلصقه في مكان الكتابة. ويعيش في أيقونة صغيرة في شريط القوائم: لا نافذة تزاحمك.

## البداية السريعة

1. نزّل `Install-Saghi-mac.zip` من [أحدث إصدار](https://github.com/alpha2xyz/Saghi-mac/releases/latest).
2. شغّل المثبّت (التفاصيل في قسم التثبيت).
3. اضغط **Control + Command** وتكلّم، ثم اضغطه مرة ثانية.

## المتطلبات

- جهاز Mac بمعالج Apple silicon (M1 أو أحدث). أجهزة Intel غير مدعومة.
- نظام macOS 13 (Ventura) أو أحدث.
- حوالي 11 GB مساحة فارغة وقت التثبيت (التطبيق بعده يأخذ حوالي 5 GB).
- يُنصح بذاكرة 8 GB أو أكثر.

## التثبيت

1. افتح أحدث إصدار: https://github.com/alpha2xyz/Saghi-mac/releases/latest
2. نزّل الملف `Install-Saghi-mac.zip` من ملفات الإصدار، ثم انقر عليه مرتين لفك الضغط. ستحصل على الملف `Install-Saghi-mac.command`.
3. انقر عليه مرتين. في أول مرة سيمنعه macOS لأنه غير موقّع رقميًا:
   - macOS 15 (Sequoia) أو أحدث: انقر مرتين على الملف، ثم افتح System Settings ثم Privacy & Security، مرّر لأسفل واضغط **Open Anyway**، ثم أكّد.
   - macOS 13 أو 14: اضغط على الملف مع الضغط على Control، اختر **Open**، ثم اضغط **Open** مرة أخرى.
   - إذا ظهرت رسالة بأن الملف "could not be executed because you do not have appropriate access privileges"، افتح Terminal واكتب: `bash ~/Downloads/Install-Saghi-mac.command`
4. سينزّل المثبّت التطبيق (حوالي 4.8 GB على 3 أجزاء)، ويتحقق منه، ثم يثبّت صاغي في `~/Applications/Saghi.app`. يحتاج الإنترنت في هذه الخطوة فقط، ولا يحتاج كلمة مرور المدير.
5. سيسألك إن كنت تريد تشغيل صاغي عند الدخول إلى الجهاز (الافتراضي: لا).

لتثبيت إصدار محدد شغّل المثبّت مع `SAGHI_RELEASE_TAG=v0.1.0`.

## الصلاحيات

يطلب macOS هذه الصلاحيات عند أول استخدام لكل ميزة (System Settings ثم Privacy & Security):

| الصلاحية | السبب |
|---|---|
| Microphone (الميكروفون) | تسجيل صوتك. |
| Input Monitoring | رصد الاختصار العام من أي تطبيق. |
| Accessibility | لصق النص في التطبيق النشط، ومنع اختصار الزر الواحد (مثل §) من كتابة حرفه. |

ابحث عن **Saghi** في كل قائمة وفعّله. إذا ظهر `python3.12` بدلًا منه فعّل هذا.

## الاستخدام

> **جديد:** اختيار زر الإملاء (Fn أو زر المايك) والميزات الإضافية تصل مع الإصدار اللي بعد 0.4.0.

1. اضغط داخل أي مكان للكتابة: المتصفح أو Notes أو WhatsApp أو Word أو غيرها.
2. اضغط الاختصار مرة وتكلّم. الافتراضي هو **Control + Command**. اضغطه مرة ثانية لما تخلص: يُنظّف النص (تُحذف أصوات التردد) ثم يُلصق، ويبقى أيضًا في الحافظة.
3. أو اضغط الاختصار مطولًا وأنت تتكلم، واتركه لما تخلص، إذا تفضّل هذه الطريقة.
4. اضغط **Esc** في أي وقت لإلغاء التسجيل.

**اختر زر الإملاء.** من الإعدادات ثم الإملاء ثم **زر الإملاء**. يشتغل زر واحد في كل وقت:

- **زر اللغة (Fn)** لحاله. يبقى Fn مع أي زر ثاني مثل ما هو. خل macOS ما يسوي شي مع هذا الزر: من System Settings ثم Keyboard، اضبط **Press Globe key to** على **Do Nothing**.
- **زر المايك (F5)** لحاله، بدل إملاء Apple وSiri. يبقى Fn مع F5 مثل ما هو، ويرجع الزر لأصله إذا قفلت صاغي.
- **اختصار تختاره:** اضغط على مربع الاختصار ثم اضغط الزر أو الزرين اللي تبيهم: زر واحد (مثل **§**، أو زر **Option** اليمين لحاله)، أو زرين تعديل، أو زر تعديل مع زر عادي (مثل **Command + Space**). الزر الواحد اللي يكتب حرفًا عادةً لا يكتبه وصاغي يستخدمه اختصارًا. ويمكنك إطفاء "الضغط مرة يبدأ ويوقف" إذا تبي الضغط المطوّل فقط.

### ميزات إضافية

كلها مطفأة في البداية، ولكل وحدة مفتاحها في **الإعدادات ثم الإملاء ثم ميزات إضافية**، وكلها تشتغل بدون إنترنت:

- **الكتابة أثناء الكلام:** ينكتب كلامك عند المؤشر وأنت تتكلم، ويتصحح لما تنهي. تحتاج **اللصق التلقائي** مفعّل. إذا حرّكت المؤشر وأنت تتكلم توقف، ويبقى النص الكامل في الحافظة. والتطبيقات اللي ما تدعمها ينلصق فيها النص كامل في النهاية.
- **شريط التسجيل:** شريط صغير يطفو أسفل الشاشة وقت التسجيل، فيه زر للإلغاء وزر للإنهاء.
- **إسكات الأصوات وقت الإملاء:** يكتم صوت الماك وأنت تسجّل، ويرجّعه بعدها.
- **نص محفوظ بضغطتين:** اضغط زر الإملاء مرتين بسرعة وينكتب نص كتبته من قبل، مثل توقيعك، بدل التسجيل.

<p align="center"><img src="saghi-mac/dev/screenshots/recording-bar.png" width="260" alt="شريط التسجيل: إلغاء، وموجة صوتك، وإنهاء"></p>

من صفحة **تفريغ ملف** في الشريط الجانبي تفرّغ ملفات الصوت والفيديو (WAV وMP3 وM4A وAAC وFLAC وOGG وMP4). تُعالج الملفات الطويلة على أجزاء آمنة ويُحفظ التقدم، فإذا توقفت المهمة تكمل من حيث توقفت. يمكنك التصدير كنص عادي أو SRT أو WebVTT.

صفحة **السجل** تحفظ ما أمليته. يمكنك البحث فيه، ونسخ نص، وتصديره كملف نصي، وحذف نص واحد، أو مسح السجل كله من الإعدادات ثم التطبيق. ويمكن للإعدادات أيضًا حذف النصوص الأقدم من 7 أو 30 أو 90 يومًا تلقائيًا.

### أيقونة شريط القوائم

أيقونة الموجة حقت صاغي تجلس في شريط القوائم. وأنت تملي تتحرك الموجة، ولما صاغي يكتب تكمّل حركتها، وبعدها ترجع ثابتة. افتح نافذة صاغي من أيقونته في شريط القوائم.

لصاغي أصوات خفيفة خاصة به عند بدء التسجيل وإيقافه وإلغائه (يمكنك إطفاؤها).

### النافذة

- **الرئيسية:** الوقت الموفّر، وعدد الكلمات، ومدة الكلام، وتذكير باختصارك.
- **الاجتماعات:** استورد تسجيل اجتماع (من المذكرات الصوتية أو أي ملف صوت، أو اسحبه للنافذة). صاغي يكتب النص على جهازك، واضغط على أي سطر لتصحيحه. زر **اكتب المحضر** يطلب من نموذج محلي (Gemma 4 عبر [Ollama](https://ollama.com)، يُثبّت لحاله) ملخصًا وقرارات ومهام، كل بند مربوط بوقته في التسجيل. وتقدر تصدّره ملف Markdown أو صفحة ويب.
- **تفريغ ملف:** حوّل أي ملف صوت إلى نص.
- **السجل:** كل ما أمليته، مع البحث.
- **القاموس:** كلمات تبغى صاغي يكتبها دائمًا بطريقتك. إذا صحّحت كلمة في اجتماع تطلع هنا كاقتراح، تعتمدها مرة وتتطبق في كل مكان.
- **الإعدادات** مقسمة إلى **الإملاء** (زر الإملاء، الضغط مرة يبدأ ويوقف، الميكروفون وفحصه، اللغة، الأصوات، اللصق التلقائي، الميزات الإضافية)، و**النص** (مستوى التنظيف، وإعادة الصياغة الاختيارية)، و**النماذج** (نموذج الكلام: **صاغي السريع** وهو الافتراضي، حوالي 3 ثواني لكل دقيقة كلام، أو **صاغي الكامل** الأقرب للنموذج الأصلي، حوالي 4 ثواني؛ كلاهما نسخة GGUF مضغوطة Q6_K وQ8_0؛ والنموذج المحلي اللي يكتب المحضر)، و**التطبيق** (التشغيل عند بدء الجهاز، الخط، السجل، التحديثات، إنهاء صاغي). `Cmd+,` يفتح الإعدادات.

في الشريط الجانبي نقطة زرقاء **محلي، بدون إنترنت** ونقطة خضراء **جاهز للإملاء**. إغلاق النافذة يخفيها فقط، ويبقى صاغي شغّال في شريط القوائم. ولا توجد أيقونة في الـ Dock.

بياناتك في `~/Library/Application Support/Saghi/`. واجهة API محلية تعمل على `127.0.0.1:17865` فقط، ولا تستمع لأي اتصال من الشبكة. كل المسارات ما عدا `/api/health` تحتاج الترويسة `Authorization: Bearer <token>`، والرمز في `~/Library/Application Support/Saghi/api_token` (أو نفّذ `python -m saghi.cli token`، وأضف `--rotate` لتغييره).

## حل المشكلات

- **الاختصار ما يشتغل:** فعّل Saghi في Input Monitoring، ثم أعد تشغيل صاغي.
- **زر Fn يفتح الرموز التعبيرية أو يغيّر اللغة:** اضبط **Press Globe key to** على **Do Nothing** من System Settings ثم Keyboard.
- **يبدأ صاغي وتطبيق إملاء ثاني مع بعض:** تطبيقان يستخدمان نفس الزر. أقفل الثاني، أو اختر زرًا ثانيًا لصاغي.
- **النص ما ينلصق:** فعّل Saghi في Accessibility. النص يبقى في الحافظة، فتقدر تلصقه بـ Cmd+V.
- **ما يسمع صوتك:** فعّل Saghi في Microphone، واختر الميكروفون الصحيح من الإعدادات ثم الإملاء.
- **مشكلة ثانية:** افتح [Issue](https://github.com/alpha2xyz/Saghi-mac/issues) أو اسأل في [Discussions](https://github.com/alpha2xyz/Saghi-mac/discussions).

## التحديث

من الإصدار 0.2.0 وما بعده: افتح **الإعدادات** ثم **التطبيق** ثم **التحقق من التحديثات**. إذا وُجد إصدار أحدث اضغط **تحديث الآن**:

- في الغالب يتغير كود صاغي فقط، فينزّل التطبيق ملفًا صغيرًا (بضعة MB)، ويتحقق منه، ويثبّته، ثم يطلب إعادة تشغيل صاغي.
- إذا غيّر الإصدار مكتبات التطبيق، يُغلق صاغي ويفتح المثبّت الكامل في Terminal ليحدّث كل شيء تلقائيًا (تنزيل حوالي 4.8 GB).

كل ملف يُنزَّل يُتحقق منه بملف SHA256SUMS الخاص بالإصدار قبل استخدامه. لا يتصل صاغي بـ GitHub إلا عند ضغط الزر، أو مرة في اليوم إذا فعّلت **التحقق من التحديثات تلقائيًا** (مُطفأ افتراضيًا). ولا يثبّت أي تحديث دون موافقتك.

الإصدار 0.1.0 لا يحتوي زر التحديث: ثبّت الإصدار 0.2.0 مرة واحدة بالمثبّت كما في قسم التثبيت.

## البناء من المصدر والمساهمة

راجع [docs/BUILDING.md](docs/BUILDING.md). المساهمات مرحّب بها: افتح Issue للمشكلة أو الفكرة، أو أرسل Pull Request.

## حقوق ونسبة

- **صاغي** هو تطبيق Windows الأصلي من **أسلس AI** بالتعاون مع **جندي**: https://asls-ai.auraspectrum.sa/saghi/
- نموذج التعرف على الكلام **cohere-transcribe-2.0** من **Cohere Labs** (رخصة Apache 2.0): https://huggingface.co/CohereLabs/cohere-transcribe-2.0
- المكونات المفتوحة الأخرى مذكورة في [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md).

**Saghi-mac نسخة Mac مستقلة ومجانية من المجتمع. ليست التطبيق الرسمي، وليست مرتبطة بأسلس AI أو معتمدة منها.**

## الرخصة

MIT. راجع [LICENSE](LICENSE). للنموذج والمكتبات الخارجية رخصها الخاصة.

</div>

---

<p align="center"><img src="saghi-mac/packaging/icon/saghi-icon-1024.png" width="160" alt="Saghi-mac icon"></p>

<a id="saghi-mac-english"></a>
# Saghi-mac (English)

Free Arabic voice typing for Apple-silicon Macs. It runs fully offline, on your Mac. Your voice never leaves the device.

Tap your shortcut, speak Arabic, tap it again. Saghi-mac turns your speech into clean text and pastes it where you were typing. It lives in a small menu-bar icon: no window in the way.

<p align="center">
<img src="saghi-mac/dev/screenshots/menubar-recording.gif" width="200" alt="The menu-bar icon while Saghi listens">
</p>

![Saghi-mac home window](saghi-mac/dev/screenshots/window-home.png)

## Why Saghi

- **Works offline:** all transcription runs on your Mac. Internet is needed only to install.
- **Your voice never leaves the device:** no cloud, no account, no server.
- **Fast:** the default Fast model writes a minute of speech in about 3 seconds.
- **Local file and meeting transcription:** audio and video files, plus meeting minutes from a local model; export text, SRT or WebVTT.
- **Saudi dialect and MSA:** measured accuracy is in [docs/TRANSCRIBE2_EVAL.md](docs/TRANSCRIBE2_EVAL.md).

**Why a ~4.8 GB download?** The whole speech model is installed on your Mac; that is what lets it work offline and keep your voice local.

▶️ [Watch the 12-second demo](docs/assets/saghi-demo-apple-12s.mp4)

## Quick start

1. Download `Install-Saghi-mac.zip` from the [latest release](https://github.com/alpha2xyz/Saghi-mac/releases/latest).
2. Run the installer (details in [Install](#install)).
3. Press **Control + Command**, speak, press it again.

## Requirements

- A Mac with Apple silicon (M1 or newer). Intel Macs are not supported.
- macOS 13 (Ventura) or newer.
- About 11 GB of free disk space while installing (the app takes about 5 GB afterwards).
- 8 GB of RAM or more is recommended.

## Install

1. Open the latest release: https://github.com/alpha2xyz/Saghi-mac/releases/latest
2. Download `Install-Saghi-mac.zip` from the release assets, then double-click it to unzip. You get `Install-Saghi-mac.command`.
3. Double-click it. The first time, macOS Gatekeeper will block it because it is not signed:
   - macOS 15 (Sequoia) or newer: double-click the file, then open System Settings, Privacy & Security, scroll down and click **Open Anyway**, then confirm.
   - macOS 13 or 14: Control-click the file, choose **Open**, then click **Open** again.
   - If macOS says the file "could not be executed because you do not have appropriate access privileges", open Terminal and run: `bash ~/Downloads/Install-Saghi-mac.command`
4. The installer downloads the app (about 4.8 GB, in 3 parts), checks it, and installs Saghi to `~/Applications/Saghi.app`. It needs an internet connection only for this step. No admin password is needed.
5. It asks if you want Saghi to start at login (default: no).

To install a specific version, run the installer with `SAGHI_RELEASE_TAG=v0.1.0`.

## Permissions

macOS asks for these the first time you use each feature (System Settings, Privacy & Security):

| Permission | Why |
|---|---|
| Microphone | To record your voice. |
| Input Monitoring | To detect the global shortcut from any app. |
| Accessibility | To paste the text into the active app, and to keep a one-key shortcut (like §) from also typing its character. |

Look for **Saghi** in each list and switch it on. If you see `python3.12` instead, switch that one on.

## Usage

> **New:** choosing the dictation key (Fn or the mic key) and the extras arrive with the release after 0.4.0.

1. Click into any text field: browser, Notes, WhatsApp, Word, anything.
2. Tap the shortcut once and speak. The default is **Control + Command**. Tap it again when you are done: the text is cleaned (hesitation sounds removed) and pasted, and it is also kept on the clipboard.
3. Or hold the shortcut while you speak and let go to finish, if you prefer push-to-talk.
4. Press **Esc** at any time to throw the recording away.

**Choose the dictation key.** In Settings, Dictation, **dictation key** (زر الإملاء). One key works at a time:

- **Fn** alone. Fn together with any other key stays as it is. Tell macOS to leave the key alone: in System Settings, Keyboard, set **Press Globe key to** to **Do Nothing**.
- **The mic key (F5)** alone, instead of Apple dictation and Siri. Fn+F5 stays F5, and the key goes back to normal when you quit Saghi.
- **Your own shortcut:** click the shortcut box and press the key or keys you want: one key (for example **§**, or the right **Option** key alone), two modifiers, or a modifier plus a key (for example **Command + Space**). A one-key shortcut that normally types a character is kept from typing while Saghi uses it. Tap-to-toggle can be switched off if you only want hold-to-talk.

### Extras

All off at first, each with its own switch under **Settings, Dictation, extras** (ميزات إضافية), and all offline:

- **Live typing:** your words appear at the cursor while you speak and are corrected when you finish. It needs **auto-paste**. If you move the cursor while speaking it stops, and the full text stays on the clipboard. In apps that do not support it, the whole text is pasted at the end.
- **Recording bar:** a small bar that floats near the bottom of the screen while you record, with a cancel and a finish button.
- **Mute while dictating:** mutes the Mac while you record and brings the sound back afterwards.
- **Saved text on a double tap:** tap the dictation key twice quickly to paste a text you wrote beforehand, such as your signature, instead of recording.

<p align="center"><img src="saghi-mac/dev/screenshots/recording-bar.png" width="260" alt="The recording bar: cancel, your voice as a waveform, finish"></p>

![Saghi-mac extras](saghi-mac/dev/screenshots/window-settings-extras.png)

Open **File transcription** (تفريغ ملف) in the sidebar to transcribe audio or video files (WAV, MP3, M4A, AAC, FLAC, OGG, MP4). Long files are processed in safe chunks and progress is saved, so a stopped job resumes where it left off. You can export plain text, SRT or WebVTT.

The **History** page keeps what you dictated. You can search it, copy, export an entry as a text file, delete one entry, or clear everything from Settings, App. Settings can also delete entries older than 7, 30 or 90 days automatically.

### The menu-bar icon

Saghi's waveform icon sits in the menu bar. While you dictate the waveform moves; while Saghi writes it keeps moving; then it goes still again. Open Saghi's window from the menu-bar icon.

Saghi plays soft sounds when recording starts, stops, or is thrown away (you can turn them off): a short rising ding to start and a warm two-note chime to stop.

### The window

![Saghi-mac settings](saghi-mac/dev/screenshots/window-settings-dictation.png)

- **Home:** time saved, words dictated and time spoken, and a reminder of your shortcut.
- **Meetings:** import a meeting recording (Voice Memos or any audio file, or drag it in). Saghi writes the transcript on your Mac; tap a line to correct it. **Write minutes** asks a local model (Gemma 4 through [Ollama](https://ollama.com), installed separately) for a summary, decisions and tasks, each linked to its moment in the recording. Export as Markdown or a web page.
- **File transcription:** turn any audio file into text.
- **History:** everything you dictated, searchable.
- **Dictionary:** words Saghi should always write your way. When you correct a word in a meeting, it shows up here as a suggestion; approve it once and it applies everywhere.
- **Settings,** split into **Dictation** (dictation key, tap-to-toggle, microphone and its test, language, sounds, auto-paste, extras), **Text** (clean-up level, optional rewrite), **Models** (the speech model: **Saghi Fast**, the default, about 3 seconds per minute of speech, or **Saghi Full**, closer to the original model, about 4 seconds; both are GGUF quantizations, Q6_K and Q8_0; and the local model that writes minutes) and **App** (launch at login, font, history, updates, quit). `Cmd+,` opens Settings.

![Saghi-mac meeting minutes](saghi-mac/dev/screenshots/window-meeting.png)

The sidebar shows a blue **Local, no internet** dot and a green **Ready to dictate** dot. Closing the window only hides it; Saghi keeps running in the menu bar. There is no Dock icon.

Your data lives in `~/Library/Application Support/Saghi/`. A local API listens on `127.0.0.1:17865` only, never on the network. Every route except `/api/health` needs `Authorization: Bearer <token>`; the token is in `~/Library/Application Support/Saghi/api_token` (or run `python -m saghi.cli token`, add `--rotate` to replace it).

## Troubleshooting

- **The shortcut does nothing:** switch Saghi on in Input Monitoring, then restart Saghi.
- **Fn opens the emoji picker or changes the language:** set **Press Globe key to** to **Do Nothing** in System Settings, Keyboard.
- **Saghi and another dictation app start together:** both use the same key. Quit the other app, or choose another key for Saghi.
- **The text is not pasted:** switch Saghi on in Accessibility. The text is still on the clipboard: press Cmd+V.
- **Saghi does not hear you:** switch Saghi on in Microphone and pick the right microphone in Settings, Dictation.
- **Anything else:** open an [issue](https://github.com/alpha2xyz/Saghi-mac/issues) or ask in [Discussions](https://github.com/alpha2xyz/Saghi-mac/discussions).

## Updating

From version 0.2.0 on, open **Settings, App**, then **Check for updates**. If a newer release exists, click **Update now**:

- Usually only Saghi's own code changed. The app downloads a small file (a few MB), checks it, installs it, and asks you to restart Saghi.
- If a release changes the app's libraries, Saghi quits and opens the full installer in Terminal, which updates everything by itself (about 4.8 GB download).

Every download is checked against the release's SHA256SUMS before it is used. Saghi only contacts GitHub when you click the button, or once a day if you turn on **Check for updates automatically** (off by default). It never installs an update without your click.

Version 0.1.0 has no update button: install 0.2.0 once with the installer, as in [Install](#install).

## Build from source and contributing

See [docs/BUILDING.md](docs/BUILDING.md). Contributions are welcome: open an issue for a bug or idea, or send a pull request.

## Credits

- **Saghi (صاغي)** is the original Windows app by **أسلس AI** in collaboration with **جندي**: https://asls-ai.auraspectrum.sa/saghi/
- The speech model is **cohere-transcribe-2.0** by **Cohere Labs** (Apache 2.0): https://huggingface.co/CohereLabs/cohere-transcribe-2.0 , run as Q6_K (Fast) and Q8_0 (Full) GGUF files ([handy-computer](https://huggingface.co/handy-computer/cohere-transcribe-2.0-gguf), Apache 2.0) by [transcribe.cpp](https://github.com/handy-computer/transcribe.cpp) (MIT).
- Other open-source components are listed in [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md).

**Saghi-mac is an independent, free, community Mac version. It is not the official app and is not affiliated with or endorsed by أسلس AI.**

## License

MIT. See [LICENSE](LICENSE). The model and third-party libraries keep their own licenses.
