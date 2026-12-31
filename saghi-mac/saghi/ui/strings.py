"""
All user-visible Arabic strings for the GUI, as constants in one module
(so a future localization pass has a single place to work from -- per the
Phase 4 task's explicit "future localization" note).

MIXED-TEXT RULE: whenever an Arabic string embeds a Latin-script token
(a device name, "CPU"/"MPS", a filename) mid-sentence, the Latin run must
be isolated with Unicode bidi-isolate characters (LRI/PDI) so it renders
correctly in an RTL layout -- otherwise punctuation/spacing around the
Latin run can visually flip. This bug typically only shows up at narrow
widths, so it's handled here up front rather than discovered later. See
`isolate_ltr()`.
"""

from __future__ import annotations

# U+2066 LEFT-TO-RIGHT ISOLATE / U+2069 POP DIRECTIONAL ISOLATE -- wraps an
# embedded LTR run (device names, filenames, "CPU"/"MPS") inside RTL text
# so the bidi algorithm treats it as one opaque LTR unit and never lets
# neighboring Arabic punctuation/spacing get reordered around it. Preferred
# over a bare LRM mark for multi-character/multi-word runs.
_LRI = "⁦"
_PDI = "⁩"


def isolate_ltr(text: str) -> str:
    """Wrap an embedded Latin-script run so it renders correctly inside RTL text."""
    return f"{_LRI}{text}{_PDI}"


# ---- app-wide ---------------------------------------------------------

APP_TITLE = "صاغي"


def version_label(version: str) -> str:
    if version == "0.0.0":  # source checkout, see saghi/__init__.py
        return "نسخة التطوير"
    return f"الإصدار {isolate_ltr(version)}"


CANCEL = "إلغاء"
DELETE = "حذف"

# ---- tray ---------------------------------------------------------------

TRAY_OPEN = "فتح إعدادات صاغي"
TRAY_QUIT = "إنهاء"
TRAY_RESTART = "إعادة تشغيل صاغي"
TRAY_ENGINE_PREFIX = "المحرك: "

# ---- engine status (shared by the tray menu line and the header chip) ---

ENGINE_COLD = "جاهز للإملاء"  # the model loads on the first dictation; nothing to wait for
ENGINE_LOADING = "يجهّز نموذج الكلام…"
ENGINE_READY_SUFFIX = "جاهز للإملاء"


def engine_ready_label(device: str) -> str:
    """Just 'جاهز': the compute device (CPU / MPS / Metal) means nothing to the user."""
    return ENGINE_READY_SUFFIX


def format_engine_status(state: str, device: str) -> str:
    """state: 'cold' | 'loading' | 'ready' (see ui/engine_status.py's STATE_* constants)."""
    if state == "loading":
        return ENGINE_LOADING
    if state == "ready":
        return engine_ready_label(device)
    return ENGINE_COLD


def format_tray_engine_line(state: str, device: str) -> str:
    return TRAY_ENGINE_PREFIX + format_engine_status(state, device)


# ---- sidebar navigation ---------------------------------------------------

NAV_HOME = "الرئيسية"
NAV_HISTORY = "السجل"
NAV_FILEJOB = "تفريغ ملف"
NAV_MEETINGS = "الاجتماعات"
NAV_VOCABULARY = "القاموس"
NAV_MODELS = "النماذج"
NAV_SETTINGS = "الإعدادات"

LOCAL_CHIP = "محلي، بدون إنترنت"
SIDEBAR_TOGGLE_TIP = "إظهار أو إخفاء القائمة الجانبية"

# ---- history page -------------------------------------------------------

HISTORY_SEARCH_PLACEHOLDER = "ابحث في السجل…"
HISTORY_COPY_BUTTON = "نسخ"
HISTORY_RAW_TOGGLE = "النص الخام"
HISTORY_EMPTY = "لا يوجد سجل بعد"
HISTORY_EMPTY_HINT = "اضغط الاختصار مطوّلًا وتكلّم، وسيظهر ما تكتبه هنا."
HISTORY_NO_RESULTS = "لا توجد نتائج مطابقة"
HISTORY_DELETE_BUTTON = "حذف هذا النص"
HISTORY_EXPORT_BUTTON = "تصدير…"
HISTORY_EXPORT_FILTER = "Text (*.txt)"
HISTORY_CONFIRM_DELETE_TITLE = "حذف هذا النص؟"
HISTORY_CONFIRM_DELETE_TEXT = "سيُحذف من السجل نهائيًا ولا يمكن استرجاعه."

