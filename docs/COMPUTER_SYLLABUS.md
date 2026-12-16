# Computer syllabus, Classes 5 to 12

Everything comes from one file: `pragya-app/ui/content/syllabus.json` (8 classes, 283 topics). It works fully offline.

| Class | Follows | Topics |
|---|---|---|
| 5, 6, 7, 8 | CBSE Computational Thinking and AI, plus computer basics | 20, 23, 24, 24 |
| 9, 10 | CBSE Computer Applications (165) | 37, 35 |
| 11, 12 | CBSE Computer Science (083) and Informatics Practices (065) | 63, 57 |

NCERT has computer textbooks only for Classes 11 and 12.

- **The class decides.** The class in the student's profile picks the dashboard and the answers. Every student can open
  every other class from the class page.
- **Own words only.** Topics follow the official lists. Do not paste text from NCERT or CBSE books: NCERT does not
  allow its books inside software.
- **Teacher check.** The notes are not yet checked by a computer teacher (`"reviewed": false`).

## How it is built

Class → units with marks (`parts`) → chapters (`units`) → topics (`cards`).

- Each topic is one lesson: explanation, key points, "which one is correct", two questions, a task to try.
- Each chapter ends with a test (`<chapter id>_test`), made from its topics.
- "Read the notes" shows a whole chapter on one page.

A topic has: `goal`, `say` (the explanation), `points` (3 to 5), `simple`, `example`, `code` (optional), `wrong` and
`right` (a common mistake and its correction), `try`, `quiz` (2 questions) and `ask` (how students ask for it, in
English, Hinglish and Hindi). Two lists apply to all topics: `stop` (words that mean nothing in a question) and
`same` (one word written two ways, such as रैम and RAM).

## How a question is answered (RAG)

This uses the ideas of AI Tutor's RAG, with keyword search (BM25) in place of its embedding model, which needs about
750 MB of memory.

1. A question fully about a topic of the student's class gets that topic's checked text at once. No AI is needed.
2. Other questions search all the notes. The student's own class counts 1.6 times as much.
3. The best notes go to the offline AI, which may answer only from them. The answer links to the topic's lesson.
4. If the AI is off, slow or refuses, the best matching note is read out, if one fits well.

The code is `pragya/syllabus.py` and `ui/js/syllabus.js`. They must give the same result; a test compares them.

## Change a topic

1. Edit the topic in `syllabus.json`. Do not change an `id`: progress is saved under it.
2. Raise `version` (for example `2026.12.18`). Laptops only take a higher version.
3. Run the tests from `pragya-app`: `.\.venv\Scripts\python -m unittest tests.test_syllabus`

## How it reaches laptops

- With an app update or the pendrive installer, as before. The new format needs the new app version.
- Or by sync: laptops ask `GET /syllabus` at most every 6 hours, keep the new copy, and use it offline. The server
  reads `sync-backend/syllabus.json`, or the app's own file if that is missing. If the host only deploys the
  `sync-backend` folder, copy the file there. A broken or older file is never used.
