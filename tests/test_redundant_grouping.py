"""Reporter grouping must not silently become a numeric-zero string."""
import tempfile
import unittest
from pathlib import Path

from textscratch.diagnostics import DiagnosticContext
from textscratch.text_to_blocks import code_to_blocks


class RedundantGroupingTests(unittest.TestCase):
    def compile(self, expression):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / 'code.scratchblocks'
            path.write_text('set [result v] to ' + expression, encoding='utf-8')
            context = DiagnosticContext('Grouping')
            blocks = code_to_blocks(str(path), {'result': 'result', 'normal': 'normal'},
                                    {}, {'velocity': 'velocity'}, {}, {}, context)
            self.assertFalse(context.has_errors(), str(context.diagnostics))
            return blocks

    def evaluate(self, blocks, value, normal=1):
        payload = value[1]
        if isinstance(payload, list):
            if payload[0] == 12:
                return normal
            return float(payload[1])
        block = blocks[payload]
        inputs = block['inputs']
        if block['opcode'] == 'data_itemoflist':
            return [11, 8, 18][int(self.evaluate(blocks, inputs['INDEX'])) - 1]
        a = self.evaluate(blocks, inputs['NUM1'], normal)
        b = self.evaluate(blocks, inputs['NUM2'], normal)
        return {'operator_add': lambda: a+b, 'operator_subtract': lambda: a-b,
                'operator_multiply': lambda: a*b}[block['opcode']]()

    def test_redundant_grouping_keeps_every_collision_speed_term(self):
        expression = ('((((item [1] of [velocity v]) - [7]) * [0]) + '
                      '(((((item [2] of [velocity v]) - [3]) * [0])) + '
                      '((((item [3] of [velocity v]) - [2]) * (normal)))))')
        blocks = self.compile(expression)
        assign = next(b for b in blocks.values() if b['opcode'] == 'data_setvariableto')
        self.assertEqual(self.evaluate(blocks, assign['inputs']['VALUE']), 16)
        self.assertEqual(self.evaluate(blocks, assign['inputs']['VALUE'], -1), -16)
        self.assertEqual(sum(b['opcode'] == 'data_itemoflist' for b in blocks.values()), 3)

    def test_grouped_variable_is_still_a_variable(self):
        blocks = self.compile('(((normal)))')
        assign = next(b for b in blocks.values() if b['opcode'] == 'data_setvariableto')
        self.assertEqual(assign['inputs']['VALUE'][1], [12, 'normal', 'normal'])

    def test_parentheses_in_square_literal_stay_literal(self):
        blocks = self.compile('[(((normal)))]')
        assign = next(b for b in blocks.values() if b['opcode'] == 'data_setvariableto')
        self.assertEqual(assign['inputs']['VALUE'], [1, [10, '(((normal)))']])


if __name__ == '__main__':
    unittest.main()