HISTORY_RETRY_BUTTON = "أعد التفريغ"
HISTORY_RETRY_RUNNING = "جارٍ التفريغ…"
HISTORY_RETRY_SOURCE_LABEL = "إعادة تفريغ"
HISTORY_RETRY_NO_RECORDING = "ما فيه تسجيل محفوظ لهذا النص"
HISTORY_RETRY_TOO_LONG = "التسجيل أطول من 5 دقائق"
HISTORY_RETRY_BUSY = "انتظر لين يخلص الإملاء الحالي"
HISTORY_RETRY_SAME = "طلع نفس النص، ما أضفنا شيء"
HISTORY_RETRY_EMPTY = "ما طلع نص من التسجيل"
HISTORY_RETRY_FAILED = "ما قدرنا نفرّغ التسجيل، جرّب مرة ثانية"

HISTORY_SOURCE_LABELS = {
    "dictation": "إملاء",
    "filejob": "تفريغ ملف",
    "api": isolate_ltr("API"),
    "cli": "سطر الأوامر",
    "retry": HISTORY_RETRY_SOURCE_LABEL,
}


def history_source_label(source: str) -> str:
    return HISTORY_SOURCE_LABELS.get(source or "", isolate_ltr(source or "—"))


def history_meta(entry: dict) -> str:
    """One line of details under an entry: source · duration · language · cleanup."""
    parts = [history_source_label(entry.get("source", ""))]
    duration = entry.get("duration_s")
    if isinstance(duration, (int, float)) and duration > 0:
        parts.append(f"المدة {_format_duration(duration)}")
    lang = LANGUAGE_LABELS.get(entry.get("language", ""))
    if lang:
        parts.append(lang)
    cleanup = CLEANUP_LEVEL_LABELS.get(entry.get("cleanup_level", ""))
    if cleanup:
        parts.append(f"التنظيف: {cleanup}")
    return "  ·  ".join(parts)

# ---- file transcription page ---------------------------------------------

FILEJOB_PICK_BUTTON = "اختيار ملف"
FILEJOB_DROP_TITLE = "اسحب ملف صوت أو فيديو إلى هنا"
FILEJOB_DROP_HINT = "أو اختره من جهازك"
FILEJOB_FORMATS = isolate_ltr("WAV · MP3 · M4A · AAC · FLAC · OGG · MP4")
FILEJOB_CHANGE_FILE = "اختيار ملف آخر"
FILEJOB_OPTIONS_TITLE = "خيارات التفريغ"
FILEJOB_PROGRESS_TITLE = "التقدّم"
FILEJOB_RESULT_TITLE = "النص"
FILEJOB_TIMESTAMPS_HINT = "يضيف وقت بداية كل مقطع إلى النص"
FILEJOB_NO_FILE_PICKED = "لم يتم اختيار ملف بعد"
FILEJOB_LANGUAGE_LABEL = "اللغة"
FILEJOB_CLEANUP_LABEL = "مستوى التنظيف"
FILEJOB_TIMESTAMPS_LABEL = "إضافة التوقيت"
FILEJOB_START_BUTTON = "ابدأ التفريغ"
FILEJOB_CANCEL_BUTTON = "إلغاء"
FILEJOB_RESUME_NOTICE = "سيتم الاستكمال من آخر جزء محفوظ"
FILEJOB_OPEN_FOLDER = "فتح مجلد المخرجات"
FILEJOB_COPY_TEXT = "نسخ النص"
FILEJOB_ELAPSED_LABEL = "الوقت المنقضي"
FILEJOB_ETA_LABEL = "الوقت المتبقي التقريبي"
FILEJOB_ERROR_PREFIX = "تعذر التفريغ: "
FILEJOB_CANCELLED_NOTICE = "تم إلغاء العملية بعد آخر جزء مكتمل. يمكن إكمالها لاحقًا باختيار الملف نفسه."


def filejob_file_size(size_bytes: int) -> str:
    """A human file size, e.g. '178.7 MB' (isolated: Latin digits + unit inside RTL text)."""
    if size_bytes >= 1024 ** 3:
        size = f"{size_bytes / 1024 ** 3:.1f} GB"
    else:
        size = f"{max(size_bytes, 0) / 1024 ** 2:.1f} MB"
    return isolate_ltr(size)


def filejob_chunk_progress(done: int, total: int) -> str:
    return f"الجزء {done} من {total}"


def filejob_elapsed_text(elapsed_s: float) -> str:
    return f"{FILEJOB_ELAPSED_LABEL}: {_format_duration(elapsed_s)}"


def filejob_eta_text(eta_s) -> str:
    if eta_s is None:
        return f"{FILEJOB_ETA_LABEL}: —"
    return f"{FILEJOB_ETA_LABEL}: {_format_duration(eta_s)}"


def _format_duration(seconds: float) -> str:
    seconds = max(0, int(round(seconds)))
    minutes, secs = divmod(seconds, 60)
    hours, minutes = divmod(minutes, 60)
    if hours:
        return isolate_ltr(f"{hours}:{minutes:02d}:{secs:02d}")
    return isolate_ltr(f"{minutes}:{secs:02d}")


