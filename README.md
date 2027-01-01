# propsearch

A skill for desktop AI agents. Ask about any prop trading firm and get its prices and rules from the firm's official website only, with a quote behind every value, plus a black PDF report.

## Install

```
npx skills add MR-5OBOT/propsearch -g
```

Pick your agent when it asks: Claude Code, Codex and others. Then start a new session.

To update it later: `npx skills update -g`

## You need

- Node, only to install
- Python 3.9 or newer, no extra packages
- Chrome, Edge, Brave or Chromium

It works on Linux, Mac and Windows and finds the browser by itself. If yours is in an unusual place, set `PROPSEARCH_BROWSER` to its full path.

## Use

Ask in plain words:

- `check the price of the5ers summer plan 100k`
- `ftmo rules`
- `can I join ftmo from spain`
- `compare 100k prices: ftmo and the5ers`

The PDF is saved in `Documents/propsearch`.

## Good to know

- It reads public pages only. If a site blocks it, it says so and doesn't work around it.
- It asks which country you live in, and checks if the firm accepts people from there.
- It is not linked to any prop firm and is not financial advice. The price at checkout is the final one.

## Test

```
python3 scripts/test_propsearch.py
python3 scripts/test_browser.py
```

[MIT license](LICENSE)
