# Privacy

Mechatronics Studio runs locally. Nothing is sent online unless you add an API key or ask for
something that needs the internet.

There are no usage statistics, no crash uploads and no update check. Crash reports and feedback
on AI answers are files on your computer; they go nowhere unless you send them yourself.

## What can go online, and only when you choose it

| What | When |
|---|---|
| Another AI assistant or service | You add its address, key or program. Your questions, the answers and what its tools read from the design then go to it. |
| The AI team | It uses the model server in `team.toml`: LM Studio on this computer (`http://localhost:1234`) unless you change it. |
| Plugins and generators | You install one from a web address. |
| Printables EasyPrint | You send a print there. |
| Firmware | You build with PlatformIO, which downloads its own compilers and libraries. |
| Web pages | You click a link; it opens in your browser. |

## What talks inside this computer

The app listens on `127.0.0.1` only, for its own tools and for assistants you allow, with a token.
Setup adds the engineering team to LM Studio's list of tool servers (`~/.lmstudio/mcp.json`) and
keeps a backup of that file; the uninstaller takes the entry out again.

## Where your data is

| What | Where |
|---|---|
| Settings and AI feedback | `%APPDATA%\MechatronicsStudio` |
| Crash reports, control files | `%LOCALAPPDATA%\MechatronicsStudio` |
| Projects of the engineering panels | `%USERPROFILE%\mstudio-team` |

A 👎 on an AI answer saves the question, the answer, the model, the department, the time and your
note in `feedback\feedback-YYYY-MM.jsonl`. **Settings › Privacy › Export feedback** copies them into
one file. Read it before you send it to anyone: it holds your own words.

## For people who build from source

The upstream code for usage statistics is behind the `usage-stats` cargo feature, which is off by
default here. Leave it off: its server address does not exist.