# ---- settings page --------------------------------------------------------

SETTINGS_HOTKEY_LABEL = "الاختصار"
SETTINGS_MIC_LABEL = "الميكروفون"
SETTINGS_CLEANUP_LABEL = "مستوى التنظيف"
SETTINGS_LANGUAGE_LABEL = "لغة التفريغ"
SETTINGS_AUTOPASTE_LABEL = "اللصق التلقائي"
SETTINGS_SAVE_RECORDINGS_LABEL = "حفظ التسجيلات"
SETTINGS_LAUNCH_AT_LOGIN_LABEL = "تشغيل عند بدء الجهاز"
SETTINGS_WAVEFORM_STYLE_LABEL = "شكل الموجة"
SETTINGS_WAVEFORM_COLOR_LABEL = "لون الموجة"

SETTINGS_SOUND_LABEL = "صوت التنبيه"
SETTINGS_GLASS_LABEL = "الشريط الجانبي الزجاجي"
SETTINGS_WAVEFORM_CUSTOM_COLOR = "لون مخصص…"

SETTINGS_SECTION_DICTATION = "الإملاء"
SETTINGS_SECTION_MIC = "الميكروفون"
SETTINGS_SECTION_INDICATOR = "مؤشر التسجيل"
SETTINGS_SECTION_GENERAL = "عام"
SETTINGS_SECTION_HISTORY = "السجل"
SETTINGS_SECTION_AI = "إعادة الصياغة بالذكاء الاصطناعي"
SETTINGS_SECTION_UPDATES = "التحديثات"
SETTINGS_SECTION_TEXT = "النص"
SETTINGS_SECTION_APP = "التطبيق"
SETTINGS_TAP_TOGGLE_LABEL = "الضغط مرة يبدأ ويوقف التسجيل"
SETTINGS_TAP_TOGGLE_HINT = "اضغط مرة للبدء ومرة أخرى للصق النص"
SETTINGS_QUIT_LABEL = "إنهاء صاغي"
SETTINGS_QUIT_HINT = "يوقف الإملاء ويغلق التطبيق"
SETTINGS_QUIT_BUTTON = "إنهاء صاغي"
SETTINGS_RESTART_LABEL = "إعادة تشغيل صاغي"
SETTINGS_RESTART_HINT = "إذا علق صاغي أو الميكروفون، يقفله ويفتحه من جديد"
SETTINGS_RESTART_BUTTON = "إعادة تشغيل"
SETTINGS_MIC_TEST_LABEL = "فحص الميكروفون"
SETTINGS_MIC_TEST_BUTTON = "افحص"
SETTINGS_MIC_TEST_HINT = "يسجل ثانيتين ويتأكد أن الصوت يوصل"
MIC_TEST_RUNNING = "جاري الفحص... تكلم"
MIC_TEST_OK = "🟢 الميكروفون شغال"
MIC_TEST_SILENT = "🟠 الميكروفون فتح بس ما وصل صوت"
MIC_TEST_STUCK = "🔴 الميكروفون ما استجاب: أعد تشغيل صاغي"
MIC_TEST_FAILED = "🔴 تعذر فتح الميكروفون"

# ---- home page -------------------------------------------------------------

HOME_STAT_SAVED = "الوقت الموفّر"
HOME_STAT_WORDS = "الكلمات"
HOME_STAT_SPOKEN = "مدة الكلام"
HOME_HOWTO_TITLE = "طريقة الاستخدام"
HOME_HOWTO_HOLD_AND_TAP = "اضغط مرة للبدء ومرة للصق، أو اضغط مطولًا وتكلم ثم ارفع"
HOME_HOWTO_HOLD_ONLY = "اضغط مطولًا وتكلم ثم ارفع"
HOME_HOWTO_ESC = "إلغاء التسجيل"
HOME_RECENT_TITLE = "آخر ما أمليته"
HOME_RECENT_COPY = "نسخ"
HOME_RECENT_COPIED = "تم النسخ"

def hotkey_symbols(hotkey: str) -> str:
    """'ctrl+alt' -> '⌃⌥', 'vk:49' -> 'Space' (the key-cap text on the Home page)."""
    from ..hotkey_labels import hotkey_label

    return hotkey_label(hotkey)


def format_duration(seconds: float) -> str:
    """Compact Arabic duration: '6 ث', '4 د', '1.2 س' (Western digits)."""
    seconds = max(0.0, float(seconds))
    if round(seconds) < 60:
        return f"{int(round(seconds))} ث"
    minutes = seconds / 60
    if round(minutes) < 60:
        return f"{int(round(minutes))} د"
    return f"{minutes / 60:.1f} س"

