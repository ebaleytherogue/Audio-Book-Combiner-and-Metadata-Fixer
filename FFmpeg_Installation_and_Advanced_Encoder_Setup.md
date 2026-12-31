# FFmpeg Installation and Advanced Encoder Setup

## 1. Required software versus optional components

Audiobook Combiner and Metadata Fixer requires FFmpeg and FFprobe for media processing. These programs are not bundled in the portable application; an existing compatible installation is sufficient.

**Optional components and expanded functionality:** The application does not require every supported encoder or external component to be installed. You may add compatible components to expand its capabilities, but you only need to install them if you want the functionality they provide. An unavailable optional encoder does not mean your installation is incomplete.

Native AAC-LC with Match source bitrate is the default. Native AAC also supports quality-based VBR; neither feature requires Fraunhofer FDK AAC.

| Feature | Standard FFmpeg with native AAC | Optional FDK-enabled FFmpeg |
|---|---|---|
| AAC-LC | Yes | Yes |
| HE-AAC v1 and HE-AAC v2 | No | Yes, when supported; v2 requires stereo |
| Match source, Fixed, Maximum | Yes | Yes |
| Quality-based VBR | Yes | AAC-LC only; experimental |
| Preserve compatible original AAC | Yes | Yes |

The application does not require installation of any other advanced audio encoder for v1.2.0.

## 2. Standard FFmpeg installation (only if needed)

If the app already finds working FFmpeg and FFprobe executables and you are satisfied with the available features, skip this section and the optional FDK section.

### Windows

