const assert = require('node:assert/strict');
const {before, test} = require('node:test');
const fs = require('node:fs');
const path = require('node:path');
const {Registry, parseRawGrammar} = require('vscode-textmate');
const {loadWASM, OnigScanner, OnigString} = require('vscode-oniguruma');

let grammar;
before(async () => {
  const bytes = fs.readFileSync(require.resolve('vscode-oniguruma/release/onig.wasm'));
  await loadWASM(bytes.buffer.slice(bytes.byteOffset, bytes.byteOffset + bytes.byteLength));
  const registry = new Registry({
    onigLib: Promise.resolve({createOnigScanner: p => new OnigScanner(p), createOnigString: s => new OnigString(s)}),
    loadGrammar: async scope => scope === 'source.scratchblocks'
      ? parseRawGrammar(fs.readFileSync(path.join(__dirname, '../syntaxes/scratchblocks.tmLanguage.json'), 'utf8'), 'grammar.json') : null,
  });
  grammar = await registry.loadGrammar('source.scratchblocks');
});

function hasScope(line, text, scope) {
  const offset = line.indexOf(text);
  assert(offset >= 0, text);
  const token = grammar.tokenizeLine(line).tokens.find(t => t.startIndex <= offset && t.endIndex > offset);
  assert(token.scopes.includes(scope), `${text}: expected ${scope}, got ${token.scopes}`);
}

test('include path and trailing comment', () => {
  const line = '#include coolness/yay/no // note';
  hasScope(line, '#include', 'keyword.control.import.scratchblocks');
  hasScope(line, 'coolness/yay/no', 'string.unquoted.path.scratchblocks');
  hasScope(line, '// note', 'comment.line.double-slash.scratchblocks');
});

test('procedure signature, parameter and warp directive', () => {
  const line = 'define SSP math rotate (angle) #norefresh';
  hasScope(line, 'define', 'storage.type.function.scratchblocks');
  hasScope(line, 'SSP', 'entity.name.function.scratchblocks');
  hasScope(line, 'angle', 'variable.parameter.scratchblocks');
  hasScope(line, '#norefresh', 'storage.modifier.norefresh.scratchblocks');
});

test('events, arguments, numbers and literal escapes', () => {
  hasScope('when I receive [Phys Tick v]', 'when', 'keyword.control.event.scratchblocks');
  hasScope('say (join {name} [hello])', 'name', 'variable.parameter.scratchblocks');
  hasScope('move [-001.2e3] steps', '-001.2e3', 'constant.numeric.scratchblocks');
  hasScope('say [hi \\] // still a literal]', '//', 'string.quoted.other.scratchblocks');
  hasScope('say [https://example.test]', '//', 'string.quoted.other.scratchblocks');
});

test('comparisons remain inside nested booleans', () => {
  const line = 'if <<(speed) > [2]> and <(fuel) < [10]>> then';
  hasScope(line, 'if', 'keyword.control.scratchblocks');
  hasScope(line, '> [2]', 'keyword.operator.scratchblocks');
  hasScope(line, '< [10]', 'keyword.operator.scratchblocks');
  hasScope(line, 'speed', 'variable.other.reporter.scratchblocks');
  hasScope(line, 'fuel', 'variable.other.reporter.scratchblocks');
});

test('line-scoped strings and comments cannot bleed into the next line', () => {
  for (const first of ['say [unclosed', '// comment', '#include physics']) {
    const state = grammar.tokenizeLine(first).ruleStack;
    const result = grammar.tokenizeLine('say {next}', state);
    assert(!result.tokens.some(t => t.scopes.some(s => s.startsWith('comment.') || s.startsWith('string.'))));
  }
});