SETTINGS_HOTKEY_PROMPT = "اضغط الاختصار…"
SETTINGS_HOTKEY_MAX_TWO = "اختصار من مفتاحين كحد أقصى"
SETTINGS_HOTKEY_BARE_WARNING = "تنبيه: هذا الزر ما راح يكتب وأنت تستخدمه كاختصار"
SETTINGS_HOTKEY_RESET = "رجوع للافتراضي"
SETTINGS_HOTKEY_HINT = "اضغطه مرة للبدء ومرة للصق، أو مطوّلًا. Esc يلغي."

# ---- settings: optional extras (all off by default) -------------------

SETTINGS_SECTION_EXTRAS = "ميزات إضافية"
SETTINGS_FN_LABEL = f"زر {isolate_ltr('Fn')} للإملاء"
SETTINGS_FN_HINT = f"يشتغل زر {isolate_ltr('Fn')} لحاله، ويبقى اختصارك الأساسي شغال."


def _menu_name(name: str) -> str:
    """An English macOS menu name, kept on one line."""
    return isolate_ltr(name.replace(" ", "\u00a0"))


SETTINGS_FN_WARNING = (
    f"خل ماك ما يسوي شي مع هذا الزر: افتح {_menu_name('System Settings > Keyboard')} "
    f"واضبط {_menu_name('Press Globe key to')} على {_menu_name('Do Nothing')}."
)
SETTINGS_BAR_LABEL = "شريط التسجيل"
SETTINGS_BAR_HINT = "ينفتح من النوتش وقت التسجيل، وفيه زر للإلغاء وزر للإنهاء."
SETTINGS_MUTE_LABEL = "إسكات الأصوات وقت الإملاء"
SETTINGS_MUTE_HINT = "يكتم صوت الماك وأنت تسجّل، ويرجّعه بعدها."
SETTINGS_PASTE_LAST_LABEL = "لصق آخر إملاء"
SETTINGS_PASTE_LAST_HINT = "اختصار يلصق آخر نص أمليته مرة ثانية."
SETTINGS_PASTE_HOTKEY_LABEL = "اختصار اللصق"
SETTINGS_PASTE_CONFLICT = "يتعارض مع اختصار الإملاء. اختر اختصارًا ثانيًا."
SETTINGS_PASTE_RESERVED = "هذا الاختصار يستخدمه الماك. اختر غيره."
SETTINGS_HOTKEY_CONFLICT_PASTE = "يتعارض مع اختصار اللصق. اختر اختصارًا ثانيًا."
SETTINGS_RETRY_LABEL = "إعادة التفريغ من السجل"
SETTINGS_RETRY_HINT = f"تعيد تفريغ التسجيل بالعربي أو الإنجليزي. تحتاج «{SETTINGS_SAVE_RECORDINGS_LABEL}» مفعّل."
SETTINGS_RECENT_LABEL = "آخر الإملاءات في الرئيسية"
SETTINGS_RECENT_HINT = "تشوف آخر ثلاث إملاءات، وتنسخ أي واحد بضغطة."
SETTINGS_LANGUAGE_HINT = "اللغة التي تتكلم بها"
SETTINGS_CLEANUP_HINT = "حذف كلمات التردد مثل «اممم» و«آه» من النص"
SETTINGS_AUTOPASTE_HINT = "يُلصق النص مباشرة حيث تكتب، ويبقى أيضًا في الحافظة"
SETTINGS_SOUND_HINT = "صوت خفيف عند بدء التسجيل وعند انتهاء الكتابة"
SETTINGS_MIC_HINT = "الجهاز الذي يُسجَّل منه صوتك"
MIC_DISCONNECTED_TEMPLATE = "{name} (غير متصل)"


def mic_disconnected_label(name: str) -> str:
    return MIC_DISCONNECTED_TEMPLATE.format(name=name)
