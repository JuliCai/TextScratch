# TextScratch: Scratchblocks

Syntax highlighting for `.scratchblocks` source files, including TextScratch's
`#include module/path`, `#norefresh`, and `{argument}` syntax. Uses your current
VS Code theme. This declarative language extension runs no extension code.

Includes comments (`//`), event hats, custom block definitions and parameters,
control flow, square-bracket literals and dropdowns, numbers, colors, nested
reporters and boolean expressions. Also provides comment toggling, bracket
matching, four-space indentation, and control-block folding. It does not compile
or diagnose Scratchblocks, resolve custom calls, or navigate include paths.

## Build and install

From this directory, with Node.js and VS Code's `code` CLI available:

```sh
npm ci
npm test
npm run package
code --install-extension textscratch-scratchblocks-0.1.0.vsix
```

Alternatively, package without installing this directory's development dependencies:

```sh
npm exec --yes --package=@vscode/vsce -- vsce package --no-dependencies
```

Open a `.scratchblocks` file. The language indicator should read **Scratchblocks**.
If an existing editor window does not pick up the new grammar, use **Developer:
Reload Window**. Use **Developer: Inspect Editor Tokens and Scopes** to inspect
highlighting in your chosen theme.

This package is installed from the local VSIX; it is not published to the
Marketplace. Tests use VS Code's TextMate/Oniguruma tokenizer to check actual
scopes, escaped literals, comparisons, and nested expressions.
