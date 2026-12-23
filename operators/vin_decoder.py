"""基于 VIN 进行车辆属性解析（智己，2010–2039 款年周期）。"""
from operators.vin_as_time import parse_vin

SERIES = {"E3": "L7", "EH": "LS9", "EL": "LS8", "WL": "LS7", "WR": "LS6", "WT": "L6"}
POWER = {"0": "纯电", "3": "增程"}
SEATS = {"9": 5, "C": 6}
PLANTS = {"S": "上海临港", "Z": "郑州"}
YEARS = dict(zip("ABCDEFGHJKLMNPRSTVWXY123456789", range(2010, 2040)))


def decode_vin(vin: str | None) -> dict[str, str | int | bool | None]:
    """校验失败时不输出推断。未知车系不套用智己专属编码。"""
    result = dict(
        manufacturer=None, series=None, power_type=None, seat_count=None,
        vin_year=None, assembly_plant=None, production_sequence=None,
        estimated_production_date=None, battery_kwh=None, drive_type=None,
        product_version=None, checksum_valid=False,
    )
    if not isinstance(vin, str):
        return result
    code = vin.strip().upper()
    try:
        _, serial = parse_vin(code)
    except ValueError:
        return result
    result.update(manufacturer=code[:3], checksum_valid=True)
    if code[:3] != "LSJ" or code[3:5] not in SERIES:
        return result
    result.update(
        series=SERIES[code[3:5]], power_type=POWER.get(code[6]),
        seat_count=SEATS.get(code[7]), vin_year=YEARS.get(code[9]),
        assembly_plant=PLANTS.get(code[10]), production_sequence=serial,
    )
    return result