SETTINGS_SAVE_RECORDINGS_HINT = "يحفظ ملف الصوت لكل إملاء على جهازك"
SETTINGS_WAVEFORM_STYLE_HINT = "شكل الموجة في المؤشر الصغير أسفل الشاشة أثناء التسجيل"
SETTINGS_LAUNCH_AT_LOGIN_HINT = "يعمل صاغي في الخلفية فور تسجيل الدخول إلى الجهاز"
SETTINGS_GLASS_HINT = "مظهر macOS الشفاف. يُطبَّق عند إعادة فتح صاغي"
SETTINGS_HISTORY_RETENTION_LABEL = "مدة الاحتفاظ بالسجل"
SETTINGS_HISTORY_RETENTION_HINT = "تُحذف النصوص الأقدم من هذه المدة تلقائيًا"
SETTINGS_HISTORY_CLEAR_LABEL = "مسح السجل"
SETTINGS_HISTORY_CLEAR_BUTTON = "مسح الكل…"
SETTINGS_HISTORY_CLEAR_CONFIRM_TITLE = "مسح السجل كله؟"
SETTINGS_HISTORY_CLEAR_CONFIRM_TEXT = "ستُحذف كل النصوص المحفوظة نهائيًا ولا يمكن استرجاعها."
SETTINGS_OPENROUTER_ENABLED_HINT = f"بعد التفريغ يُرسَل النص إلى {isolate_ltr('OpenRouter')} لإعادة صياغته، ويحتاج اتصالًا بالإنترنت"
SETTINGS_VERSION_LABEL = "الإصدار الحالي"
SETTINGS_CHECK_UPDATES_BUTTON = "التحقق من التحديثات"
SETTINGS_AUTO_UPDATE_LABEL = "التحقق من التحديثات تلقائيًا"
SETTINGS_AUTO_UPDATE_HINT = "مرة في اليوم، وينبّهك فقط دون أن يثبّت شيئًا"

HISTORY_RETENTION_LABELS = {
    0: "للأبد",
    7: f"{isolate_ltr('7')} أيام",
    30: f"{isolate_ltr('30')} يومًا",
    90: f"{isolate_ltr('90')} يومًا",
}


SETTINGS_HISTORY_PRUNE_CONFIRM_TITLE = "حذف النصوص الأقدم؟"


def history_prune_confirm_text(count: int) -> str:
    return f"يوجد {isolate_ltr(str(count))} من النصوص أقدم من هذه المدة، وستُحذف الآن نهائيًا."


def history_count_text(count: int) -> str:
    return f"عدد النصوص المحفوظة: {isolate_ltr(str(count))}"


MIC_DEFAULT = "ميكروفون الجهاز (الموصى به)"

WAVEFORM_STYLE_LABELS = {
    "bars": "أعمدة",
    "line": "موجة خطية",
    "dots": "نقاط",
    "pulse": "نبض",
}

CLEANUP_LEVEL_LABELS = {
    "none": "بدون",
    "light": "خفيف",
    "medium": "متوسط",
}

LANGUAGE_LABELS = {
    "ar": "العربية",
    "en": "الإنجليزية",
}

HOTKEY_LABELS = {
    "ctrl+cmd": isolate_ltr("Control ⌃ + Command ⌘"),
    "alt+cmd": isolate_ltr("Option ⌥ + Command ⌘"),
    "shift+cmd": isolate_ltr("Shift ⇧ + Command ⌘"),
    "ctrl+alt": isolate_ltr("Control ⌃ + Option ⌥"),
    "ctrl+shift": isolate_ltr("Control ⌃ + Shift ⇧"),
}

# ---- OpenRouter rephrase (Phase 6) -----------------------------------------

SETTINGS_OPENROUTER_ENABLED_LABEL = "إعادة الصياغة بعد التفريغ"
SETTINGS_OPENROUTER_MODEL_LABEL = "معرّف النموذج"
SETTINGS_OPENROUTER_MODEL_PLACEHOLDER = isolate_ltr("google/gemini-3.1-flash-lite")
SETTINGS_OPENROUTER_KEY_LABEL = "مفتاح OpenRouter"
SETTINGS_OPENROUTER_KEY_SAVED_PLACEHOLDER = "●●●● (محفوظ)"
SETTINGS_OPENROUTER_KEY_EMPTY_PLACEHOLDER = "الصق المفتاح هنا"
SETTINGS_OPENROUTER_SAVE_BUTTON = "حفظ"
SETTINGS_OPENROUTER_DELETE_BUTTON = "حذف"
SETTINGS_OPENROUTER_INSTRUCTIONS_LABEL = "تعليمات الصياغة"
SETTINGS_OPENROUTER_TEST_BUTTON = "اختبار الاتصال"
SETTINGS_OPENROUTER_TEST_RUNNING = "جارٍ الاختبار…"
SETTINGS_OPENROUTER_TEST_SUCCESS = "الاتصال ناجح"
SETTINGS_OPENROUTER_TEST_FAILURE_PREFIX = "فشل الاختبار: "


def openrouter_test_failure(error: str) -> str:
    """error is a technical (Latin/English) message from openrouter.py -- isolate it per the mixed-text rule."""
    return SETTINGS_OPENROUTER_TEST_FAILURE_PREFIX + isolate_ltr(error)


# ---- live dictation (Phase 5) ---------------------------------------------

