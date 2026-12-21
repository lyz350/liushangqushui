# -*- coding: utf-8 -*-
"""R10 operating conditions, independent of the design-flow hydraulic checks.

All levels in dB(A), Q in m³/h. Preference band only (JASA 2010, 2013),
not a guarantee of audibility. Calibrate both microphones and the plate in situ.
This module is also imported in Rhino 8 Python 3, with no third-party packages.
"""
from collections import Counter, deque
from dataclasses import replace
import math

import channel_banks

FLOWS = (130, 173, 216)
LISTENERS = {
    "reading": (13.13, 3.70, 1.00),
    "tier2": (18., 2.95, 1.00),
    "bridge": (31.60, 6.70, 1.90),
    "tier1": (26., 7., .50),
}
LABELS = ("南臂阅读台", "二级南缘", "东桥中点", "跌水旁一级")
REFERENCE = LISTENERS["tier1"]
ROAD_Y = -3.
# 假设课间，分为早间、上午课间、午间、下午课间与放学。分钟，半开区间。
PEAKS = ((450, 480), (525, 535), (580, 600), (645, 655), (700, 750),
         (825, 835), (880, 900), (945, 955), (1000, 1050))


def water_level(p, flow, teeth=False):
    """Steady reference sound pressure, power proportional to flow (assumption)."""
    if not math.isfinite(flow) or flow <= 0:
        raise ValueError("Positive flow required")
    gain = p.tooth_gain_db if teeth and flow == FLOWS[-1] and p.tooth_plate_enabled else 0.
    return p.water_ref_dba + 10.*math.log10(flow/FLOWS[-1]) + gain


def differential(a, b, k=1.):
    """Use calibrated 1-min Leq, not a dB subtraction. Reject residuals <10% of A."""
    if any(v is None or not math.isfinite(v) for v in (a, b, k)) or k <= 0:
        return None
    corrected = b + 10*math.log10(k)
    if corrected >= a:
        return None
    remaining = 1. - 10**((corrected-a)/10.)
    return a + 10*math.log10(remaining) if remaining >= .10 else None


def target(n):
    return n-3., n


def request(p, n, previous=None):
    """Nearest to N-1.5, retaining the previous side of a threshold within ±0.3 dB."""
    levels = [water_level(p, q) for q in FLOWS]
    thresholds = [(a+b)/2 + 1.5 for a, b in zip(levels, levels[1:])]
    if previous is not None:
        half = p.pump_hysteresis_db / 2
        thresholds = [t + (half if previous <= i else -half) for i, t in enumerate(thresholds, 1)]
    return 1 + sum(n > t for t in thresholds)


def need_plate(p, gear, noise):
    return bool(p.tooth_plate_enabled and gear == 3 and water_level(p, FLOWS[-1]) < noise-3.)


def weirs(p):
    """Equivalent sources at half drop on each rated jet, fixed across settings.

    Holding position fixed isolates the change in sound power with flow. x varies
    with flight time, so the half-height abscissa is reached at sqrt(1/2).
    """
    from liushang_core import SiteGeometryBuilder, WaterLoopModel
    rated = replace(p, pump_flow_m3s=FLOWS[-1] / 3600.)
    jets = WaterLoopModel(rated, SiteGeometryBuilder(rated)).evaluate_hydraulics()["nappes"]
    return [(j["lip_x"]-j["throw_m"]/math.sqrt(2), p.cascade_center_y,
             .5*(j["lip_top_z"]+j["tail_z"])) for j in jets]


