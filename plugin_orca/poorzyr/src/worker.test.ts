import { assert, test } from 'orca/testing'
import { rutas } from './worker'

test('usa pythonw en Windows (sin consola) y python del .venv en Mac y Linux', () => {
  assert.ok(rutas('C:\\POORZYR', 'win32').python.endsWith('pythonw.exe'))
  assert.ok(rutas('/home/a/POORZYR', 'linux').python.endsWith('python'))
  assert.deepEqual(rutas('x').argumentos, ['-m', 'voz_poorzyr', '--enviar'])
})