# Recording indicator (ui/notch.py). No text is shown during
# the recording state itself -- just the live waveform, per README_AR.md
# ("مؤشر صغير جدًا... موجة حقيقية"). Text only appears in the processing/
# error states below.
INDICATOR_PROCESSING = "جارٍ المعالجة…"
INDICATOR_LOADING_MODEL = "جارٍ تحميل النموذج…"
INDICATOR_ERROR_MIC = "تعذر الوصول إلى الميكروفون"
# The mic never answered (a stuck audio driver): only a restart clears it.
INDICATOR_ERROR_MIC_STUCK = "الميكروفون ما استجاب: أعد تشغيل صاغي"
# The Mac's own mic delivered pure silence: macOS is withholding the
# Microphone permission from Saghi.
INDICATOR_ERROR_MIC_PERMISSION = "إذن الميكروفون ناقص: فعّل صاغي من إعدادات النظام > الخصوصية والأمان > الميكروفون"
# The mic chosen in Settings delivered pure silence (e.g. an iPhone
# Continuity mic that isn't streaming): name it, so the fix is obvious.
INDICATOR_ERROR_MIC_SILENT_TEMPLATE = "«{name}» لا يرسل صوتًا"


def mic_silent_text(name: str) -> str:
    return INDICATOR_ERROR_MIC_SILENT_TEMPLATE.format(name=name)
INDICATOR_ERROR_GENERIC = "تعذّر الإملاء"

# Tray menu toggle -- "Enable dictation" (checkable, default on per the task spec).
TRAY_DICTATION_TOGGLE = "تفعيل الإملاء"

# ---- notch island (ui/notch.py) + menu-bar status ----------------

PILL_READY = "جاهز"
PILL_LOADING = "جارٍ تحميل النموذج"
PILL_DISABLED = "الإملاء متوقف"
PILL_TOOLTIP = "اضغط لفتح صاغي، واسحب لتغيير المكان"
PILL_MENU_OPEN = "فتح صاغي"
PILL_MENU_PLACE = "مكان التبويب"
PILL_PLACE_BOTTOM = "أسفل الشاشة بالنص"
PILL_PLACE_TOP = "أعلى الشاشة تحت النوتش"
PILL_MENU_HIDE = "إخفاء التبويب وقت الراحة"

TRAY_SHOW_PILL = "إظهار التبويب العائم دائمًا"

STATUS_LINES = {
    "ready": "صاغي جاهز",
    "recording": "صاغي يستمع إليك",
    "processing": "جارٍ تحويل كلامك إلى نص",
    "loading": "جارٍ تحميل النموذج",
    "error": "تعذّر الإملاء",
    "disabled": "الإملاء متوقف",
}


def status_line(state: str, message: str = "") -> str:
    """Top line of the menu-bar menu / its tooltip, e.g. 'صاغي جاهز'."""
    if state == "error" and message:
        return message
    return STATUS_LINES.get(state, STATUS_LINES["ready"])


def hotkey_hint(hotkey: str) -> str:
    """'اضغط Control ⌃ + Command ⌘ مطولًا للإملاء' for the menu-bar menu."""
    label = HOTKEY_LABELS.get(hotkey) or isolate_ltr(hotkey_symbols(hotkey) or hotkey_symbols("ctrl+cmd"))
    return f"اضغط {label} مطولًا للإملاء"


SETTINGS_PILL_LABEL = "التبويب العائم"
SETTINGS_PILL_HINT = "كبسولة صغيرة تبيّن حالة صاغي، تسحبها لأي مكان وتضغطها لفتح صاغي"
SETTINGS_PILL_RESET = "إرجاعه لمكانه"

PILL_MODE_LABELS = {
    "always": "دائمًا ظاهر",
    "active": "أثناء الإملاء فقط",
}


# ---- updates (ui/update_dialog.py, tray) -------------------------------------

UPDATE_TITLE = "تحديث صاغي"
UPDATE_CHECKING = "جارٍ البحث عن إصدار جديد…"
UPDATE_UP_TO_DATE = "لديك أحدث إصدار"
UPDATE_NOW = "تحديث الآن"
UPDATE_LATER = "لاحقًا"
UPDATE_CLOSE = "إغلاق"
UPDATE_RETRY = "إعادة المحاولة"
UPDATE_DOWNLOADING = "جارٍ تنزيل التحديث والتحقق منه…"
UPDATE_INSTALLING = "جارٍ التثبيت…"
UPDATE_DONE_LIGHT = "تم تثبيت التحديث. أعد تشغيل صاغي ليبدأ الإصدار الجديد."
UPDATE_RESTART = "إعادة تشغيل صاغي"
UPDATE_NEEDS_FULL = (
    "هذا الإصدار يغيّر مكتبات التطبيق، فيحتاج المثبّت الكامل (تنزيل حوالي 4 GB). "
    "سيُغلق صاغي ويُفتح المثبّت في Terminal ليكمل التحديث تلقائيًا."
)
UPDATE_RUN_INSTALLER = "إغلاق صاغي وتشغيل المثبّت"
UPDATE_ERROR_PREFIX = "تعذّر التحديث: "
UPDATE_NOT_INSTALLED = "التحديث من داخل التطبيق يعمل في النسخة المثبّتة فقط. نزّل الإصدار الجديد من صفحة الإصدارات."
UPDATE_RELEASE_NOTES = "ما الجديد"
UPDATE_OPEN_PAGE = "صفحة الإصدار"

