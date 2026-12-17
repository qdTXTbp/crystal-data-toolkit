"""Read GSAS-II ExportPowderReflCSV for ordinary single-wavelength powder data."""
import csv
from io import StringIO
import math

from . import analysis

HEADER = ["h", "k", "l", "d-sp", "2-theta", "F_obs", "F_calc", "phase",
          "mult", "sig", "gam", "FWHM", "Prfo", "phase #"]
FIELDS = ["phase_id", "phase_name", "h", "k", "l", "d_A", "two_theta_deg",
          "F_obs", "F_calc", "phase_deg", "mult", "sig_deg", "gam_deg",
          "FWHM_deg", "Prfo"]
MAX_PHASES = 12
MAX_REFLECTIONS = 50000
ANGLE_TOLERANCE = .02  # consistency screen only, not a refinement criterion


def safe_name(name):
    # Phase summaries also flow through the generic publication CSV writer.
    return "'" + name if name.lstrip().startswith(("=", "+", "-", "@")) else name


def check_angle(d, angle, wave, zero):
    # Check 2 d sin(theta) against lambda. The d and 2-theta columns have
    # five decimals. Work in sine space, including near back-scattering.
    corrected = angle - zero
    if not (0 < corrected < 180 and 0 < angle < 180 and 0 < d < 1e7):
        return False
    margin = ANGLE_TOLERANCE + 5.51e-6
    lo = 2 * (d - 5.01e-6) * math.sin(math.radians(max(corrected - margin, 0) / 2))
    hi = 2 * (d + 5.01e-6) * math.sin(math.radians(min(corrected + margin, 180) / 2))
    return lo - 5.01e-7 <= wave <= hi + 5.01e-7


def reflection(cells, line, index, name, wave, zero):
    try:
        if len(cells) != len(HEADER) or cells[-1] != str(index):
            raise ValueError
        h, k, l = map(int, cells[:3])
        mult = int(cells[8])
        if not 0 < max(abs(h), abs(k), abs(l)) < 10**6 or not 0 < mult < 10**6:
            raise ValueError
        d, angle, obs, calc, phase = map(analysis.finite, cells[3:8])
        sig, gam, width, prfo = map(analysis.finite, cells[9:13])
        if max(map(abs, (obs, calc, phase, prfo))) > 1e80:
            raise ValueError
    except (ValueError, OverflowError):
        raise ValueError(f"反射表第 {line} 条记录的列数、相号、hkl、重数或数值异常。") from None
    if not (0 <= gam <= width < 180 and 0 < sig <= width):
        raise ValueError(f"反射表第 {line} 条记录的 sig、gam 或 FWHM 不符合度制峰宽。")
    if not check_angle(d, angle, wave, zero):
        raise ValueError(f"反射表第 {line} 条记录的 d (Å)、2θ (°)、零点或波长不符。请核对单位和样品位移。")
    return dict(zip(FIELDS, (index, name, h, k, l, d, angle, obs, calc, phase, mult,
                             sig, gam, width, prfo), strict=True))


def parse_reflections(table, histogram, wave, zero, xs):
    if table["kind"] != "table" or table["suffix"] != ".csv":
        raise ValueError("请将 GSAS-II 的 reflection list CSV file 作为普通表格归档。")
    phases, rows, positions = [], [], []
    block = -1
    for line, row in enumerate(analysis.tabular(table["content"], ".csv"), 1):
        cells = [s.strip() for s in row]
        if line == 1:
            if cells != ["Histogram", histogram]:
                raise ValueError("反射表与 Powder CSV 的 Histogram 不一致。")
        elif line == 2:
            if cells != ["Phase name", "phase #"]:
                raise ValueError("需要 GSAS-II 粉末反射表的 Phase name 和 phase # 对照。")
        elif cells == HEADER:
            block += 1
            if block >= len(phases):
                raise ValueError("反射分组数超过声明的相数。")
        elif cells[:3] == HEADER[:3]:
            raise ValueError("仅支持常规三指数 hkl 和 2-theta，暂不支持 TOF 或调制相。")
        elif block < 0:
            if (len(cells) != 2 or not 0 < len(cells[0]) <= 120 or cells[0] in phases
                    or cells[1] != str(len(phases)) or len(phases) >= MAX_PHASES):
                raise ValueError(f"反射表需有 1–{MAX_PHASES} 个不重名的相，phase # 从 0 连续编号。")
            phases.append(cells[0])
            positions.append([])
        else:
            if len(rows) >= MAX_REFLECTIONS:
                raise ValueError(f"一次最多复核 {MAX_REFLECTIONS} 条反射。")
            item = reflection(cells, line, block, phases[block], wave, zero)
            positions[block].append(item["two_theta_deg"])
            rows.append(item)
    if not phases or block + 1 != len(phases) or not rows:
        raise ValueError("反射表缺少反射或有相分组不完整。")
    summaries = []
    for index, (name, angles) in enumerate(zip(phases, positions)):
        visible = [x for x in angles if xs[0] - 5.01e-6 <= x <= xs[-1] + 5.01e-6]
        summaries.append({"相号": index, "相名": safe_name(name), "反射数": len(angles), "谱内反射数": len(visible),
                          "谱内最小 2θ (°)": min(visible, default=None),
                          "谱内最大 2θ (°)": max(visible, default=None)})
    if not any(item["谱内反射数"] for item in summaries):
        raise ValueError("反射表没有落入当前原件 2θ 范围的反射。")
    return rows, summaries


def reflections_csv(rows):
    stream = StringIO(newline="")
    writer = csv.DictWriter(stream, fieldnames=FIELDS)
    writer.writeheader()
    for row in rows:
        writer.writerow(dict(row, phase_name=safe_name(row["phase_name"])))
    return stream.getvalue().encode("utf-8-sig")
