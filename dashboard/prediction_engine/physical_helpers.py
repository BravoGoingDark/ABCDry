import numpy as np
import pandas as pd
from scipy import stats as scipy_stats


OM_MAX_PCT = 8.0   # Saxton & Rawls (2006) fitted OM up to 8 % w; beyond it the equations extrapolate


def _saxton_rawls_inputs(sand_pct, clay_pct, silt_pct, organic_matter_pct):
    """Sand and clay as fractions of the mineral fine earth (normalised so that
    sand + silt + clay = 1) and organic matter in % by weight, clamped to the
    range the equations were fitted on."""
    total = float(sand_pct or 0) + float(clay_pct or 0) + float(silt_pct or 0)
    if total <= 0:
        raise ValueError('Soil texture needs sand, silt and clay percentages.')
    s = float(sand_pct or 0) / total
    c = float(clay_pct or 0) / total
    om = min(max(float(organic_matter_pct or 0), 0.0), OM_MAX_PCT)
    return s, c, om


def calculate_field_capacity(sand_pct, clay_pct, silt_pct, organic_matter_pct=0.0):
    """Water content at -33 kPa (field capacity), % by volume.

    Saxton, K.E. & Rawls, W.J. (2006). Soil water characteristic estimates by
    texture and organic matter for hydrologic solutions. SSSAJ 70:1569-1578,
    Table 1, Eq. 2. Silt enters through the normalisation of sand and clay.
    Gives ~30 % for a loam, ~10 % for a sand, ~42 % for a clay (their Table 3).
    """
    s, c, om = _saxton_rawls_inputs(sand_pct, clay_pct, silt_pct, organic_matter_pct)
    t = (-0.251 * s + 0.195 * c + 0.011 * om + 0.006 * s * om - 0.027 * c * om
         + 0.452 * s * c + 0.299)
    theta = t + (1.283 * t ** 2 - 0.374 * t - 0.015)
    return round(theta * 100.0, 2)


def calculate_wilting_point(sand_pct, clay_pct, silt_pct, organic_matter_pct=0.0):
    """Water content at -1500 kPa (permanent wilting point), % by volume.

    Saxton & Rawls (2006), Table 1, Eq. 1. Gives ~14 % for a loam, ~5 % for a
    sand, ~30 % for a clay.
    """
    s, c, om = _saxton_rawls_inputs(sand_pct, clay_pct, silt_pct, organic_matter_pct)
    t = (-0.024 * s + 0.487 * c + 0.006 * om + 0.005 * s * om - 0.013 * c * om
         + 0.068 * s * c + 0.031)
    theta = t + (0.14 * t - 0.02)
    # With no clay and no organic matter the fit drops below zero (-1.2 % for
    # pure sand), which would make the available water larger than the field
    # capacity itself. Water content cannot be negative.
    return round(max(theta, 0.0) * 100.0, 2)


def calculate_available_water_capacity(fc_pct, wp_pct, root_depth_mm):
    """Returns Available Water Capacity in mm."""
    return (fc_pct - wp_pct) / 100 * root_depth_mm


ASSUMED_REL_SHORTWAVE = 0.75   # Rs/Rso used for net longwave when date or latitude is unknown