TRAY_CHECK_UPDATES = "التحقق من التحديثات…"
TRAY_UPDATE_AVAILABLE_TITLE = "يتوفر تحديث لصاغي"


def update_available(version: str) -> str:
    return f"يتوفر إصدار جديد: {isolate_ltr(version)}"


def update_current(version: str) -> str:
    return f"إصدارك الحالي: {isolate_ltr(version)}"


def update_error(message: str) -> str:
    return UPDATE_ERROR_PREFIX + isolate_ltr(message)


def tray_update_available_message(version: str) -> str:
    return f"الإصدار {isolate_ltr(version)} جاهز. افتح الإعدادات للتحديث."


# ---- meetings page --------------------------------------------------------

MEETINGS_IMPORT_BUTTON = "استيراد تسجيل"
MEETINGS_IMPORT_DIALOG = "اختر تسجيل الاجتماع"
MEETINGS_IMPORT_FILTER = "Audio (*.wav *.mp3 *.m4a *.aac *.flac *.ogg *.mp4 *.caf *.mov *.aiff)"
MEETINGS_SEARCH_PLACEHOLDER = "ابحث في كل الاجتماعات…"
MEETINGS_EMPTY = "لا توجد اجتماعات بعد"
MEETINGS_NO_RESULTS = "لا توجد نتائج مطابقة"
MEETINGS_MINUTES_BUTTON = "اكتب المحضر"
MEETINGS_MINUTES_REDO = "أعد كتابة المحضر"
MEETINGS_MINUTES_WORKING = "يكتب المحضر على جهازك بالنموذج المحلي... قد يأخذ دقيقة"
MEETINGS_MINUTES_NO_MODEL = "لا يوجد نموذج لغوي محلي. ثبّت Ollama ونموذج Gemma 4 ثم أعد المحاولة"
MEETINGS_MINUTES_FAILED = "تعذّر كتابة المحضر. حاول مرة ثانية"
MEETINGS_MINUTES_EMPTY = "لم يجد النموذج بنودًا مدعومة بالنص"


def meetings_minutes_rejected(n: int) -> str:
    return f"حُذف {n} بند لأنه لا يوجد له دليل في النص"
MEETINGS_BACK = "رجوع إلى الاجتماعات"
MEETINGS_IMPORT_SHORT = "استيراد"
MEETINGS_EMPTY_HINT = "استورد تسجيلًا من المذكرات الصوتية أو أي ملف صوت، أو اسحبه إلى هنا."
MEETINGS_EXPORT_TIP = "تصدير الاجتماع"
MEETINGS_EXPORT_MD = "ملف Markdown…"
MEETINGS_EXPORT_HTML = "صفحة ويب (HTML)…"
MEETINGS_DELETE = "حذف الاجتماع"
MEETINGS_MINUTES_NONE_TITLE = "لا يوجد محضر بعد"
MEETINGS_MINUTES_NONE_YET = "اضغط «اكتب المحضر» ويكتبه النموذج المحلي على جهازك من نص الاجتماع."
MEETINGS_EDIT_HINT = "اضغط على أي سطر لتصحيحه. تصحيحاتك تظهر كاقتراحات في القاموس."
MEETINGS_TAB_SUMMARY = "الملخص"
MEETINGS_DAY_TODAY = "اليوم"
MEETINGS_DAY_YESTERDAY = "أمس"
MEETINGS_DAY_UNKNOWN = "بدون تاريخ"
MEETINGS_TAB_TRANSCRIPT = "النص"
MEETINGS_EXPORT_MD_FILTER = "Markdown (*.md)"
MEETINGS_EXPORT_HTML_FILTER = "HTML (*.html)"
MEETINGS_CONFIRM_DELETE_TITLE = "حذف هذا الاجتماع؟"
MEETINGS_CONFIRM_DELETE_TEXT = "سيُحذف الاجتماع ونصه نهائيًا ولا يمكن استرجاعه."
MEETINGS_EDIT_SAVE = "حفظ التصحيح"
MEETINGS_EDIT_CANCEL = "إلغاء"
MEETINGS_EDIT_RESET = "استرجاع النص الأصلي"
MEETINGS_FLAG_MARK = "⚑"
MEETINGS_FLAG_LABELS = {
    "repetition": "تكرار محتمل",
    "latin": "حروف لاتينية",
    "number": "يحتوي أرقامًا",
}
MEETINGS_STATUS_LABELS = {
    "pending": "في الانتظار",
    "transcribing": "جارٍ التفريغ",
    "done": "جاهز",
    "failed": "فشل",
}
MEETINGS_CANCEL_IMPORT = "إلغاء الاستيراد"
MEETINGS_IMPORTING = "جارٍ تفريغ الاجتماع"
MEETINGS_WAITING_DICTATION = "ينتظر انتهاء الإملاء…"
MEETINGS_IMPORT_ERROR_PREFIX = "تعذر استيراد التسجيل: "
MEETINGS_BUSY_DICTATION = "الإملاء يعمل الآن. حاول بعد انتهائه."
MEETINGS_BUSY_IMPORT = "هناك استيراد جارٍ."


