# Saghi window: design spec

How the main window is laid out and why. Read this before adding a page or
moving a control. The interface is Arabic and right-to-left: "leading" below
means the right side of the window, "trailing" the left.

## References

- Apple Human Interface Guidelines: [Sidebars](https://developer.apple.com/design/human-interface-guidelines/sidebars),
  [Toolbars](https://developer.apple.com/design/human-interface-guidelines/toolbars),
  [Settings](https://developer.apple.com/design/human-interface-guidelines/settings),
  [Pull-down buttons](https://developer.apple.com/design/human-interface-guidelines/pull-down-buttons),
  [Right to left](https://developer.apple.com/design/human-interface-guidelines/right-to-left),
  [Designing for macOS](https://developer.apple.com/design/human-interface-guidelines/designing-for-macos).
- A Claude skill that condenses those pages, used as a checklist (link only, its licence is unclear):
  [AyushRajSinghParihar/apple-human-interface-skills](https://github.com/AyushRajSinghParihar/apple-human-interface-skills)
  (`skills/apple-hig`, topics: sidebars, toolbars, settings, pull-down-buttons, right-to-left, designing-for-macos).

Rules taken from them:

1. Sidebar = destinations only, two levels at most, familiar symbols, system accent for selection. It can be hidden and brought back from one familiar button.
2. Toolbar = the current page's title and its actions. Navigation first, then the main action, then secondary ones. Symbols when recognisable, text when not. No "More" menu for one or two commands.
3. Settings hold rare, app-wide choices. A feature the user comes to do work in is a destination, not a setting.
4. One place for each option.
5. RTL: mirror reading-order things (back arrow, sidebar side), never digits, Latin names or logos.

## Structure in code

`saghi/ui/pages.py` is the single list of pages. Each entry (`PageSpec`) declares
its key, title, SF Symbol, group (`main` or `settings`), how to build the widget
and what to refresh when it is shown. The sidebar, the page stack, the toolbar
titles and `MainWindow.navigate()` are all built from that list.

To add a page: write its widget in its own module, add one `PageSpec`. Nothing
else changes. A page that needs toolbar items exposes a `bar` widget (see
`widgets.PageBar`); the window shows it beside the sidebar toggle.

`SettingsPage` still owns every settings control (other code and tests reach
them by name); its three groups are separate widgets the list refers to.

## Window

```
+--------------------------------------------------+-----------+
| actions (trailing)        page title  [sidebar]  |  صاغي     |  toolbar row, 44 px
+--------------------------------------------------+-----------+
|                                                  | الرئيسية   |
|                    page                          | الاجتماعات |
|                                                  | تفريغ ملف  |
|                                                  | السجل      |
|                                                  | القاموس  2 |
|                                                  |           |
|                                                  | الإعدادات ›|
|                                                  | ● status  |
+--------------------------------------------------+-----------+
```

- **Toolbar row** (window level, above every page): sidebar toggle at the leading
  edge beside the sidebar, then the page title, then the page's own actions at
  the trailing edge. Buttons are flat icon buttons that only show a rounded
  highlight on hover.
- **Sidebar toggle**: `sidebar.right` (the sidebar is on the right in Arabic).
  It stays in the toolbar when the sidebar is folded, so there is always a way back.
  The sidebar still folds on its own below 760 px.
- No large title + subtitle block: the toolbar title names the page. Where a
  page needs explaining, the explanation is a short line inside the page.

Not done on purpose: merging the toolbar into the macOS title bar
(`macos_glass.merge_titlebar` exists but is unused). Its look cannot be checked
without the real window on screen, so the standard title bar stays.

## Navigation

Main (things the user comes to do), in order of daily use:

| Key | Title | Symbol | Why here |
|---|---|---|---|
| `home` | الرئيسية | `house` | usage and how to dictate |
| `meetings` | الاجتماعات | `person.2` | import, read, correct, minutes |
| `filejob` | تفريغ ملف | `waveform` | a main feature; was a button in Settings > App |
| `history` | السجل | `clock` | everything dictated |
| `vocabulary` | القاموس | `character.book.closed` | suggestions arrive from daily corrections and wait for a decision; the row shows how many are waiting |

Settings (foot of the sidebar, opens a short list):

| Key | Title | Holds |
|---|---|---|
| `settings.dictation` | الإملاء | dictation key, microphone, language, sound, paste, recordings; then the optional extras, all off by default |
| `settings.text` | النص | cleanup, rephrase |
| `settings.models` | النماذج | transcription model, minutes model |
| `settings.app` | التطبيق | login item, history retention, updates, quit |

Decisions:

- The Dictionary moved out of Settings: it is a review inbox, not a preference.
- The transcription model is chosen only on the Models page. The Home page no
  longer repeats that choice (rule 4).
- File transcription and meeting import stay two pages: they run different
  workers and save different things. Merging them is a behaviour change, not a layout one.
- The version line left the sidebar foot: it is in Settings > App.

## Pages

**Home.** Three stats, then how to dictate (shortcut and Esc). Nothing to configure here.

**Meetings, list.** Toolbar: «استيراد» (`square.and.arrow.down`, text beside the icon:
it is the page's main action). Search field at the top of the page. Meetings in a card,
grouped by day, two lines each (title; time, length, state). Empty state: symbol,
one sentence, an import button; dropping a file anywhere on the page imports it.

**Meetings, one meeting.** Toolbar: back (`chevron.right`, pointing to where the
list came from in RTL), the meeting's title, then at the trailing edge: write minutes
(text button, the main action), export (`square.and.arrow.up`, a menu: Markdown, web page),
delete (`trash`, asks first). No "More" menu: two commands are clearer as two buttons.
Below: a segmented control الملخص / النص. Summary in a card with time links;
transcript as a list of lines, click a line to correct it in place.

**File transcription.** Drop zone, options, start/cancel, progress, result. Unchanged
inside; it is now a page instead of a dialog.

**History.** Search at the top. List and selected text side by side in a wide
window, stacked in a narrow one. Actions under the text: copy, raw text, export,
and delete (`trash`) apart from the others.

**Dictionary.** One sentence saying what it does. Then:
- «اقتراحات» : each suggestion shows the right spelling, what Saghi wrote
  instead, how often, and the sentence it came from. One button: «اعتمد». A small
  `xmark` dismisses it for good (archived, so the same correction is not suggested again).
- «كلماتي» : the approved words, each with a `trash` button; two fields to add one by
  hand (the right spelling, and optionally how it gets written wrongly).

**Models.** Two groups of radio rows. Transcription: «صاغي السريع» / «صاغي الكامل» with
size. Minutes: the Ollama models; the recommended one is preselected when nothing
was chosen and carries «موصى به» once. No «تلقائي» row and no «المستخدم الآن»
tag: the selected row is the one in use. A `arrow.clockwise` button in the group
heading re-reads the list.

**Settings groups.** Rows of title + one-line hint + control, as before.

## Colour and text direction

- Selection, primary buttons, switches and links use the **accent colour** of
  System Settings (`QPalette.Accent`). It used to be `QPalette.Highlight`, which
  on macOS is the pale text-selection tint: white text on it could not be read.
- Every label built with `widgets.label()` sits on the reading side even when
  its text is Latin only (a model name, a size). An Arabic sentence must not
  begin with a Latin word (Qt would lay the whole line out left-to-right):
  put an Arabic word first.

## Checking the look

`saghi-mac/dev/grab_screens.py OUT_DIR` photographs every page in `pages.PAGES`
(light and dark, wide and narrow) with made-up data. `SHOTS_NATIVE=1` uses the
real macOS control style without putting a window on screen.
`saghi-mac/dev/test_ui_redesign.py` holds one block of checks per design decision above.

## Deviations from the HIG, and why

- Saghi has no Dock icon and no menu bar of its own, so toolbar actions have no
  menu-command twins and Settings cannot sit in an app menu. `Cmd+,` opens Settings.
- Settings is a section of the main window, not a separate window, for the same reason.
- Controls are drawn by Qt. Push buttons and text fields use a stylesheet that
  follows the macOS look; combo boxes, radio buttons and menus are left to the native style.
