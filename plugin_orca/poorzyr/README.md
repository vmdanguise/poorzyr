# Plugin POORZYR para Orca

Abre POORZYR al abrir Orca y lo cierra al cerrarla. Pone un icono **🤖 POORZYR** en la barra de estado:

| Icono | Significa |
|---|---|
| POORZYR: escuchando (verde) | encendido; clic para apagar |
| POORZYR (gris) | apagado; clic para encender |
| POORZYR: error (rojo) | se cerró solo; el motivo aparece al pasar el ratón |
| POORZYR: sin instalar | no encuentra `.venv` en la carpeta |

También está en la paleta: «POORZYR: encender / apagar». En Ajustes → Plugins → POORZYR se elige la carpeta
(vacía = `C:\POORZYR` o `~/POORZYR`) y si se enciende al abrir Orca.

Instalar (lo hace `instalar.ps1`; Orca pide aprobar que el plugin ejecute código):

```powershell
orca plugin install D:\poorzyr\plugin_orca\poorzyr --json
```

Probar: `orca plugin validate .` y `orca plugin test .`.