def calculate_et0(temp_mean_c, wind_speed_ms, solar_radiation_wm2, humidity_pct, *,
                  lat_deg=None, doy=None, tmax_c=None, tmin_c=None,
                  elevation_m=0.0, wind_height_m=2.0):
    """FAO-56 Penman-Monteith reference ET0 (Allen et al. 1998, Eq. 6), mm/day.

    Net radiation is derived from incoming shortwave (albedo 0.23, Eq. 38)
    minus net longwave (Eq. 39). When latitude and day of year are given, the
    cloudiness term uses the clear-sky radiation Rso (Eq. 37); otherwise Rs/Rso
    is taken as ASSUMED_REL_SHORTWAVE. With Tmax and Tmin given, the vapour
    pressure and longwave terms use them as FAO-56 requires (Eq. 12); with the
    mean temperature only, es is slightly underestimated.

    wind_height_m is the height of the wind measurement: 10 for ERA5 and most
    weather APIs, 2 for an agro-meteorological station (Eq. 47).

    Returns NaN when temperature, humidity or radiation is missing: an ET0
    made up from a zero humidity or zero radiation is worse than none.
    """
    def missing(v):
        return v is None or (isinstance(v, float) and np.isnan(v))

    if missing(humidity_pct) or missing(solar_radiation_wm2) or (
            missing(temp_mean_c) and (missing(tmax_c) or missing(tmin_c))):
        return float('nan')
    solar_mj = float(solar_radiation_wm2) * 0.0864
    if lat_deg is not None and doy is not None and not missing(tmax_c) and not missing(tmin_c):
        return round(fao56_et0(float(tmax_c), float(tmin_c), solar_mj, float(humidity_pct),
                               float(wind_speed_ms or 0.0), float(lat_deg), int(doy),
                               elevation_m=float(elevation_m or 0.0),
                               wind_height_m=float(wind_height_m)), 2)

    def svp(t):
        return 0.6108 * np.exp(17.27 * t / (t + 237.3))

    have_range = not missing(tmax_c) and not missing(tmin_c)
    tmean = (float(tmax_c) + float(tmin_c)) / 2.0 if missing(temp_mean_c) else float(temp_mean_c)
    es = (svp(float(tmax_c)) + svp(float(tmin_c))) / 2.0 if have_range else svp(tmean)
    ea = es * float(humidity_pct) / 100.0
    delta = 4098 * svp(tmean) / (tmean + 237.3) ** 2
    pressure = 101.3 * ((293 - 0.0065 * float(elevation_m or 0.0)) / 293) ** 5.26
    gamma = 0.000665 * pressure
    u = float(wind_speed_ms or 0.0)
    u2 = u * 4.87 / np.log(67.8 * wind_height_m - 5.42) if wind_height_m != 2 else u

    if lat_deg is not None and doy is not None:
        lat = np.radians(float(lat_deg))
        dr = 1 + 0.033 * np.cos(2 * np.pi * int(doy) / 365)
        decl = 0.409 * np.sin(2 * np.pi * int(doy) / 365 - 1.39)
        ws = np.arccos(np.clip(-np.tan(lat) * np.tan(decl), -1, 1))
        ra = 24 * 60 / np.pi * 0.0820 * dr * (
            ws * np.sin(lat) * np.sin(decl) + np.cos(lat) * np.cos(decl) * np.sin(ws))
        rso = (0.75 + 2e-5 * float(elevation_m or 0.0)) * ra
        rel_sw = min(solar_mj / rso, 1.0) if rso > 0 else ASSUMED_REL_SHORTWAVE
    else:
        rel_sw = ASSUMED_REL_SHORTWAVE
    tk4 = (((float(tmax_c) + 273.16) ** 4 + (float(tmin_c) + 273.16) ** 4) / 2
           if have_range else (tmean + 273.16) ** 4)
    rnl = 4.903e-9 * tk4 * (0.34 - 0.14 * np.sqrt(max(ea, 0.0))) * (1.35 * rel_sw - 0.35)
    rn = (1 - 0.23) * solar_mj - rnl

    et0 = (0.408 * delta * rn + gamma * 900 / (tmean + 273) * u2 * (es - ea)) \
        / (delta + gamma * (1 + 0.34 * u2))
    return max(0.0, round(float(et0), 2))


def fao56_et0(tmax_c, tmin_c, solar_mjm2day, rh_mean_pct, wind_ms, lat_deg, doy,
              elevation_m=0.0, wind_height_m=10.0):
    """Full FAO-56 Penman-Monteith reference ET0 (Allen et al. 1998, Eq. 6).

    Unlike calculate_et0 above, this derives NET radiation from incoming
    shortwave (albedo 0.23 + net longwave, Eqs. 38-39), uses the FAO-56
    aerodynamic term and converts wind to 2 m (Eq. 47). Works on daily or
    monthly-mean inputs. Returns mm/day.
    """
    tmean = (tmax_c + tmin_c) / 2.0
    u2 = wind_ms * 4.87 / np.log(67.8 * wind_height_m - 5.42) if wind_height_m != 2 else wind_ms

    def svp(t):
        return 0.6108 * np.exp(17.27 * t / (t + 237.3))

    es = (svp(tmax_c) + svp(tmin_c)) / 2.0
    ea = es * rh_mean_pct / 100.0
    delta = 4098 * svp(tmean) / (tmean + 237.3) ** 2
    pressure = 101.3 * ((293 - 0.0065 * elevation_m) / 293) ** 5.26
    gamma = 0.000665 * pressure

    lat = np.radians(lat_deg)
    dr = 1 + 0.033 * np.cos(2 * np.pi * doy / 365)
    decl = 0.409 * np.sin(2 * np.pi * doy / 365 - 1.39)
    ws = np.arccos(np.clip(-np.tan(lat) * np.tan(decl), -1, 1))
    ra = 24 * 60 / np.pi * 0.0820 * dr * (
        ws * np.sin(lat) * np.sin(decl) + np.cos(lat) * np.cos(decl) * np.sin(ws))
    rso = (0.75 + 2e-5 * elevation_m) * ra
    rns = (1 - 0.23) * solar_mjm2day
    rel_sw = min(solar_mjm2day / rso, 1.0) if rso > 0 else 0.5
    rnl = 4.903e-9 * (((tmax_c + 273.16) ** 4 + (tmin_c + 273.16) ** 4) / 2) \
        * (0.34 - 0.14 * np.sqrt(max(ea, 0.0))) * (1.35 * rel_sw - 0.35)
    rn = rns - rnl

    et0 = (0.408 * delta * rn + gamma * 900 / (tmean + 273) * u2 * (es - ea)) \
        / (delta + gamma * (1 + 0.34 * u2))
    return max(0.0, float(et0))


