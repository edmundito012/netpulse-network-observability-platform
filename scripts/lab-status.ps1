[CmdletBinding()]
param(
    [ValidatePattern("^[A-Za-z_][A-Za-z0-9_]*$")]
    [string]$DatabaseName = "netpulse_lab",

    [ValidateRange(1, 100)]
    [int]$MetricLimit = 5
)

$ErrorActionPreference = "Stop"

$repositoryRoot = Split-Path -Parent $PSScriptRoot
Push-Location $repositoryRoot

try {
    docker compose --profile lab ps

    $readiness = Invoke-RestMethod `
        -Uri "http://localhost:8000/health/ready" `
        -Method Get

    Write-Host ""
    Write-Host "Readiness: $($readiness.status)"
    Write-Host "Database health: $($readiness.database)"

    $databaseUser = (
        docker compose --profile lab exec -T postgres `
            printenv POSTGRES_USER
    ).Trim()

    if (-not $databaseUser) {
        throw "POSTGRES_USER is not available in the container."
    }

    Write-Host ""
    Write-Host "===== DEVICES ====="

    docker compose --profile lab exec -T postgres `
        psql `
        -U $databaseUser `
        -d $DatabaseName `
        -P pager=off `
        -c @"
SELECT
    id,
    name,
    ip_address,
    status,
    updated_at
FROM devices
ORDER BY id;
"@

    if ($LASTEXITCODE -ne 0) {
        throw "The device query failed."
    }

    Write-Host ""
    Write-Host "===== RECENT METRICS PER DEVICE ====="

    docker compose --profile lab exec -T postgres `
        psql `
        -U $databaseUser `
        -d $DatabaseName `
        -P pager=off `
        -c @"
WITH ranked_metrics AS (
    SELECT
        device_id,
        id,
        status,
        response_time_ms,
        packet_loss_percent,
        jitter_ms,
        checked_at,
        ROW_NUMBER() OVER (
            PARTITION BY device_id
            ORDER BY checked_at DESC, id DESC
        ) AS row_number
    FROM device_metrics
)
SELECT
    device_id,
    id,
    status,
    response_time_ms,
    packet_loss_percent,
    jitter_ms,
    checked_at
FROM ranked_metrics
WHERE row_number <= $MetricLimit
ORDER BY device_id, checked_at DESC, id DESC;
"@

    if ($LASTEXITCODE -ne 0) {
        throw "The metric query failed."
    }

    Write-Host ""
    Write-Host "===== RECENT SNMP SNAPSHOTS PER DEVICE ====="

    docker compose --profile lab exec -T postgres `
        psql `
        -U $databaseUser `
        -d $DatabaseName `
        -P pager=off `
        -c @"
WITH ranked_snapshots AS (
    SELECT
        device_id,
        id,
        sysdescr,
        sysuptime,
        syscontact,
        sysname,
        syslocation,
        collected_at,
        ROW_NUMBER() OVER (
            PARTITION BY device_id
            ORDER BY collected_at DESC, id DESC
        ) AS row_number
    FROM device_snmp_system_snapshots
)
SELECT
    device_id,
    id,
    sysdescr,
    sysuptime,
    syscontact,
    sysname,
    syslocation,
    collected_at
FROM ranked_snapshots
WHERE row_number <= $MetricLimit
ORDER BY device_id, collected_at DESC, id DESC;
"@

    if ($LASTEXITCODE -ne 0) {
        throw "The SNMP snapshot query failed."
    }

    Write-Host ""
    Write-Host "===== RECENT SNMP INTERFACE SAMPLES ====="

    docker compose --profile lab exec -T postgres `
        psql `
        -U $databaseUser `
        -d $DatabaseName `
        -P pager=off `
        -c @"
WITH ranked_samples AS (
    SELECT *,
        ROW_NUMBER() OVER (
            PARTITION BY device_id, interface_index
            ORDER BY collected_at DESC, id DESC
        ) AS row_number
    FROM device_snmp_interface_samples
)
SELECT device_id, interface_index, name, oper_status,
       in_octets, out_octets, collected_at
FROM ranked_samples
WHERE row_number <= $MetricLimit
ORDER BY device_id, interface_index, collected_at DESC, id DESC;
"@

    if ($LASTEXITCODE -ne 0) {
        throw "The SNMP interface query failed."
    }

    Write-Host ""
    Write-Host "===== LATEST SNMP INTERFACE TRAFFIC ====="

    $trafficCode = @(
        'import json'
        'from sqlalchemy import select'
        'from app.db.session import SessionLocal'
        'from app.models.device import Device'
        'from app.services.snmp_interface_traffic_query_service import get_latest_interface_traffic'
        'with SessionLocal() as db:'
        '    device_ids = list(db.scalars(select(Device.id).order_by(Device.id)))'
        '    for device_id in device_ids:'
        '        for row in get_latest_interface_traffic(db, device_id):'
        '            row["collected_at"] = row["collected_at"].isoformat()'
        '            for field in ("in_bps", "out_bps", "in_mbps", "out_mbps"):'
        '                if row[field] is not None:'
        '                    row[field] = str(round(row[field], 6))'
        '            print(json.dumps(row))'
    ) -join "`n"

    $trafficOutput = $trafficCode |
        docker compose --profile lab exec -T backend .venv/bin/python -

    if ($LASTEXITCODE -ne 0) {
        throw "The SNMP traffic query failed."
    }

    $trafficRows = @(
        foreach ($line in $trafficOutput) {
            if ($line.Trim()) {
                $line | ConvertFrom-Json
            }
        }
    )

    if ($trafficRows.Count -eq 0) {
        Write-Host "No interface samples available."
    }
    else {
        $trafficRows |
            Select-Object device_id, interface_index, name,
                in_bps, out_bps, in_mbps, out_mbps, collected_at |
            Format-Table -AutoSize
    }

    Write-Host ""
    Write-Host "===== ACTIVE ALERTS ====="

    docker compose --profile lab exec -T postgres `
        psql `
        -U $databaseUser `
        -d $DatabaseName `
        -P pager=off `
        -c @"
SELECT
    id,
    device_id,
    alert_type,
    severity,
    status,
    occurrence_count,
    message
FROM alerts
WHERE status IN ('OPEN', 'ACKNOWLEDGED')
ORDER BY device_id, id;
"@

    if ($LASTEXITCODE -ne 0) {
        throw "The alert query failed."
    }
}
finally {
    Pop-Location
}