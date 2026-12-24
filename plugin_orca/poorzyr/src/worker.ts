// POORZYR dentro de Orca: lo abre al abrir Orca, lo cierra al cerrarla y muestra un icono en la barra de estado.
// Clic en el icono (o «POORZYR: encender / apagar» en la paleta) lo enciende o lo apaga.
import { spawn, type ChildProcess } from 'node:child_process'
import { existsSync } from 'node:fs'
import { join } from 'node:path'
import type { OrcaWorkerApi } from 'orca/worker'

const ITEM = 'poorzyr'
let proceso: ChildProcess | null = null
let apagadoAMano = false

export function rutas(carpeta: string, plataforma = process.platform) {
  const python = plataforma === 'win32'
    ? join(carpeta, '.venv', 'Scripts', 'pythonw.exe') // sin ventana de consola
    : join(carpeta, '.venv', 'bin', 'python')
  return { python, argumentos: ['-m', 'voz_poorzyr', '--enviar'] }
}

export default async function activate(orca: OrcaWorkerApi): Promise<void> {
  const estado = (text: string, tone: 'neutral' | 'accent' | 'success' | 'warning' | 'danger', tooltip: string) =>
    orca.host.call('statusBar.update', { id: ITEM, text, tone, tooltip })

  const leer = async () => {
    const ajustes = await orca.settings.get()
    return {
      carpeta: String(ajustes.carpeta || (process.platform === 'win32' ? 'C:\\POORZYR' : join(process.env.HOME ?? '', 'POORZYR'))),
      alAbrir: ajustes.abrirConOrca !== false
    }
  }

  const encender = async () => {
    if (proceso) return
    const { carpeta } = await leer()
    const { python, argumentos } = rutas(carpeta)
    if (!existsSync(python)) {
      await estado('POORZYR: sin instalar', 'warning', `No encuentro ${python}. Instálalo con instalar.ps1 o cambia la carpeta en Ajustes.`)
      return
    }
    apagadoAMano = false
    const hijo = spawn(python, argumentos, {
      cwd: carpeta,
      env: { ...process.env, PYTHONPATH: carpeta, PYTHONIOENCODING: 'utf-8' },
      windowsHide: true,
      stdio: ['ignore', 'ignore', 'pipe']
    })
    proceso = hijo
    let error = ''
    hijo.stderr?.on('data', (d: Buffer) => { error = (error + d.toString()).slice(-400) })
    hijo.on('exit', (codigo: number | null) => {
      proceso = null
      if (apagadoAMano || codigo === 0) {
        void estado('POORZYR', 'neutral', 'Apagado. Clic para encender.')
      } else {
        const ultima = error.trim().split('\n').pop() ?? ''
        orca.log(`POORZYR terminó con código ${codigo}: ${error}`)
        void estado('POORZYR: error', 'danger', `Se cerró (${codigo}). ${ultima}`.slice(0, 256))
      }
    })
    await estado('POORZYR: escuchando', 'success', 'Encendido: di su nombre para hablarle. Clic para apagar.')
  }

  const apagar = async () => {
    if (!proceso) return
    apagadoAMano = true
    proceso.kill()
    proceso = null
    await estado('POORZYR', 'neutral', 'Apagado. Clic para encender.')
  }

  orca.commands.register('poorzyr.alternar', async () => (proceso ? apagar() : encender()))
  if ((await leer()).alAbrir) await encender()
  else await estado('POORZYR', 'neutral', 'Apagado. Clic para encender.')
}

export function deactivate(): void {
  // Orca se cierra o el plugin se apaga: POORZYR no sigue escuchando solo.
  apagadoAMano = true
  proceso?.kill()
  proceso = null
}
