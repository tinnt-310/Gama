"""Read sealed Native producer numbers with independent exact Decimal arithmetic."""
from decimal import Decimal, localcontext
from pathlib import Path
import hashlib
import json

BASE = Path(__file__).resolve().parent
ENERGY = ['ev_kwh', 'movement_kwh', 'transfer_loss_kwh', 'dock_loss_kwh']
TIME = ['travel_seconds', 'service_seconds', 'recharge_seconds', 'dock_wait_seconds', 'other_seconds']
TOTALS = ['movement_kwh', 'movement_m', 'ev_kwh', 'transfer_loss_kwh', 'grid_kwh', 'dock_loss_kwh'] + TIME
D = Decimal


def main():
    pair = json.loads((BASE / 'PAIRED_COLLECTION_RECEIPT.json').read_text())
    folder = Path(pair['jobs']['mobile_robot']['result']['folder'])
    ledger = folder / 'robot_ledger.json'
    rows = json.loads(ledger.read_text())
    reports = []
    with localcontext() as context:
        context.prec = 60
        def value(fields, key):
            return D.from_float(float.fromhex(fields[key]))
        for row in rows:
            state = row['state']
            cfg, exact = state['config'], state['telemetry_binary64']
            residuals = []
            for robot in state['robots']:
                fields = robot['telemetry_binary64']
                residuals.append(D(str(cfg['capacity_kwh'])) * D(str(cfg['initial_soc']))
                                 + value(fields, 'grid_kwh')
                                 - sum((value(fields, key) for key in ENERGY + ['energy']), D(0)))
            residual = (D(str(state['initial_kwh'])) + value(exact, 'grid_kwh')
                        - sum((value(exact, key) for key in ENERGY), D(0))
                        - sum((value(r['telemetry_binary64'], 'energy') for r in state['robots']), D(0)))
            aggregate = max(abs(value(exact, key)
                                - sum((value(r['telemetry_binary64'], key)
                                       for r in state['robots']), D(0))) for key in TOTALS)
            time_residual = (sum((value(exact, key) for key in TIME), D(0))
                             - D(len(state['robots'])) * D(604800))
            if (abs(residual) > D('1e-7') or max(map(abs, residuals)) > D('1e-7')
                    or abs(time_residual) > D('1e-6')):
                raise ValueError('Independent exact-decimal budget failed')
            reports.append(dict(name=row['name'], robots=len(state['robots']),
                station_energy_residual_kwh=str(residual),
                max_individual_energy_residual_kwh=str(max(map(abs, residuals))),
                station_time_budget_residual_seconds=str(time_residual),
                max_aggregate_residual_mixed_units=str(aggregate)))
    result = dict(status='INDEPENDENT_EXACT_DECIMAL_BUDGET_PASS',
        arithmetic='Decimal precision60, exact conversion of Native binary64 producer values; no production validator called',
        ledger_sha256=hashlib.sha256(ledger.read_bytes()).hexdigest(), stations=reports,
        physical_energy_tolerance_kwh='1e-7', physical_time_tolerance_seconds='1e-6',
        scientific_acceptance=False, dataset_modified=False)
    target = BASE / 'INDEPENDENT_DECIMAL_LEDGER_REVIEW.json'
    if target.exists() and json.loads(target.read_text()) != result:
        raise ValueError('Refuse to overwrite different independent evidence')
    if not target.exists():
        target.write_text(json.dumps(result, indent=2) + '\n')
    print(result['status'])


if __name__ == '__main__':
    main()