1. Visit the [official FFmpeg download page](https://ffmpeg.org/download.html). It lists Windows build providers such as [Gyan](https://www.gyan.dev/ffmpeg/builds/) and [BtbN](https://github.com/BtbN/FFmpeg-Builds/releases).
2. Download a Windows build appropriate for your architecture (the portable app targets Windows x64). Prefer a static ZIP build for straightforward setup. A shared build also works if all accompanying DLLs are kept with it.
3. Extract the complete archive to a separate folder, for example `C:\Tools\FFmpeg\`. Locate the `bin` folder containing **ffmpeg.exe** and **ffprobe.exe**. Folder names vary by provider.
4. Open **File > Preferences** in the audiobook app. Use **Browse** beside each executable field to select the two files. You can instead use an existing installation on PATH.
5. Click **Check encoders** and Save. Native AAC is enough for standard audiobook encoding.

### macOS and Linux

On macOS, if Homebrew is supported on your Mac and already installed, use `brew install ffmpeg`. Otherwise consult the [FFmpeg download page](https://ffmpeg.org/download.html) for your platform and architecture. On Linux, use your distribution's package manager (for example, `sudo apt install ffmpeg` on Debian/Ubuntu). See [macOS setup](README-Mac.md) and [Linux setup](README-Linux.md) for platform prerequisites and alternatives.

Check both programs in Terminal:

```sh
ffmpeg -version
ffprobe -version
ffmpeg -hide_banner -encoders | grep -E '(^|[[:space:]])(aac|libfdk_aac)([[:space:]]|$)'
```

The native encoder is listed as `aac`. If `libfdk_aac` is not listed, no action is necessary unless you want FDK AAC.

## 3. Optional: Enable Fraunhofer FDK AAC

**Only follow this section if you specifically want FDK AAC.** The native AAC encoder and native quality-based VBR already meet the needs of many audiobook users. Do not replace your working FFmpeg just to make every option available.

### What files do you need?

| File | Windows | macOS / Linux |
|---|---|---|
| FFmpeg compiled with FDK AAC support | `ffmpeg.exe` | `ffmpeg` |
| Matching media probe | `ffprobe.exe` | `ffprobe` |
| Runtime libraries, if dynamically linked | Accompanying DLLs | Accompanying shared libraries; retain their installation location |

The FDK AAC library must be present when FFmpeg is compiled, with the codec explicitly enabled using `--enable-libfdk-aac`. Installing just a DLL, the standalone `fdkaac` / `aac-enc` command, or a Python package does not add this encoder to an existing FFmpeg binary. See the [official encoder documentation](https://ffmpeg.org/ffmpeg-codecs.html#libfdk_005faac).

### A. Check before obtaining anything

In Windows Preferences, click **Check encoders**. If FDK AAC is available and offers the profile you want, you need not obtain another build. If unavailable, continue only if you want FDK AAC. Alternatively check the actual executable in PowerShell (replace the example path):

```powershell
& "C:\Tools\FFmpeg\bin\ffmpeg.exe" -hide_banner -encoders |
    Select-String '\baac\b|\blibfdk_aac\b'
```

The exact encoder name `libfdk_aac` must appear. The native `aac` entry alone is not FDK. Check the executable you selected, rather than a different FFmpeg on PATH.

### B. Obtain an FDK-enabled build

If you already have an appropriately licensed, trusted build that lists `libfdk_aac`, you can use it as-is. Many commonly distributed FFmpeg builds omit FDK AAC. A reproducible route is to compile a separate personal-use build rather than downloading executables from unknown websites.

**Windows x64 — build with Media Autobuild Suite**

The [Media Autobuild Suite](https://github.com/m-ab-s/media-autobuild_suite) is a third-party build utility (not part of Audiobook Combiner). Its documentation describes a Windows compiler environment and FDK AAC support.

1. Read the suite's README, requirements and license options on GitHub. Download its source ZIP using the repository's Code > Download ZIP, or clone it locally. Extract everything into a short path without spaces, for example `C:\mabs`.
2. Allow sufficient free disk space (the suite documents approximately 18 GB or more for a 64-bit build), RAM and time. A full build can take several hours.
3. Run `media-autobuild_suite.bat` using Windows PowerShell 5.1 / Command Prompt as described by the suite, not PowerShell Core. Choose an FFmpeg build that includes FDK AAC: for a private personal-use build, the suite's Non-free licensing option allows it; select the FFmpeg/FDK AAC components and avoid unrelated optional tools if they are not needed. The precise prompts may vary by suite revision. Follow the suite's [README](https://github.com/m-ab-s/media-autobuild_suite#how-to-use-it).
4. When compilation completes, locate the output programs under `C:\mabs\local64\bin-video` or the relevant `local64\bin-*` output folder. Use Explorer search for `ffmpeg.exe` and `ffprobe.exe` if necessary. Keep the actual working binaries and their accompanying libraries together.
5. For a static build, copy both executables to a dedicated folder such as `C:\Tools\FFmpeg-FDK\`. With a shared build, keep its complete runtime directory intact instead. Verify the new executable using the command below.

The external build utility and exact prompts have not been independently tested by this project on all systems; consult its documentation and verify the finished executable. The application's existing native AAC option remains usable if the optional build fails.

**macOS / Linux — build from source in a separate prefix**

A distributor's FFmpeg package may already provide FDK AAC. First use the encoder listing to check it. If it does not, you can obtain the FDK AAC source library and FFmpeg source separately and compile a private build without replacing your system installation.

- On macOS install your platform's supported compiler / Command Line Tools and build tools (for example, Homebrew's autoconf, automake, libtool, pkgconf and nasm where supported). Do not assume Homebrew's regular FFmpeg formula enables FDK AAC.
- On Debian/Ubuntu install the compiler and tools with `sudo apt install build-essential autoconf automake libtool pkg-config nasm`. Other Linux distributions provide similar development packages. Debian also offers [libfdk-aac-dev](https://packages.debian.org/stable/libdevel/libfdk-aac-dev) in its non-free repository; that library alone is not an FFmpeg executable.
- Download stable FDK AAC source from the [FDK AAC project](https://sourceforge.net/projects/opencore-amr/files/fdk-aac/) and a stable FFmpeg source archive from [FFmpeg](https://ffmpeg.org/download.html). Verify the downloads using the publishers' provided checksums or signatures where available. Extract them as two separate source directories.

The following is an example personal-use source build using the stable source archives; adapt directory names to the archives you downloaded. Run the commands one at a time and stop if any step fails. Use an account-owned installation prefix to leave the regular FFmpeg alone. The commands assume a released FDK AAC source archive containing `configure`. If using a Git source checkout instead, run its `autogen.sh` first, with the required autotools installed.

```sh
PREFIX="$HOME/.local/ffmpeg-fdk"
# Replace these paths with the actual extracted source directories.
cd "$HOME/src/fdk-aac"
./configure --prefix="$PREFIX" --disable-shared --enable-static
make -j4
make install

cd "$HOME/src/ffmpeg"
PKG_CONFIG_PATH="$PREFIX/lib/pkgconfig:${PKG_CONFIG_PATH:-}" \
  ./configure --prefix="$PREFIX" --enable-gpl --enable-nonfree \
  --enable-libfdk-aac --pkg-config-flags=--static
make -j4
make install

"$PREFIX/bin/ffmpeg" -hide_banner -encoders | grep libfdk_aac
"$PREFIX/bin/ffprobe" -version
```

The upstream [FFmpeg installation guide](https://ffmpeg.org/doxygen/trunk/md_INSTALL.html) and [encoder documentation](https://ffmpeg.org/ffmpeg-codecs.html#libfdk_005faac) explain configuration and build requirements. Compilation success depends on your OS, architecture and toolchain; these optional platform-specific build steps are documented from upstream instructions, not verified builds performed by this project. If configuration reports a missing FDK library, ensure its headers and `fdk-aac.pc` were installed and that `PKG_CONFIG_PATH` points to the directory containing the latter.

### C. Verify the finished Windows build

```powershell
& "C:\Tools\FFmpeg-FDK\ffmpeg.exe" -version
& "C:\Tools\FFmpeg-FDK\ffprobe.exe" -version
& "C:\Tools\FFmpeg-FDK\ffmpeg.exe" -hide_banner -encoders |
    Select-String '\blibfdk_aac\b'
& "C:\Tools\FFmpeg-FDK\ffmpeg.exe" -hide_banner -h encoder=libfdk_aac
```

If you chose another folder, use that path instead. Verify the actual FFmpeg and FFprobe files; confirm they run without missing-library errors and that the FDK encoder is listed.

For macOS/Linux, use the full path to your new binaries and the equivalent `grep libfdk_aac` filter.

### D. Enable the optional build in the app

1. Open **File > Preferences**.
2. Browse to the FDK-enabled `ffmpeg.exe`, and select its matching `ffprobe.exe`.
3. Click **Check encoders**. The app checks the configured executable and compatible FDK profiles. When supported, the FDK radio button becomes available.
4. Select **Fraunhofer FDK AAC** if you want to use it. Choose AAC-LC, HE-AAC v1, or stereo HE-AAC v2 depending on your input and compatibility needs. FDK VBR is experimental and restricted to AAC-LC.
5. Save. Review your chosen audio handling before processing. You can continue using native AAC even with a compatible FDK build installed.

![Windows Audio Encoding preferences, showing that an unavailable optional FDK encoder does not require action](FFmpeg_Encoder_Setup_Preferences.png)

*Example Preferences screen: native AAC is available, FDK AAC is optional and unavailable, and Match source bitrate is the default. Click How to enable additional encoders to reopen this local guide.*

To return to your original FFmpeg build, select its executable and FFprobe path again; choose Native AAC if FDK is unavailable. There is no need to delete the optional build.

For the cross-platform CLI, select the matching programs explicitly (the CLI does not read GUI Preferences):

```sh
python3 audiobook_chapters.py add-chapters "Book.mp3" --chapter-map "Book.chapters.csv" --ffmpeg "$HOME/.local/ffmpeg-fdk/bin/ffmpeg" --ffprobe "$HOME/.local/ffmpeg-fdk/bin/ffprobe" --encoder libfdk_aac --profile aac_low --bitrate-mode vbr --quality 3
```

On Windows, use `python` and full Windows paths instead. Native AAC and Match source bitrate are the defaults; an explicit `--bitrate` without a mode selects Fixed. The 96 kbps value is retained as the initial Fixed/Maximum setting, not the default encoding mode or output bitrate.

## 4. Troubleshooting

| Situation | What to do |
|---|---|
| Native AAC is available, FDK is unavailable | Nothing, unless you want FDK AAC. |
| The app cannot find FFmpeg or FFprobe | Set the full executable paths in Preferences or make both available on PATH. |
| FFmpeg lists native AAC only | Verify you are checking the same executable configured in the app. Choose a separate FDK-enabled build only if desired. |
| FFmpeg lists FDK but an option remains disabled | Use Check encoders. Profile support varies by build and source; HE-AAC v2 requires stereo, and FDK VBR is AAC-LC only. |
| An executable fails with missing DLLs or libraries | Keep the complete runtime from the same build together. Avoid downloading random DLL files or placing them in system directories. |
| Optional preservation reports AAC priming, padding or irregular packet timing | This is intentional. The review requires re-encoding rather than risk inaccurate track boundaries; you may continue using native AAC or another supported encoder. |
| Large track selection needs temporary space | Independent decoding may stage high-resolution PCM in the system temporary directory before encoding; free sufficient temporary space and retry. |
| Encode fails during compatibility check | Review the reported reason; select supported settings, source parameters or a different compatible build. The tool never silently switches encoders. |
| The help guide is missing in a portable build | Re-extract the complete application ZIP, including the guide and screenshot. |

## 5. Licensing, redistribution and future optional components

FFmpeg's [license information](https://ffmpeg.org/legal.html) and [FDK AAC encoder documentation](https://ffmpeg.org/ffmpeg-codecs.html#libfdk_005faac) describe the compatibility considerations. A GPL-enabled FFmpeg build with FDK AAC requires the non-free configuration and cannot be redistributed under the normal GPL terms. Do not redistribute private mixed-license builds; consult upstream licensing terms for any separately distributed binary.

Audiobook Combiner and Metadata Fixer does not install, bundle or distribute specialized FDK-enabled FFmpeg executables. Users who choose optional features supply their own compatible components. Future optional encoders or integrations will follow the same principle: install only the components needed for functionality you actually want. No Exhale/xHE-AAC integration is provided in v1.2.0.