def meetings_row_meta(date_text: str, duration_s: float, status: str) -> str:
    """Time and length; the state only when it is not the usual "done"."""
    parts = [date_text, format_duration(duration_s)]
    if status != "done":
        parts.append(MEETINGS_STATUS_LABELS.get(status, status))
    return "  ·  ".join(p for p in parts if p)


# ---- models page (Settings) -------------------------------------------------------

MODELS_TRANSCRIPTION = "التفريغ الصوتي"
MODELS_TRANSCRIPTION_HINT = "يُستخدم للإملاء واستيراد الاجتماعات وتفريغ الملفات. التغيير يسري من التسجيل القادم."
MODELS_FAST = "صاغي السريع"
MODELS_FAST_HINT = "دقيقة الكلام تنكتب في حوالي 3 ثواني · أخف على الجهاز"
MODELS_FULL = "صاغي الكامل"
MODELS_FULL_HINT = "أقرب للنموذج الأصلي · دقيقة الكلام في حوالي 4 ثواني"
MODELS_NO_TRANSCRIPTION = "لا يوجد نموذج تفريغ على هذا الجهاز."
MODELS_RESTART_NOTE = "يسري هذا الاختيار بعد إعادة تشغيل صاغي."
MODELS_RESTART_BUTTON = "أعد التشغيل الآن"
MODELS_MINUTES = "محضر الاجتماع"
MODELS_MINUTES_HINT = "نموذج محلي من Ollama يكتب المحضر على جهازك فقط."
MODELS_RECOMMENDED = "موصى به"
MODELS_LOADING = "جارٍ البحث عن النماذج…"
MODELS_OLLAMA_DOWN = "برنامج Ollama غير مشغّل. شغّله ثم اضغط زر التحديث."
MODELS_OLLAMA_EMPTY = "لا توجد نماذج في Ollama بعد."
MODELS_SAVED_MISSING = "النموذج الذي اخترته غير موجود حاليًا، فيُستخدم الموصى به."
MODELS_REFRESH_TIP = "تحديث قائمة النماذج"

# ---- dictionary page --------------------------------------------------------------

VOCAB_INTRO = (
    "القاموس يعلّم صاغي كتابة الأسماء والكلمات كما تريدها. "
    "إذا صحّحت كلمة في نص اجتماع يقترحها عليك هنا، وبعد اعتمادها يكتبها صحيحة من نفسه."
)
VOCAB_SUGGESTIONS = "اقتراحات من تصحيحاتك"
VOCAB_SUGGESTIONS_EMPTY = "لا توجد اقتراحات الآن. صحّح كلمة في نص أي اجتماع وسيظهر الاقتراح هنا."
VOCAB_APPROVE = "اعتمد"
VOCAB_DISMISS_TIP = "تجاهل هذا الاقتراح"
VOCAB_COMMON_WARNING = "كلمة شائعة: اعتمادها قد يغيّر كلامًا عاديًا."
VOCAB_SAME_WORD = "قد تكون نفس الكلمة: "
VOCAB_MINE = "كلماتي"
VOCAB_MINE_EMPTY = "لم تعتمد أي كلمة بعد."
VOCAB_ADD_PLACEHOLDER = "أضف كلمة بكتابتها الصحيحة"
VOCAB_ADD_HEARD_PLACEHOLDER = "كما تُكتب خطأً (اختياري)"
VOCAB_ADD = "أضف"
VOCAB_DELETE_TIP = "حذف من القاموس"


def vocab_instead_of(heard: str, hits: int = 0) -> str:
    """The line under a word: what Saghi wrote instead, and how often it was corrected."""
    text = f"بدل «{heard}»"
    if hits == 2:
        text += "  ·  صحّحتها مرتين"
    elif 3 <= hits <= 10:
        text += f"  ·  صحّحتها {hits} مرات"
    elif hits > 10:
        text += f"  ·  صحّحتها {hits} مرة"
    return text


def vocab_example(sentence: str) -> str:
    return f"من: «{sentence}»"
