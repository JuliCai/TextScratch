'use strict';

// Scratch treats argument markers as part of a procedure's identity. A marker
// may be the very first token or immediately follow punctuation.
module.exports = function compactProcedureNames(target) {
    const renamed = new Map();
    const aliases = {};
    const blocks = Object.values(target.blocks || {});
    for (const block of blocks) {
        if (block.opcode !== 'procedures_prototype' || !block.mutation) continue;
        const original = block.mutation.proccode;
        const markers = original.match(/%[snb]/g) || [];
        const compact = ['p' + renamed.size.toString(36), ...markers].join(' ');
        renamed.set(original, compact);
        aliases[compact] = original;
    }
    for (const block of blocks) {
        if (block.mutation && renamed.has(block.mutation.proccode)) {
            block.mutation.proccode = renamed.get(block.mutation.proccode);
        }
    }
    return aliases;
};
