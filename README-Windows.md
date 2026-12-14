# Audio Book Combiner and Metadata Fixer for Windows

## Run the portable app

Extract the complete Windows ZIP and run `Audio Book Combiner and Metadata Fixer.exe` from the extracted folder. Keep `_internal` beside the EXE. The app uses FFmpeg and FFprobe for media operations; install them and add them to `PATH`, or set their executable paths under **File > Preferences**.

The home screen offers three workflows:

- **Combine audio files** lets you choose a source folder, review natural file order and tags, and create an M4B.
- **Fix M4B metadata** lets you review and correct tags, then replaces the M4B after creating a backup.
- **Add chapter markers** supports one audio file or a folder of audiobooks (including subfolders), with online chapter lookup, periodic markers, or manual CSV maps.

All three workflows are available from the desktop app. The chapter and combine workflows leave source audio unchanged. The metadata fixer creates a backup before replacing the selected M4B.

## Preferences

Choose **File > Preferences** to set:

- **Incoming books**: the initial location for selecting audiobooks and the base for relative research/map paths.
- **Output books**: the default destination for chaptered M4B files.
- **FFmpeg executable** and **FFprobe executable**: command names on `PATH` or full paths to the programs.
- **Display FFmpeg console window during processing**: show or hide FFmpeg's own output window during desktop workflows. Enabled by default; the app's progress window remains available either way.
- **Remember window location between sessions**: restores the main window's last screen position when it remains on a connected display. If the saved position is off-screen, the app opens centered.

The preferences file is saved in the current Windows user's application-data folder. Changes made to the folder fields in Preferences are defaults for the desktop app. The CLI also accepts explicit `--incoming-dir` and `--output-dir` options.

The first time either research-notes button is used, Windows displays its native **Open with** chooser. Choose **Always** if offered to use that editor by default for `.md` files; this can also set Windows' system-wide Markdown association. **Forget default file editor** resets this app's chooser state so the native chooser appears again.

The package includes [AI_Disclosure.md](AI_Disclosure.md), also available from the app's **Help > AI Disclosure** menu.

The main window opens centered on first launch and remembers its last screen position by default. Change this behavior under **File > Preferences**. If a remembered position is no longer visible, the app opens centered.

## Add chapter markers

Select one audio file or choose an entire folder; folder selection includes subfolders and checks every file for embedded chapters before processing. A single-file selection with existing chapters prompts you to review the incoming book before continuing. In folder mode, files with existing chapters are listed and set to Skip by default; double-click the Process cell to include or skip each book, and use Open selected source to review it in a player. For each included book, the app can search the public AudioSilo Meta catalog for recording-specific chapter timings, generate periodic navigation markers, or use a manual `<book>.chapters.csv` map. Online matches are reviewed one book at a time, and you confirm the exact edition before its chapter list is downloaded. You can create and edit a per-book Markdown research-notes file to supply edition details such as narrator, publisher, ISBN, or ASIN before matching. Folder mode preserves the folder structure under Output.

The Internet option sends detected title, author, narrator, runtime, language, and any ISBN/ASIN entered in the notes file to AudioSilo Meta for matching. The app downloads chapter starts only after you select and confirm a recording. After the main batch creation finishes, the app offers periodic markers for books whose online lookup failed; you can choose which books to include and set the interval. Books you intentionally skipped and books with successful online maps are excluded. The Internet option requires a connection; periodic and manual-map modes work without catalog access.

Manual CSV maps use UTF-8 with `start,title` columns. Folder mode creates or opens a separate CSV for each book. Review the chapter list and output summary before creating the M4B.

Review the chapter list and output summary before creating the M4B. M4B input is stream-copied. Other supported audio input is encoded to AAC at 96 kbps by default. The app verifies that the output has audio and the expected chapter titles and boundaries; test the result in your playback apps before replacing a library copy.

The source file is not modified. Existing output files are not overwritten.

## Command-line use

The command-line tool remains available across Windows, macOS, and Linux. It requires Python 3.10+ and FFmpeg/FFprobe. From the extracted folder, with Python installed, run:

```powershell
python .\audiobook_chapters.py --help
python .\audiobook_chapters.py combine "D:\Audiobooks\Incoming\Book Source" --author "Author Name" --output "D:\Audiobooks\Output\Book.m4b"
python .\audiobook_chapters.py fix-metadata "D:\Audiobooks\Incoming\Book.m4b" --title "Book Title" --author "Author Name"
python .\audiobook_chapters.py add-chapters "Book.mp3" --incoming-dir "D:\Audiobooks\Incoming" --output-dir "D:\Audiobooks\Output" --chapter-map "Book.chapters.csv"
python .\audiobook_chapters.py batch-add-chapters "D:\Audiobooks\Incoming" --mode interval --interval-minutes 15 --output-dir "D:\Audiobooks\Output"
```

For `batch-add-chapters`, choose `--mode internet`, `--mode interval`, or `--mode manual`. The command-line Internet flow reviews each matching recording before using its chapter times. Manual mode expects a `<book>.chapters.csv` beside each audio file. Folder structures are mirrored in the output folder.

See [README.md](README.md) for the complete command-line guide and [Audiobook_Tools_User_Guide.md](Audiobook_Tools_User_Guide.md) for the existing Windows tool instructions.
