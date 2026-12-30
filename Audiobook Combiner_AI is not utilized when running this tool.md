**The Audiobook Combiner and Metadata Fixer does not utilize AI or large language models (LLMs) during operation.** It is AI-assisted in its _development_, but it is not an AI-powered application.

## **1. Technologies used during operation**

| Technology         | Purpose                                                                                     |
| ------------------ | ------------------------------------------------------------------------------------------- |
| Python             | Application logic and workflow management                                                   |
| Tkinter            | Desktop graphical user interface                                                            |
| FFmpeg             | Audio combining, encoding, metadata modification, chapter insertion and subtitle extraction |
| FFprobe            | Reading and verifying media properties                                                      |
| AudioSilo Meta API | Online lookup of audiobook editions and chapter timings                                     |
| PyInstaller        | Packaging the portable Windows application                                                  |
| Markdown           | Research notes and documentation                                                            |

Users do **not** need:

* A ChatGPT, Google Gemini, Copilot, or other LLM account or subscription

* An AI provider's API key

* A locally installed LLM

* AI credits or tokens

* AI-specific hardware

## **2. Which functions require internet access?**

| Function                      | Internet required | AI used by application |
| ----------------------------- | ----------------- | ---------------------- |
| Combine audio files           | No                | No                     |
| Fix M4B metadata              | No                | No                     |
| Add periodic chapter markers  | No                | No                     |
| Add manually mapped chapters  | No                | No                     |
| Create chapter research notes | No                | No                     |
| Search online chapter catalog | Yes               | No                     |
| Extract embedded subtitles    | No                | No                     |

The online chapter search is a conventional database API lookup, not a request to an LLM.

## **3. How the Chapter Research Notes template is utilized**

The `templates\Chapter_Research_Notes.template.md` file is a plain Markdown document. It is **not an AI prompt**.

When a user selects **Create and open research notes**, the application:

1. Copies the template into a new, audiobook-specific Markdown file.

2. Automatically populates available information using the audio file's properties and embedded metadata:

   * Filename

   * File format

   * Duration

   * Title

   * Author

   * Narrator

3. Opens the document in the user's chosen Markdown editor.

4. Allows the user to manually record additional information about the audiobook edition, research sources and timing considerations.

### **How the application uses the completed notes**

The Python code uses regular expressions to extract two specific fields from the notes:

* ISBN

* ASIN (Amazon Standard Identification Number)

When supplied, these identifiers are included in the AudioSilo Meta search alongside the detected title, author, narrator, runtime and language.

**Audiobook file**

FFprobe reads embedded metadata and duration.

**Chapter Research Notes**

Python populates the template. The user adds optional edition identifiers.

**AudioSilo Meta API**

Searches for matching audiobook recordings and available chapter timings.

**User reviews and confirms the recording**

**FFmpeg creates the chaptered M4B**

No AI or LLM is invoked at any stage.

The remaining research notes serve as human-readable supporting documentation. They can also be preserved alongside the completed audiobook.

The user could independently use ChatGPT, Google Gemini, Claude, or any other capable LLM to help conduct that research, but that would be entirely optional and external to this application.