def listener_levels(p, n, gear, teeth, sources=None):
    """Incoherent direct field. Line source -10 log r, free-field points -20 log r.
    Optional small ripple sources at stone tips, assumed 38 dBA each at 1 m at Q3.
    The 58.2 calibration includes ripples. Only the three falls respond to the plate.
    """
    b = p.resolve_crowd_flow().effective_channel_width_b
    a = channel_banks.projection(p, b)
    stones = [(channel_banks.FIRST_X + i*channel_banks.PITCH_M,
               p.south_margin + (a if not i % 2 else b-a), 0.)
              for i in range(channel_banks.COUNT)] if a else []
    if sources is None:
        sources = weirs(p)

    def point_factor(point, sources):
        return sum(1/max(1., math.dist(point, s))**2 for s in sources)

    def road_distance(point):
        return math.hypot(point[1]-ROAD_Y, point[2]-.5)

    ripple = 10**(38./10) * (a/.82)**2
    base = 10**(p.water_ref_dba/10) - ripple*point_factor(REFERENCE, stones)
    strength = base / point_factor(REFERENCE, sources)
    if teeth and gear == 3 and p.tooth_plate_enabled:
        strength *= 10**(p.tooth_gain_db/10)
    output = {}
    for key, point in LISTENERS.items():
        traffic = n - 10*math.log10(road_distance(point)/road_distance(REFERENCE))
        power = strength*point_factor(point, sources) + ripple*point_factor(point, stones)
        water = 10*math.log10(power*FLOWS[gear-1]/FLOWS[-1])
        difference = water - traffic
        output[key] = {
            "noise_dba": round(traffic, 3), "water_dba": round(water, 3),
            "difference_db": round(difference, 3),
            "margin_db": round(difference+3, 3), "upper_margin_db": round(-difference, 3),
            "in_band": -3-1e-10 <= difference <= 1e-10,
        }
    return output


def steady(p, n=None):
    """Instant selection for the GH slider. No invented timer history."""
    n = p.environment_noise_dba if n is None else n
    gear = request(p, n)
    teeth = need_plate(p, gear, n)
    points = listener_levels(p, n, gear, teeth)
    return {"noise_dba": n, "target_dba": target(n), "gear": gear, "flow_m3h": FLOWS[gear-1],
            "teeth": teeth, "water_dba": points["tier1"]["water_dba"], "listeners": points}


def peak(minute):
    return any(a <= minute % 1440 < b for a, b in PEAKS)


def feedforward(minute):
    if peak(minute):
        return 3
    return 2 if 420 <= minute % 1440 < 1080 else 1


def assumed_noise(minute):
    """Hypothetical daily background at A. Replace by field Leq,1min."""
    m = minute % 1440
    if peak(m):
        level = 62.6 if 700 <= m < 750 else 61.65
    elif m < 360 or m >= 1320:
        level = 53.
    elif m < 420 or m >= 1080:
        level = 56.7
    else:
        level = 58.85 if not (750 <= m < 780) else 60.4
    return level + .30*math.sin(math.tau*m/43) + .13*math.sin(math.tau*m/13)


class Controller:
    """One call per Leq minute. A hard fault or 30 consecutive biased readings
    latch schedule-only operation until manual reset. Plate closes on loss of input.
    """
    def __init__(self, p):
        self.p = p
        self.gear = None
        self.switches = deque()
        self.plate = False
        self.last_plate_on = -10000
        self.bad_minutes = 0
        self.failed = False

    def tick(self, minute, a, b, bias_db=0.):
        p = self.p
        n = differential(a, b, p.mic_energy_k)
        self.bad_minutes = self.bad_minutes+1 if abs(bias_db) > 5 else 0
        self.failed |= n is None or self.bad_minutes >= 30 or not math.isfinite(bias_db)
        wanted = feedforward(minute) if self.failed else request(p, n, self.gear)
        while self.switches and self.switches[0] <= minute-60:
            self.switches.popleft()
        if self.gear is None:
            self.gear, self.started = wanted, minute
        elif (wanted != self.gear and minute-self.started >= p.min_dwell_min
              and len(self.switches) < p.switches_per_hour):
            self.gear, self.started = wanted, minute
            self.switches.append(minute)
        # The actuator has a separate re-arm lock. Stow immediately on a fault
        # or when the smooth sheet suffices. Never open in gears 1 or 2.
        if self.failed or not need_plate(p, self.gear, n):
            self.plate = False
        elif not self.plate and minute-self.last_plate_on >= p.min_dwell_min:
            self.plate, self.last_plate_on = True, minute
        return self.gear, self.plate, self.failed