def _calc_prob_zero(samples):
    samples = np.sort(samples[~np.isnan(samples)])
    n = len(samples)
    prob_zero = float(np.sum(samples == 0.0)) / n if n > 0 else 0
    return prob_zero, samples


def _fit_monthly_gamma(monthly_values):
    """Fit gamma per month with zero-precip correction. Returns dict of month->(alpha, loc, beta, prob_zero)."""
    params = {}
    for month in range(1, 13):
        vals = monthly_values.get(month, [])
        vals = np.array([v for v in vals if not np.isnan(v)])
        if len(vals) < 3:
            params[month] = (1.0, 0.0, 1.0, 0.0)
            continue
        prob_zero, non_zero = _calc_prob_zero(vals)
        non_zero = non_zero[non_zero > 0]
        if len(non_zero) < 2:
            params[month] = (1.0, 0.0, 1.0, prob_zero)
            continue
        s_u = np.log(non_zero.mean()) - np.log(non_zero).mean()
        alpha = (1 / (4 * s_u)) * (1 + np.sqrt(1 + 4 * s_u / 3)) if s_u > 0 else 1.0
        beta = non_zero.mean() / alpha if alpha > 0 else 1.0
        loc = 0.0
        try:
            a = scipy_stats.gamma.fit(non_zero, floc=0, a=alpha, scale=beta)
            alpha, beta = a[0], a[2]
        except Exception:
            pass
        params[month] = (alpha, loc, beta, prob_zero)
    return params


def calculate_spi(rainfall_series, nmonth=1):
    """
    Standardized Precipitation Index using per-month gamma distributions
    on CALENDAR-MONTH rainfall totals (the standard SPI methodology).

    rainfall_series: pd.Series of daily rainfall with DatetimeIndex.
    nmonth: accumulation period in months (1, 3, 6, 12, etc.).

    The daily series is aggregated to calendar-month totals, the gamma
    distribution is fitted per calendar month, and SPI is computed for each
    month from its accumulated total. The result is broadcast back to the
    original daily index (every day of a month carries that month's SPI),
    so callers can look values up by measurement date.
    """
    if not isinstance(rainfall_series, pd.Series) or len(rainfall_series) < 30:
        return pd.Series(dtype=float)

    # 1) Aggregate daily rainfall to true calendar-month totals
    monthly = rainfall_series.resample('ME').sum()

    # 2) Accumulate over the last nmonth calendar months
    roll = monthly.rolling(window=nmonth, min_periods=nmonth).sum()

    # 3) Fit gamma per calendar month on the ACCUMULATED totals, grouped by
    #    the month the accumulation window ends in (standard SPI-n method).
    acc_monthly_vals = {}
    for date, val in roll.items():
        if pd.notna(val):
            acc_monthly_vals.setdefault(date.month, []).append(float(val))
    month_params = _fit_monthly_gamma(acc_monthly_vals)

    # 4) SPI for each month
    month_spi = {}
    for date, val in roll.items():
        if pd.isna(val):
            continue
        alpha, loc, beta, prob_zero = month_params[date.month]
        if alpha <= 0 or beta <= 0:
            continue
        if val <= 0:
            cdf = prob_zero
        else:
            gamma_cdf = scipy_stats.gamma.cdf(val, a=alpha, loc=loc, scale=beta)
            cdf = prob_zero + (1 - prob_zero) * gamma_cdf
        cdf = max(1e-15, min(1 - 1e-15, cdf))
        month_spi[(date.year, date.month)] = round(
            max(-3.29, min(3.29, float(scipy_stats.norm.ppf(cdf)))), 2
        )

    # 5) Broadcast each month's SPI to every day of that month
    values = [month_spi.get((d.year, d.month), np.nan) for d in rainfall_series.index]
    result = pd.Series(values, index=rainfall_series.index, dtype='float64')
    result.name = f'SPI-{nmonth}'
    return result


def calculate_vci(current_ndvi, historical_ndvi_list):
    """Vegetation Condition Index. Returns percentage 0-100."""
    ndvi_min = min(historical_ndvi_list)
    ndvi_max = max(historical_ndvi_list)
    if ndvi_max == ndvi_min:
        return 100
    vci = (current_ndvi - ndvi_min) / (ndvi_max - ndvi_min) * 100
    return round(max(0, min(100, vci)), 1)
