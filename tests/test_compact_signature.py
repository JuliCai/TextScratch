import contextlib
import io
import json
from pathlib import Path
import subprocess
import tempfile
import unittest
import zipfile

from textscratch.project_io import convert_project

RUNNER = Path(__file__).resolve().parents[1] / 'third_party/project_json_minimizer/compact_procedure_names.cjs'


class CompactSignatureTests(unittest.TestCase):
    def test_leading_argument_and_boolean_survive_compaction_and_legacy_import(self):
        mutation = {'proccode': '%s letters if %b', 'argumentids': '["a","b"]',
                    'argumentnames': '["count","flag"]', 'argumentdefaults':'["",false]', 'warp':'true'}
        blocks = {
            'def': {'opcode':'procedures_definition','inputs':{'custom_block':[1,'proto']},'topLevel':True,'x':0,'y':0},
            'proto': {'opcode':'procedures_prototype','parent':'def','inputs':{},'shadow':True,'mutation':mutation.copy()},
            'call': {'opcode':'procedures_call','inputs':{'a':[1,[10,'3']]},'topLevel':True,'x':100,'y':0,'mutation':mutation.copy()},
        }
        target = {'isStage':True,'name':'Stage','blocks':blocks,'variables':{},'lists':{},'broadcasts':{},
                  'sounds':[],'costumes':[],'comments':{},'currentCostume':0}
        project = {'targets':[target],'monitors':[],'extensions':[],'meta':{}}
        script = ("const project=JSON.parse(require('fs').readFileSync(0,'utf8'));"
                  "project.meta.textscratchProcedureNames={Stage:require(process.argv[1])(project.targets[0])};"
                  "process.stdout.write(JSON.stringify(project));")
        result = json.loads(subprocess.check_output(['node','-e',script,str(RUNNER)], input=json.dumps(project).encode()))
        blocks = result['targets'][0]['blocks']
        for key in ('proto','call'):
            self.assertEqual(blocks[key]['mutation']['proccode'],'p0 %s %b')
            blocks[key]['mutation']['proccode']='p0 %b'
        result['meta'].pop('textscratchProcedureNames')
        with tempfile.TemporaryDirectory() as tmp:
            src=Path(tmp)/'old.sb3'
            with zipfile.ZipFile(src,'w') as archive:
                archive.writestr('project.json',json.dumps(result))
                archive.writestr('textscratch-procedures.json',json.dumps({'Stage':{'p0 %b':mutation['proccode']}}))
            out=Path(tmp)/'out'
            with contextlib.redirect_stdout(io.StringIO()):
                convert_project(str(src),str(out))
            code=(out/'Stage/code.scratchblocks').read_text(encoding='utf8')
            self.assertIn('define p0 (count) <flag> #norefresh',code)
            self.assertIn('p0 [3] <>',code)