def operating_points(p):
    """Clean/dirty assumptions per conflict #3. Hypothetical 50 Hz H-Q curve
    H=4(f/50)^2-1.40(Q/216)^2. 70% hydraulic, 90% motor+VFD efficiency.
    """
    from liushang_core import SiteGeometryBuilder, WaterLoopModel
    result = []
    for gear, q in enumerate(FLOWS, 1):
        r = q/216.
        par = replace(p, pump_flow_m3s=q/3600.)
        hyd = WaterLoopModel(par, SiteGeometryBuilder(par)).evaluate_hydraulics()
        bank = hyd["banks"]
        extra = 4.6*hyd["v_pipe_mps"]**2/(2*9.81)

        def duty(strainer):
            h = 1.10*(hyd["total_head_m"] + strainer*r*r + extra)
            f = 50*math.sqrt((h+1.40*r*r)/4.)
            shaft = 9.81*(q/3600.)*h/.70
            return round(h, 3), round(f, 2), round(shaft, 4)

        head, hz, kw = duty(.30)
        dirty, dirty_hz, dirty_kw = duty(1.0)
        # At the crest, estimate sheet thickness from q/(b*sqrt(2gH)).
        # The Francis head is not the thickness of the falling sheet.
        nappe = 1000*q/3600./p.weir_width_bw/math.sqrt(2*9.81*hyd["weir_nappe_head_mm"]/1000)
        result.append({
            "gear": gear, "flow_m3h": q, "water_dba": round(water_level(p, q), 3),
            "total_head_m": head, "frequency_hz": hz, "shaft_kw": kw,
            "electric_kw": round(kw/.90, 4), "shutoff_m": round(4*(hz/50)**2, 3),
            "clean_ok": 4*(hz/50)**2 > abs(p.pool_water_z) and hz <= 50 and kw <= 3.,
            "dirty_m": dirty, "dirty_hz": dirty_hz, "dirty_shaft_kw": dirty_kw,
            "dirty_ok": dirty_hz <= 50 and dirty_kw <= 3.,
            "sheet_mm": round(nappe, 2), "assumed_continuous": nappe >= 10.,
            "head_mm": hyd["weir_nappe_head_mm"], "channel_time_s": hyd["channel_time_s"],
            "visible_length_m": hyd["visible_length_m"], "visible_ratio_pct": hyd["visible_ratio_pct"],
            "geometry_check": hyd["geometry_check"], "nappes": hyd["nappes"],
            "visible_min": hyd["visible_cycle_min"], "cycle_min": hyd["total_cycle_min"], **bank})
    return result


def daily_simulation(p, trace=False):
    """Compare like-for-like 24 h main pump electricity (auxiliaries excluded)."""
    ctrl = Controller(p)
    modes = operating_points(p)
    rows, events = [], []
    sources = weirs(p)
    feedback = water_level(p, FLOWS[0])
    counts, satisfied, constant = Counter(), Counter(), Counter()
    last = None
    plate_minutes = plate_cycles = switches = 0
    energy = 0.
    for m in range(1440):
        n = assumed_noise(m)
        a = 10*math.log10(10**(n/10) + 10**(feedback/10))
        b = feedback - 10*math.log10(p.mic_energy_k)
        gear, teeth, failed = ctrl.tick(m, a, b)
        points = listener_levels(p, n, gear, teeth, sources)
        feedback = points["tier1"]["water_dba"]
        fixed = listener_levels(p, n, 3, False, sources)
        if (gear, teeth) != last:
            events.append(("%02d:%02d" % divmod(m, 60), gear, teeth))
            switches += int(last is not None and last[0] != gear)
            plate_cycles += int(teeth and (last is None or not last[1]))
        last = gear, teeth
        plate_minutes += int(teeth)
        counts[gear] += 1
        energy += modes[gear-1]["electric_kw"]/60
        for key in points:
            satisfied[key] += int(points[key]["in_band"])
            constant[key] += int(fixed[key]["in_band"])
        if trace:
            rows.append((m, n, gear, int(teeth), points["tier1"]["water_dba"], int(failed)))
    full = modes[-1]["electric_kw"]*24
    result = {"minutes": [counts[g] for g in (1, 2, 3)], "switches": switches,
              "plate_minutes": plate_minutes, "plate_cycles": plate_cycles,
              "in_band_pct": {k: round(v/14.4, 2) for k, v in satisfied.items()},
              "fixed_in_band_pct": {k: round(v/14.4, 2) for k, v in constant.items()},
              "kwh": round(energy, 2), "fixed_kwh": round(full, 2),
              "saving_pct": round(100*(1-energy/full), 2), "events": events}
    if trace:
        result["trace"] = rows
    return result
