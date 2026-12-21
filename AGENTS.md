# Agent Instructions

## iOSOnAnd tracker

This port is tracked at https://hackios.appaiproxy.com/device/s20-fe (repo `LeSteakDePoulet/hakios-r8q`, phone `s20-fe`, iOS 27.2).

Follow the `iosonand-tracker` skill (`.claude/skills/iosonand-tracker/SKILL.md`; latest at https://hackios.appaiproxy.com/SKILL.md):
- Ask the user once how tracker updates and release posts should go (`auto`, `ask`, or `off`, saved in `~/.config/iosonand/agent-prefs.json`).
- Update the tracker after a verified phone boot or release according to their preference.
- Always ask the user and show the exact file and caption before uploading any image or video (even if updates are set to `auto`).
- Only claim what a log, capture, or pushed doc shows — never include personal data (serial numbers, emails, IMEIs) or vendor/proprietary files, and never commit `.env`, `cli.mjs`, or tracker tokens.
