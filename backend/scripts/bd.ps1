<#
.SYNOPSIS
  Operaciones de migración por rama (docs/06-estandares/base-de-datos.md).

.EXAMPLE
  .\scripts\bd.ps1 estado
  .\scripts\bd.ps1 actualizar
  .\scripts\bd.ps1 retroceder 0001
  .\scripts\bd.ps1 crear agregar_columna_x
  .\scripts\bd.ps1 crear esquema_inicial_mvp 0001
  .\scripts\bd.ps1 verificar
  .\scripts\bd.ps1 unificar
  .\scripts\bd.ps1 sembrar
#>
param(
    [Parameter(Position = 0, Mandatory = $true)]
    [ValidateSet('estado', 'actualizar', 'retroceder', 'crear', 'verificar', 'unificar', 'sembrar')]
    [string]$Accion,

    [Parameter(Position = 1)]
    [string]$Argumento,

    [Parameter(Position = 2)]
    [string]$RevId
)

$ErrorActionPreference = 'Stop'

function Invoke-Alembic {
    param([string[]]$Argumentos)
    # Alembic escribe su registro INFO en stderr: en PowerShell 5.1 eso no debe cortar el script.
    # El éxito lo decide solo el código de salida.
    $preferenciaAnterior = $ErrorActionPreference
    $ErrorActionPreference = 'Continue'
    try {
        & python -m alembic @Argumentos
    }
    finally {
        $ErrorActionPreference = $preferenciaAnterior
    }
    if ($LASTEXITCODE -ne 0) {
        throw "alembic $($Argumentos -join ' ') terminó con código $LASTEXITCODE"
    }
}

Push-Location (Split-Path -Parent $PSScriptRoot)
try {
    switch ($Accion) {
        'estado' {
            Write-Host 'Revisión aplicada en la base:'
            Invoke-Alembic @('current', '--verbose')
            Write-Host 'Cabezas disponibles en el código:'
            Invoke-Alembic @('heads', '--verbose')
        }
        'actualizar' {
            Invoke-Alembic @('upgrade', 'head')
        }
        'retroceder' {
            if (-not $Argumento) { throw 'Indica la revisión destino: .\scripts\bd.ps1 retroceder <rev|base>' }
            Invoke-Alembic @('downgrade', $Argumento)
        }
        'crear' {
            if (-not $Argumento) { throw 'Indica el slug en snake_case: .\scripts\bd.ps1 crear <slug> [revId]' }
            $argumentos = @('revision', '--autogenerate', '-m', $Argumento)
            if ($RevId) { $argumentos += @('--rev-id', $RevId) }
            Invoke-Alembic $argumentos
            Write-Host 'Revisa a mano la migración generada (permisos, extensiones y downgrade) antes de aplicarla.'
        }
        'verificar' {
            Invoke-Alembic @('check')
        }
        'unificar' {
            Invoke-Alembic @('merge', 'heads', '-m', 'unificar_cabezas')
        }
        'sembrar' {
            # Solo bases locales: el script se niega a ejecutarse contra otra URL.
            & python -m scripts.semilla_desarrollo
            if ($LASTEXITCODE -ne 0) { throw "La semilla terminó con código $LASTEXITCODE" }
        }
    }
}
finally {
    Pop-Location
}
