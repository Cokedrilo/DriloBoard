# DriloBoard - Image viewer and reviewer

[![Download](https://img.shields.io/badge/Download-Windows%20portable%20·%2061%20MB-2ea44f?style=for-the-badge&logo=windows)](https://github.com/Cokedrilo/DriloBoard/releases/latest/download/DriloBoard-3.6.0-portable-win64.zip)
[![Download](https://img.shields.io/badge/Download-macOS%20portable%20·%2038%20MB-2ea44f?style=for-the-badge&logo=apple)](https://github.com/Cokedrilo/DriloBoard/releases/latest/download/DriloBoard-3.6.0-portable-macos.zip)
[![Release](https://img.shields.io/github/v/release/Cokedrilo/DriloBoard)](https://github.com/Cokedrilo/DriloBoard/releases/latest)
[![Licence](https://img.shields.io/github/license/Cokedrilo/DriloBoard)](LICENSE)

**An image board for teachers.** Drop in folders of images, see them as
thumbnails, sort them into categories of your own, compare two side by side
with an opacity slider, and annotate them — all without ever touching the
original files.

Built for preparing visual material for class: art history slides, reference
sheets, before/after comparisons.

### ⬇ Try it in one minute

**[Download DriloBoard for Windows](https://github.com/Cokedrilo/DriloBoard/releases/latest/download/DriloBoard-3.6.0-portable-win64.zip)** → unzip anywhere → run
`DriloBoard.exe`.

Nothing is installed, nothing is written to the registry, and it runs happily
from a USB stick. Windows will warn about an unknown publisher the first time
(the executable is not signed): *More info* → *Run anyway*.

**[Download DriloBoard for Mac](https://github.com/Cokedrilo/DriloBoard/releases/latest/download/DriloBoard-3.6.0-portable-macos.zip)**
→ unzip → open `DriloBoard.app` inside the `DriloBoard` folder. For Apple
Silicon (M1 or later), macOS 13 or later; on an Intel Mac, run it
[from source](#from-source). [First launch on a Mac](#macos).

On Linux, or to run from the source: [see below](#from-source).

> Manual en español: [README.es.md](README.es.md)

![DriloBoard](docs/screenshot.png)

<sub>Folders on the left, thumbnails and a full-resolution preview in the
middle, your own categories on the right. The images shown are generated
samples, not real artwork.</sub>

---

## The one thing worth knowing

**DriloBoard never modifies your image files.**

Categories, crops, rotations, colour adjustments and drawings are stored as
*instructions* in a small `biblioteca.json` file and applied on the fly to the
thumbnail and the preview. That means:

- One image can live in several categories at once.
- Any edit can be undone months later — nothing was destroyed.
- Deleting a category never deletes a picture.

When you want real files, **Export PDF** writes them in one click, without asking
anything: **one PDF per student**, named `ClassFolder_Student_feedback.pdf`, saved
in the class folder, with a cover summary for the whole-submission grade, general
comment and rubric breakdown. The arrow beside it also offers *PDF, one image per
page* and *Images with the edits applied* (full-resolution copies in
`ClassFolder_edited`; originals are never touched). The **gear** next to each
option changes its file name (`{folder}`, `{student}`), where it saves, whether an
existing PDF is replaced, what goes under each file, and *Smaller file size*.
Both can put **the original
next to the edited image**, so the student sees the change. Videos go in too: one
page per frame you drew on or commented, with the drawing on top and the comment
below, or the **first and last frame** if the video has no annotations.

**Comment bank**: your ready-made phrases in two columns of coloured cards —
click one and it goes into the comment (or into a video frame's annotation),
followed by a line break so the next one starts below; a `{}` asks you for a
piece of data. Hover any paragraph in a comment and click **+** to save it to a
bank. Several banks, import / export as .json (the files of Feedback 3000 open as they are).

**Translate with DeepL** (optional): the *Translate* button under a comment sends it
(or just the selected text) to [DeepL](https://www.deepl.com/pro-api) and replaces it with
the translated version; `Ctrl+Z` brings the original back. It supports both
**DeepL API Free** (free, 500,000 characters a month; Free keys end in `:fx`) and
**DeepL API Pro** (detected automatically from the key), and warns on Free keys
that DeepL does not promise not to keep the text.
Together with *Rewrite formally* and importing a rubric (below), this is the only thing in DriloBoard that goes online, and only when you press the button.
The key and language settings live in `traduccion.json` next to the program, never in `biblioteca.json`. Right-click the button to choose the **Target language** and **Source language**, or to change or forget the key.

**Rewrite formally with Claude** (optional): dictate the comment as you would say it (macOS
dictation, for instance) and press *Rewrite formally* under the comment. Claude turns it into
clean feedback for the student, written like the phrases of your bank, and puts it in the box; `Ctrl+Z` gives back what you
dictated. Select part of the text first to rewrite only that part.

- It uses **Claude Code** (the `claude` program) with your **Claude subscription**: install it
  from [claude.com/product/claude-code](https://claude.com/product/claude-code), run `claude`
  once in a terminal and sign in. DriloBoard keeps no key and adds no dependency.
- The **phrase bank** chosen in *Phrases* goes along as the table of comments of the exercise:
  where a point matches a phrase, Claude uses it almost word for word, and writes the rest in the same style.
- Right-click the button → *Instructions, style example and model…*: paste a comment you wrote
  formally yourself (the first student's, say) and Claude copies its tone and length, never its
  content. Tick the per-bank profile checkbox to save separate instructions and style examples
  for each phrase bank (per subject or language). You can also change the instructions (by
  default: keep exactly the content, add, soften or remove nothing) and the model (Sonnet by default).
- Only text leaves the computer (the comment, your instructions, the example and the phrases),
  to Anthropic, and only when you press the button; images, drawings and grades never do. It
  runs asynchronously in the background without freezing the window; if you edit the comment or
  change file meanwhile, the answer is discarded. Read each result before exporting: a dictated
  sentence can be ambiguous.
- **Batch rewrite and translate**: right-click several files or a folder ▸ *Rewrite comments
  with Claude…* or *Translate comments…* to process every written comment in one before/after
  review dialog, pick which ones to apply, and commit them in one `Ctrl+Z` step.
- The settings live in `redaccion.json` next to the program. Works the same on Windows if
  Claude Code is installed and signed in there.

A typical round: grade the first student by hand and write their comment formally; paste it as
the style example; then for each next student dictate, press *Rewrite formally*, check, export
the PDF as always.

**Grading with rubrics**: a rubric is a table of **criteria**, each with its weight and its
**levels** (name, points and descriptor). Pick one level per criterion and the grade from 0 to
10 comes out by itself: each criterion gives its weight times the share of its points.

- **Bring your rubric in**: *Library ▸ Rubrics…* ▸ **Import from a file…** takes PDF, Word
  (.docx), Excel (.xlsx), pictures or screenshots, text, CSV and HTML; **Import pasted
  text…** takes what you copy from the virtual campus. **Claude** reads it (through Claude
  Code and your subscription, like *Rewrite formally*) and the result opens in the editor:
  **check criteria, weights and points against the original** and correct anything before
  saving. Only the rubric document leaves the computer, and only when you press the button;
  nothing about your students does. Without Claude: **New…** builds one by hand in the same
  editor, and a `.json` exported from here opens as it is. A `.doc`, a Pages file or a Google
  Doc: save it as PDF first.
- **Give it to a folder**: the **Rubric** button under the comment (`Ctrl+Shift+U`, or *View ▸
  Rubric…*). Choose the rubric at the top and what it scores. It goes on the class folder and
  covers every student in it. **Each file**: every file gets its own grade. **Whole
  submission**: one grade for the student, however many files there are. It depends on the
  exercise, so each folder keeps its own choice (right-click a folder ▸ *Rubric* sets it on
  any folder, a single student included). If you added a folder and also one inside it (the
  class and its *ENTREGA*), the rubric of the outer one covers the inner one too.
- **Score**: click a level in each row (click again to take it away). With the window in
  front, `↑` `↓` choose the criterion and `1`–`9` give it that level and move on. Once every
  criterion has a level the grade is set: on the file, as if you had typed it, or on the
  student, where it shows next to the general comment and as the grade of the folder. A
  student with a grade for the whole submission counts as done.
- **Adjust and explain**: the *Grade* box of the window moves the result by hand (the levels
  stay). **Add to the comment** writes the level chosen in each criterion, with its
  descriptor, at the end of the comment (the general one for a whole submission).
- The window follows the file you are on; in the large viewer the rubric opens at the right
  of the image. Every click is one `Ctrl+Z` step. *Export grades and comments* adds the
  breakdown per criterion (a column in the CSV, a few lines in the PDF and in Word) and a row
  for each whole submission. Rubrics live in `rubricas.json` next to the program; editing a
  rubric keeps what you had scored, and an exported library carries its rubrics.
- **In the PDF**: the rubric goes in as a **table** (criteria in rows, levels in columns, the
  level you chose highlighted, the grade underneath) on its own landscape page right after the
  file it scores, or after the student's cover summary when it scores the whole submission.
  It follows the *comment* setting of the export.

**Marking time** (optional): the time you spend on each file and each student,
counted from your click on a file and paused after 2 minutes without touching
anything, with a foldable timer and a report you can export as CSV, JSON or a Markdown
report ready to hand to an AI assistant. Select several files to see their
average grade.

**Marking progress in your planner**: the planner where you keep your tasks can say how each
marking job is going, with nothing to switch on. DriloBoard leaves the figures of every class
folder (submissions, started, done, time) in `avance.json`, next to the library, and never a
student's name, a grade or a comment. Ateneo, the lesson planner it was made for, links each
exercise to its folder, shows the count in the marking task, opens that folder in DriloBoard
and, when it is finished, asks whether to tick the task. A spreadsheet or a program of yours
can read the same file: see [Where your things live](#where-your-things-live).

## Features

**Folders (left column)**
Drag folders in from the file manager. Tick *Include subfolders* and each one
becomes a tree at any depth; empty and hidden subfolders (and hidden files such
as `.*` / macOS `._*`) are left out, and expanded branches are remembered.
Create **virtual folders** (right-click ▸ *New virtual folder…*) to group real
folders inside DriloBoard without touching the disk, drag folders in or out, and
tint real or virtual folders with *Folder colour*. Rename a folder in Finder or
Explorer — a student's, a class's or the one you added — and DriloBoard follows
it by itself the next time you come back to it (or press *Refresh*): it keeps
every grade, comment, category, edit and rubric. If a folder was moved
somewhere else on disk (*not found*), right-click ▸ *Relocate folder…* repoints it
together with all of its grades, comments, categories, edits and rubrics. After
each folder's name, a small icon and a number say how many images, videos,
sounds and files not submitted it holds — dimmed for a kind that is not being
listed, so you can tell a folder has videos before ticking *Videos*. Order them by hand or A→Z / Z→A. Files are sorted
naturally, so `plate2` comes before `plate10`. Rows alternate in colour so a long
list is easy to follow. Under the list, a counter shows how far you are in the
selected folders (all of them if none is selected): files graded out of the
total, and students done — each folder is a student, done when every file in it
has a grade (a class folder's subfolders count as its students).

**Thumbnails and preview (centre)**
Adjustable size (64–420 px) that fits the width: the thumbnails grow or shrink a
little so the columns fill the window, also when you resize it. Generated in
background threads with an on-disk cache (JPEG for opaque photos, PNG when alpha,
video or audio is needed). **Hover over a video or animated GIF thumbnail** to
scrub horizontally through it right in the grid (with a red vertical indicator
and time/frame badge at the bottom left), or pause the pointer briefly for silent
auto-play. *Preview below* splits the column and shows the selected image large
underneath at full resolution — arrow through the thumbnails and the preview
follows. Double-click opens a large window with zoom, pan and fullscreen.
In the **top-left corner** of the thumbnails, three tick boxes choose what is
listed — *Images*, *Videos* and *Sounds* — each with its icon and its count: the
files in view when ticked, the ones the chosen folders hold when not. A **grid
order** drop-down sorts by *Folder & name*, *Grade (high → low)*, *Grade (low →
high)*, *Modified (newest)*, *File type* or *Random (shuffle)* (with a *Shuffle*
button; stays stable while grading, ideal with *Blind* marking). The other
tick boxes of the grid (*Uncategorised only*, *Show removed*, *Ungraded only*,
*Graded only*, *Below 5*, *Edited only*, *With comments*, plus *Clear filters*,
and *Preview below*, *Names*, *Grades*, *Blind*, *Autoplay*, *Time*) live in the
**Filters** drop-down in the top-right corner; ticking one does not close it,
and the button says how many filters are hiding files, as in *Filters (1)*.
The **viewer header**, above the picture, has the zoom on its left — *Fit* (`0`),
*100%*, **−** and **+**, with the percentage in between (mouse wheel, trackpad
scroll or pinch zoom smoothly, and clicking and dragging pans) — and a **speech bubble**
that shows or hides the comments and drawings on video frames in every viewer
(hiding deletes nothing; while annotating they always show). The file name sits in
the middle and the large-window button on the right.
Selected thumbnails get a clear **blue frame**.
**Animated GIFs** carry a GIF badge and play in the preview and the large
window, with pause and frame-by-frame stepping (`,` / `.`), a frame bar and the
same loop controls as videos: on by default, off to stop on the last frame, or
just a fragment marked with `I` and `O`.

**Grades and comments**
Under the categories, give the chosen file a **grade from 0 to 10** (decimals
allowed) and a free **comment** — images, GIFs and videos alike. The grade
shows on the thumbnail, coloured red / amber / green; a speech bubble means
there is a comment, which you can read by hovering; the copy icon in the top right corner of the comment box puts the text
of the tab you see on the clipboard. Press `N` to jump to the grade box. **A+ / A−** (or `Ctrl` + mouse wheel over the box)
make the comment text bigger or smaller in every comment box, and **¶**
starts a new line where the cursor is. Point at a paragraph and **✕** and **+**
appear at its start: **✕** deletes it (`Ctrl+Z` brings it back) and **+** saves
it to *Phrases*. Saved as you type, undoable, and carried by *Export library…*.
Grade and comment in the right column while the preview shows the file: the
comment's buttons (*Phrases*, *Rubric*, *Translate to EN*, *Rewrite formally*, ¶,
reset grade, A− / A+) sit right under its box. The large window has its own grade
and comment bar under the image, so you can grade while you watch there too. The comment box has two tabs:
**File** is the comment of the chosen file and **General** is the general comment of
the student (the folder), with the student's name on the tab. Click a tab to change
what the box shows; a dot marks the tab that has something written. Click a folder
without choosing a file and the General tab opens by itself; choose a file and it goes
back to File, while a tab you click yourself stays as you move between files. The
comment bank, ¶, *Translate*, *Rewrite* and *Clear* work on the tab you see (on
General, *Clear* removes only the general comment). *Library ▸ Class statistics…* summarises the folders in view with mean, median,
min/max, pass/fail counts, a grade histogram, per-criterion rubric averages and
one-row-per-student **LMS CSV export**. *Library ▸ Find duplicate / similar
files…* detects duplicates or near-duplicates by perceptual hash (`dHash`) with
an adjustable threshold. *Library ▸ Export grades and comments…* writes the
files in view — together with each student's general comment, whole-submission
grade and rubric breakdown — to a **PDF with thumbnails**, a **spreadsheet
(CSV)** or a **Word document**.
Untick *Grades* (or `Ctrl+G`) to hide them all — handy before projecting in
class; nothing is deleted.

**Work not handed in: empty files**
When a student did not hand in everything, right-click their folder (or one of
their files) ▸ *Add empty file (not submitted)…* and name it after the missing
work. It shows as a *Not submitted* sheet in their folder, ready to grade:
give it a 0 (or whatever you decide) and the folder's average counts it, so it
is the real one. Nothing is written to the disk; the empty file lives in the
library, goes into the grade documents and the PDFs, and `Delete`
(or *Delete empty file*) takes it away again — `Ctrl+Z` brings it back.

**Blind marking**
Tick *Blind* (or `Ctrl+B`, *View ▸ Blind marking*) and no file name shows
anywhere — thumbnails, captions, the grade panel, the large window, editor
titles, tooltips and messages — so a student's name does not sway the grade.
The *General* tab of the comment box stops naming the student too. Nothing is
renamed, folder names in the folder list and exported documents are unchanged,
and it is remembered between sessions.

![Grading a GIF in the large window, with a loop fragment on the frame bar](docs/grades.png)

**A/B comparison**
Mark one image as **A** and another as **B** — the marks stay put while you
browse other folders — and compare them in three modes (in both the preview and
the large window): **Overlay** (cross-fade with an **opacity slider**), **Side by
side** (synchronised zoom and pan) and **Split wipe** (a movable vertical
curtain). For before/after restorations, two versions of a painting, or a sketch
over the finished work. Differently sized images are fitted and centred, never
stretched.

![Comparing two images with the opacity slider](docs/compare.png)

**Categories (right column)**
A **search box** at the top finds files by name, folder name (the student) or
written comment, and also understands evaluation filters (`<5`, `<=5`, `>7`,
`>=8`, `=10`, `ungraded`, `graded`, `edited`): words in any order, no need for
capitals or accents, in every folder you added or only in what you see. `Ctrl+F`
focuses it. Create them, **nest them by dragging one onto another**, reorder them. A
parent's count includes its children without counting an image twice. Assign
by dragging thumbnails onto a category or with `Ctrl+1` … `Ctrl+9`. *Show this
category only* turns the centre into that category and everything below it,
whatever folder the images came from.

**Non-destructive editor**
Rotate, flip, crop, brightness, contrast, blur, black and white, output size.
**Rotate by any angle** too — slider or exact degrees, with a grid to
straighten by eye; drawings and crops follow the turn. **Crop can enlarge the
frame**: drag the rectangle past the image edges and the canvas grows, with a
transparent, white or black margin. Plus
**drawing tools** like a snipping tool — pen, highlighter, line, arrow,
rectangle, ellipse and text, in ten colours. Drawings are *objects, not
pixels*: the eraser removes the whole stroke you click on, and if you rotate
the image afterwards, the drawing rotates with it. Strokes go into **layers**
you hide, reorder, merge, fade or recolour — several at once — and a brush
**eraser** rubs out what is on a layer without touching the photo. Select and
move any stroke with the mouse. Strokes have **opacity and hardness** (soft, airbrush-like
edges), a **colour layer** tints the whole image so your marks stand out, and
**composition guides** (thirds, centre, diagonals, golden ratio, dynamic
symmetry, golden triangles, golden spiral) sit over the final frame.
**Extend canvas** adds a set number of pixels on one side (or all four) in the
margin colour, and you can draw on the new area.
**Draw straight on the preview.** With *Preview below* on, the chosen image is
editable right there: drawing tools on its left, layers on its right, image
adjustments, zoom and Mirror in the bar underneath. Right-click any of those
areas for a checklist of every control and tick what you want in it; the layout
is remembered. Size, opacity and hardness are Krita-style bars (drag, or
double-click to type; `[` `]` change the size and `{` `}` the hardness) with a
brush ring over the image, and the colour is one square that opens a palette.
**Smoothing** is a stroke stabiliser for the pen, the highlighter and the eraser:
the brush trails behind the pointer as if pulled by a string and the line comes
out clean (0 follows your hand exactly).
Your work is saved when you move to another file, as one undo
step, and `Ctrl+Z` undoes in the editor while you work in it and in the library
when you are in the thumbnails. Double-click (or `E`) still opens the editor in
a window of its own. Right-click rotates or flips every selected image at once; from the same *Edit*
submenu, **Copy edit**, **Paste edit** and **Paste adjustments only** transfer
an image's recipe to one or many files in one undo step.

![The editor, with a plate straightened by a few degrees and annotated](docs/editor.png)

**Choose what is listed**
Three ticks in the top-left corner of the thumbnails: *Images* (on by default,
GIFs included), *Videos* and *Sounds* (off by default). Each shows its count and
is remembered. A folder with files of a kind that is not listed (*Videos* off,
for example) is not ticked as done on its own: those files may still need a grade.

**Sounds**
Tick *Sounds* and mp3, wav, m4a, flac, ogg, aiff… files join the grid with a
musical note and their duration. The bar under the preview and the large window
draws an **audio waveform**, plays and pauses (`Space`), moves through the sound,
loops it (`L`, off by default), mutes and sets the volume; *Autoplay* starts a
sound as soon as you click it. They take grades, comments and categories and
export as they are; they cannot be edited or compared.

**Videos too, if you want them**
Tick *Videos* in the top-left corner of the thumbnails (off by default) and video files — mp4, mov,
webm, mkv, avi… — join the grid with a ▶ badge and their duration. They play
in the preview and the large window, opening paused so browsing stays silent
(tick *Autoplay* to have them start playing as soon as you click them),
and they go into categories and export like images. The editor and the A/B
comparison stay image-only. A video shot with the phone upright shows upright
and fills the height of the view, also while you drag the time bar.
**Click the video** to play or pause it; in the large window that also makes it the
active window, so `Space` works right after the click. Click **anywhere on the time bar** (not
only on its handle) to play from that point.
The time bar is a **frame ruler** (with an **audio waveform** behind it when the
video has sound): drag along it and the video follows frame by
frame, always landing on a whole frame and staying paused there when you let go;
hold `Shift` while dragging for fine steps (one frame every few pixels, however
long the video is) or roll the wheel over it to go one frame at a time. A few
seconds after a video opens its frames are in memory — the green line under the
bar shows how far, shared between the preview and the large window — and from
then on scrubbing and stepping are instant, forwards and backwards. The speed
button next to the time plays at 0.25× to 2× (`J` / `K`).
**Onion skin** (`S`): while paused, the frames before show through in red and the
frames after in green, only where something moves, so spacing and arcs are easy
to read; *Frames* sets how many on each side and *Ghost* how strong, and drawings
on those frames show too. It works on GIFs as well.
`Space` plays and pauses, in the preview and in the large window. A video
**loops** by default (the loop button or `L` turns that off, and it is
remembered); mark a fragment with `I` and `O` to loop just that.
Step **frame by frame** and set **keyframes** on the frames that matter: they
show as amber diamonds on the time bar, jump from one to the next, are saved
with the library and undo with `Ctrl+Z`. Every button shows its shortcut when
you hover over it.

**Annotate a video, like SyncSketch.** Press **Annotate** next to the volume,
pause on a frame and draw on it (pencil, **laser pointer**, **arc tracker**,
**motion path**, straight line, arrow, rectangle, ellipse, text — five
colours and thicknesses) and write a comment. **Laser pointer** draws bright
ephemeral strokes that fade out after 2 s without being saved, handy for live
critiques. **Arc tracker** plots a point per frame to visualise motion arcs and
spacing (`Shift`+click starts a new arc, right-click removes the last point).
**Motion path** creates a Bezier curve with handles (click points, press Enter;
`Alt`+drag breaks a tangent), spacing **Steps**, an animated follower shape
(circle, cube, triangle) and **`% Ease in / Ease out` at the selected frame**
(scrub the timeline or click any spacing tick on the curve to pick that frame
and adjust its slow-in/slow-out). **Smooth** steadies the pencil: the
line trails behind the pointer on a string, so a shaky hand still draws a clean
curve (0 turns it off). With room, tools and comment share one row, so the video
keeps the height.
**Hold** decides how long a drawing and its comment stay on screen: just that
frame, a number of frames, or — with the arrow button — until the next drawing
(or the end of the video); they stay there while the video plays, too. A pink
strip above the time bar shows every annotation as long as it lasts: click one
to go to its frame and drag its right edge to set how many frames it lasts; right-click
it to **delete that drawn frame or choose several to delete** (also *Comments ▸ Delete
drawn frames…*, and *Delete all drawn frames* on the videos in the grid — always one
`Ctrl+Z` step). The time stamp stays in front of
the comment, `[0:03.3 · frame 50] Check the arc`. A pink bubble on the time bar
marks every commented frame and the ◀ ▶ buttons jump between them; when you stop
on one, the drawing and the comment appear over the video, so a student can follow
them without annotating. `Space` keeps playing and pausing while you annotate
(while you type a comment it is a space; Enter or a click on the video hands it
back to the player). Enter saves the comment (Shift+Enter is a new line),
changing frame saves it too, and it all lives in the library: it exports and
imports with it and undoes with `Ctrl+Z`. **Export PDF** writes one page per
commented frame: a picture of that frame with your drawing on top, the video name
and the comment, time stamp first. A video with no annotations exports its first
and last frame. **Video** exports an MP4 copy of the video with the drawings and
comments burned in, each for as long as it is held, keeping the sound — pick
between *High* (original resolution), *Compact* (up to 1080p) and *Light* (up to
720p) presets; your original file is never modified.

![A video on a keyframe, with keyframes and a loop fragment on the time bar and its grade below, in the light theme](docs/video.png)

**Dark or light**
The **Light / Dark** button in the top-right corner, *View ▸ theme* or
`Ctrl+T` switch the whole application, editor included. The choice is
remembered; the first run follows the system. The dark theme takes after a video
editing suite: neutral greys, darker gaps between the panels, a near-black viewer
and flat, compact controls.

**Settings**
The **Settings** button (next to Light / Dark) or *View ▸ Settings* opens a window
where every change shows at once: the theme, the **accent colour**, what is
**behind the preview and the thumbnails** (black, grey, white or your own), which
ticks, buttons and parts of the side columns are **shown**, the **iPad and Apple
Pencil** options and the interface size.
Nothing is deleted when you hide something, a filter you hide is switched off, and
*Restore defaults* puts the original colours and everything back.

**Folding the side columns and resizing**
The thin strip at the edge of the Folders column and of the Search & categories
column folds it away (click again to bring it back); *View* and `Ctrl+Shift+L` /
`Ctrl+Shift+R` do the same, and the choice is remembered. The window can be made
much smaller: checkboxes and buttons wrap onto another line, and the side
columns scroll when they do not fit.

**Interface size**
*View ▸ Interface size* scales the whole window, menus and dialogs
from 75 % to 200 %. DriloBoard restarts to apply it and remembers the choice.

**Size of the playback buttons**
The buttons under a video, a GIF or a sound (play, frame steps, keyframes, loop,
onion skin, *Annotate*, volume) have their own size, 120 % to begin with. Change
it in *Settings ▸ Size ▸ Playback buttons* (100 % to 200 %), or drag the little
handle on top of the video bar, above the time bar: up for bigger, down for
smaller, double-click for the usual size. It changes at once, without
restarting, in the preview and in the large window, and it is remembered on
this computer.

**iPad and Apple Pencil**
With the iPad as a display of the Mac (Sidecar), drag the window — or just the
editor — onto it. *Settings ▸ iPad and Apple Pencil* has four things, applied at
once and remembered on this computer:
- **Touch-size controls**: a window that is on the iPad gets bigger buttons, ticks,
  sliders, scroll bars, rows and menus; back on the Mac it returns to normal
  (*Always* / *Never* override it). There, one finger moves the image, a pinch
  zooms, a tap on a slider takes the handle there, and a finger scrolling over a
  slider or a drop-down no longer changes its value.
- **Palm rejection**: while the Pencil touches the screen, hovers near it or was
  used a second ago, anything else touching the iPad clicks, scrolls and opens
  nothing. *Only the Pencil taps* never lets a finger or the mouse click on the
  Pencil's screen (fingers still scroll and pinch); the mouse on the other
  screens always works.
- **Pencil pressure**: the Pen of the editor and of the video annotations draws
  thin or thick with how hard you press, and exports, PDFs and recorded videos
  keep it. Mouse strokes and old strokes stay as they were.
- **Press and hold = right click**: keep the Pencil still on something and its
  menu opens (not while a drawing tool is in use).

Fingers tap, scroll and pinch; dragging (a thumbnail onto a category, a slider)
needs the Pencil, because macOS turns a dragging finger into scrolling.

**Undo everywhere**
`Ctrl+Z` covers the lot — edits, assignments, categories, folders — for the
last 40 steps, and the status bar says what was undone.

**Portable library**
*Library ▸ Export library…* saves the whole classification to one file:
folders, virtual folders and folder colours, categories, edits and drawings,
grades and comments (each student's general comment too), *Not submitted* files,
removed files, folders ticked as done, video arcs/motion paths and the marking
time. Paths are stored **relative to a common root**, so it
survives moving to another computer or another drive. On import DriloBoard asks
where the images are now and repoints everything; you can *Replace* or *Merge*,
and merging never overwrites your own edits or general comments. Marking time and
folders done are always added, and importing the same file twice does not count
the time twice.

## Getting it running

### Prebuilt Windows package

[**Download the ZIP**](https://github.com/Cokedrilo/DriloBoard/releases/latest/download/DriloBoard-3.6.0-portable-win64.zip)
(61 MB) — or browse every version under
[Releases](https://github.com/Cokedrilo/DriloBoard/releases). Unpack it
anywhere: hard disk, USB stick, network share.

Your library and the thumbnail cache are created **inside that same folder**,
so copying the folder carries your whole classification with it. Delete the
folder and nothing is left behind.

To check a copy arrived intact: `DriloBoard.exe --selftest` starts the app
headlessly, opens the help, verifies the icons and image codecs, and exits
with status 0 if everything is in place.

<a name="macos"></a>

### Prebuilt Mac package

[**Download the ZIP**](https://github.com/Cokedrilo/DriloBoard/releases/latest/download/DriloBoard-3.6.0-portable-macos.zip)
(38 MB). It unzips to a `DriloBoard` folder holding `DriloBoard.app` and a
short read-me. Keep the app in that folder: the library and the thumbnail
cache are created **next to the app** (never inside it), so the folder is
portable exactly like the Windows one.

The app is not notarised by Apple, so the first time macOS refuses to open it.
Double-click it, dismiss the warning, then go to *System Settings* → *Privacy
& Security* and click *Open Anyway*. Or run this once in Terminal:

```bash
xattr -dr com.apple.quarantine /path/to/DriloBoard
```

If macOS runs the app from a temporary read-only copy (it does that with
freshly downloaded apps still carrying the quarantine flag), DriloBoard keeps
the library in `~/Library/Application Support/DriloBoard` instead, so nothing
is lost; the command above avoids it. *Help* → *About DriloBoard* shows which
file is in use.

On a Mac, every `Ctrl` shortcut below is `⌘` (`⌘1` … `⌘9`, `⌘Z`, `⌘T`…),
redo is `⇧⌘Z`, and the **Light / Dark** and **? Help** buttons sit at the
bottom right, since the menu lives in the screen's menu bar.

<a name="from-source"></a>

### From source

Needs Python 3.10+.

```bash
python -m venv .venv
.venv/bin/python -m pip install PySide6-Essentials    # .venv\Scripts\ on Windows
.venv/bin/python -m pip install numpy             # hue / saturation / lightness
.venv/bin/python -m pip install PySide6-Addons        # optional: video playback
.venv/bin/python driloboard.py
```

Or use the launchers: `DriloBoard.bat` on Windows, `./driloboard.sh` on Linux
and macOS (which creates the environment for you on first run).

The same single file runs on Windows, macOS and Linux. **Linux has not been tested in
anger** — the code is platform-agnostic and uses no Windows-only calls, but if
you try it there, reports are welcome.

## Keyboard

| Key | |
|---|---|
| `V` | show / hide the preview below |
| `A` / `B` | mark the chosen image as A or B |
| `C` | compare A and B |
| `E` | open the editor |
| `N` | grade / comment the chosen file |
| `º` | reset the grade of the chosen file (the comment stays); also the *Reset grade* button (a round arrow next to the grade under a viewer) |
| `Ctrl+G` | show / hide grades and comments |
| `Ctrl+B` | blind marking: hide / show file names |
| `0` | fit the image in view |
| `Ctrl+1` … `Ctrl+9` | assign to the first nine categories |
| `Ctrl+Z` / `Ctrl+Y` | undo / redo |
| `F5` | re-read the folders from disk |
| `Ctrl+T` | switch between dark and light theme |
| `Space` | play / pause a video or GIF |
| `,` / `.` | video or GIF: previous / next frame |
| `-` / `Ctrl+-` | video: set / delete a keyframe |
| `Ctrl+,` / `Ctrl+.` | video: previous / next keyframe |
| `L` | video or GIF: loop on / off |
| `I` / `O` / `Shift+L` | video or GIF: loop from / up to this frame, clear the fragment |
| `S` | video or GIF: onion skin on / off |
| `J` / `K` | video: play slower / faster |
| `F1` | help |

There is a **? Help** button in the top-right corner with a full guide that
stays open while you work.

## Let an AI drive it (MCP)

DriloBoard ships an **MCP server**, so any assistant that speaks the protocol
(Claude Desktop, Claude Code, Cursor, VS Code, Codex, Gemini CLI…) can operate
it. *Help* → *Connect an AI (MCP)…* gives the exact lines for your copy:

```json
{
  "mcpServers": {
    "driloboard": {
      "command": "/path/to/DriloBoard.app/Contents/MacOS/DriloBoard",
      "args": ["--mcp"]
    }
  }
}
```

```
claude mcp add driloboard -- /path/to/DriloBoard.app/Contents/MacOS/DriloBoard --mcp
```

On Windows the command is `DriloBoard.exe --mcp`; from source,
`.venv/bin/python driloboard.py --mcp`.

- It works on the **open window** — you watch it pick folders, set grades and
  draw — and opens DriloBoard by itself if it was closed.
- 47 tools (with an instant lightweight `--mcp` bridge startup that loads neither
  Qt nor NumPy): read the state, folders, virtual folders, files (with filters
  by grade range, comments and edit status) and categories; **look** at an image
  or at the frames of a video; set grades and comments in bulk; students'
  general comments; add *Not submitted* empty files; rubrics (list, create,
  assign to a folder, score a file or a student's submission); phrase bank;
  categories and virtual folders; non-destructive edits and copy-edit; arrows,
  boxes, strokes and text on images and on video frames (plus deleting drawn
  frames); keyframes; A/B comparison (*Overlay*, *Side by side*, *Split wipe*);
  class statistics; every export (including compact PDFs, marking time and the
  `.driloboard` library); undo and redo.
- Every change is **one Ctrl+Z step**. Files are never modified, and exports
  never replace an existing file unless told to — and never a student's work,
  even then (the original, any file in the library's folders, anything with
  grades or drawings). A video is written aside and only takes its name when it
  is finished.
- **Nothing is opened to the network**: `DriloBoard --mcp` is a windowless
  stdio bridge that reaches the running app through a local socket (a named
  pipe on Windows) only your user can use. A switch in that same dialog turns
  it off.
- **From another computer**, over SSH: the bridge speaks on stdin and stdout,
  so an assistant on another machine can use
  `ssh user@this-mac /path/to/DriloBoard.app/Contents/MacOS/DriloBoard --mcp`
  as the MCP server command. Give it a key of its own, tied to that command in
  `~/.ssh/authorized_keys` (`restrict,command="/path/to/…/DriloBoard --mcp"
  ssh-ed25519 AAAA…`): that key cannot open a shell, only talk to DriloBoard.

### Sync between computers

Mark on one computer and carry on with the other: *Library ▸ Sync between
computers…*, **on each of them**. Tick the **cloud folders** where the
submissions are (OneDrive, Google Drive, Dropbox…), leave *Sync this computer* on
and press **Apply**. Your changes are written about 15 seconds after the last one
and when you close; the other computer's come in as soon as the cloud brings them
(never while you are typing). **Let the cloud finish uploading before you switch.**

- **What travels**: grades, comments, edits and drawings, video annotations,
  rubrics and scores, marking time, folders, virtual folders, colours, categories,
  removed and *Not submitted* files, folders done and phrase banks. The theme, the
  window, the shortcuts, the DeepL key and the *Rewrite formally* settings do not.
- **How**: each cloud folder gets a `DriloBoard sync` folder with one file per
  computer, and each computer writes only its own. **What belongs to one cloud
  never goes into another**; phrases, rubrics and the names of categories and
  virtual folders, which belong to none, go in all of them. Submissions are never
  touched, and DriloBoard itself does not go online.
- **The same thing changed on both**: the latest wins and the other is kept under
  *Replaced versions*, with **Put this one back**. A deletion never beats a change
  it had not seen. The first time, both libraries are joined.
- `Ctrl+Z` undoes your changes, not the ones that came in. A copy is kept in
  `backups/before-sync-…json` first, and if you restore an old library or it gets
  damaged, what is missing comes back from the cloud.

## Where your things live

Everything sits next to the program:

| | |
|---|---|
| `biblioteca.json` | folders, categories, assignments, edits and drawings |
| `biblioteca.json.bak` | the library as it was when you opened the program, written on the first save of each session |
| `backups/` | up to 5 rolling timestamped backups of `biblioteca.json` |
| `mcp.json` | where the open DriloBoard listens for an AI assistant; rewritten at every start |
| `avance.json` | how far each class folder is marked, **in figures only**, for other programs to read (see below) |
| `traduccion.json` | your DeepL key, if you use the translate button — private, never exported or committed |
| `redaccion.json` | the instructions, style example and model of *Rewrite formally* — never exported or committed |
| `rubricas.json` | your rubrics (criteria, weights and levels) — what you scored with them is in `biblioteca.json` |
| `sincro.json`, `sincro.estado` | which cloud folders this computer syncs through, and what it last synced |
| `cache/` | thumbnails already generated — safe to delete, it rebuilds |

`avance.json` lets a planner or a spreadsheet say how a marking job is going
without opening the library, which holds names, grades and comments. It has one
entry per top-level folder with students inside: its path and name, how many
submissions there are and how many are started (marked in any way, or looked at
for a minute), ticked as done and `finished` (the class folder's own tick), the
seconds spent, when you last worked on it, the name of its rubric, and `unseen`:
subfolders where DriloBoard finds nothing to show, such as a `.zip` nobody has
unpacked, which are not counted as submissions. No student name, file name,
grade or comment is ever written there. It is rebuilt when you open DriloBoard
and whenever a figure changes, so deleting it is harmless.

Nothing is lost without a warning: a `biblioteca.json` that cannot be read is
set aside as `biblioteca.json.damaged-<date>` instead of being overwritten; a
folder that is not there (an unplugged drive, OneDrive not synced) shows greyed
out as *not found* and keeps everything until you connect it and press
*Refresh*; and in the editor, `Esc`, the window's X or *Cancel* ask before
throwing away what you drew.

<details>
<summary><b>Tuning for large libraries</b></summary>

Constants at the top of `driloboard.py`:

| Constant | Default | What it does |
|---|---|---|
| `THUMB_RAM_MB` | 256 | Ceiling for thumbnails held in memory. Past it, least-recently-seen ones are dropped. Without it, browsing 10,000 images at 420 px used over 4 GB. |
| `THUMB_QUEUE_MAX` | 400 | Pending thumbnail requests. The most recent wins — what you are looking at now — and requests for what you scrolled past are dropped. |
| `CACHE_MAX_MB` | 500 | On-disk cache ceiling, trimmed oldest-first at startup in the background. |
| `THUMB_BOX` | 512 | Size thumbnails are cached at. |
| `EDIT_PREVIEW_MAX` | 2400 | Working resolution of the editor. It opens with a reduced copy and loads the full original behind your back. |
| `MAX_PIXELS` | 80 M | Safety ceiling; larger images are scaled down to display, with a note. |

</details>

## Development

```bash
.venv/bin/python tests/correr_tests.py     # headless test suites, no windows opened
```

The suites run headless (`QT_QPA_PLATFORM=offscreen`) and use their own state
file, so they cannot touch your library. They cover, among other things:

- The coordinate mapping for crops and drawings across **14 combinations of
  transformations × 5 regions each** — including a check that the test itself
  can tell regions apart, so it cannot pass by accident.
- That **neither editing nor exporting modifies the original file**, verified
  against its timestamp and size.
- The memory ceiling, the queue priority and the cache pruning.
- Free rotation: canvas size, transparent corners (white when exporting to
  JPG), and drawings and crops landing in the right place across 9 angle
  combinations.
- Both themes, and that a selected thumbnail really gets its blue frame.
- Video: the checkbox starts off, thumbnails and durations, play, pause and
  seek, the file being released when you move on, and that editing and A/B
  refuse videos while export copies them byte for byte.
- Frame stepping lands on exactly the next or previous frame, keyframes can
  be set, jumped to and deleted with the real keys, and undoing one does not
  reload the video.
- Scrubbing: the time bar snaps to whole frames (with Shift for fine steps),
  frames are cached in memory and shown while dragging, the player settles on
  the exact frame, onion skin, playback speed and the stroke stabiliser.
- Videos shot upright (stored sideways with a quarter-turn flag): the box is
  upright, the cached frames are not stretched, and drawings made in the old
  sideways box are moved onto it.
- Annotation holds (a number of frames, or until the next one), the strip
  above the time bar, and the exported video: the drawing is on the frames
  where it is held and nowhere else.
- That every shortcut the in-app help advertises actually exists.

Rebuilding the Windows package:

```bash
.venv/bin/python -m PyInstaller DriloBoard.spec --noconfirm
```

Delete `dist/DriloBoard/cache/` before zipping — any test run creates it. The
application icon comes from `DriloBoard.png` (1024 × 1024): the app draws it
from there, and `make_icns.py` builds the Mac `.icns` from it. `DriloBoard.ico`
is the Windows icon, so if you change `DriloBoard.png`, regenerate the `.ico`
too.

Building the Mac package, all in one go:

```bash
./build_macos.sh
```

It creates the environment if needed, builds the `.icns` icon from
`DriloBoard.png` with `make_icns.py`, builds `dist/DriloBoard.app`, signs it (ad hoc, or with your
certificate via `CODESIGN_IDENTITY`), runs `--selftest` on it and leaves
`dist/DriloBoard-<version>-portable-macos.zip`. With a universal2 Python
(Apple's or python.org's) the app runs natively on Intel and Apple Silicon.

## Licence

MIT — see [LICENSE](LICENSE).

The prebuilt package bundles Qt via PySide6, which is used under the LGPL v3.
See [THIRD-PARTY-NOTICES.md](THIRD-PARTY-NOTICES.md) for the details and for
what that means if you redistribute the binary.
