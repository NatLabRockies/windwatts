"""
Validation functions for WindWatts API.
"""

import re
from fastapi import HTTPException
from typing import Optional

from app.config.model_config import MODEL_CONFIG, TEMPORAL_SCHEMAS
from app.schemas import PowerCurveData
from app.power_curve.powercurve import PowerCurve


def validate_model_exists(model: str) -> str:
    """Validate model parameter"""
    if model not in MODEL_CONFIG:
        raise HTTPException(
            status_code=400,
            detail=f"Invalid model. Must be one of: {list(MODEL_CONFIG.keys())}. But got {model} instead.",
        )
    return model


def validate_source(model: str, source: str) -> str:
    """Validate source for given model"""
    valid_source = MODEL_CONFIG[model]["source"]
    if source != valid_source:
        raise HTTPException(
            status_code=400,
            detail=f"Invalid source for {model}. Must be : {valid_source}",
        )
    return source


def validate_period_type(model: str, period_type: str, data_type: str) -> str:
    """Validate period parameter for given model and data type"""
    schema = MODEL_CONFIG[model]["schema"]
    valid_periods = TEMPORAL_SCHEMAS[schema]["period_type"].get(data_type, [])
    if period_type not in valid_periods:
        raise HTTPException(
            status_code=400,
            detail=f"Invalid period for {model}. Must be one of: {valid_periods}",
        )
    return period_type


def validate_lat(model: str, lat: float) -> float:
    """Validate latitude parameter"""
    min_lat = MODEL_CONFIG[model]["grid_info"].get("min_lat")
    max_lat = MODEL_CONFIG[model]["grid_info"].get("max_lat")
    if not (min_lat <= lat <= max_lat):
        raise HTTPException(
            status_code=400,
            detail=f"Latitude for {model} must be between {min_lat} and {max_lat}.",
        )
    return lat


def validate_lng(model: str, lng: float) -> float:
    """Validate longitude parameter"""
    min_lng = MODEL_CONFIG[model]["grid_info"].get("min_long")
    max_lng = MODEL_CONFIG[model]["grid_info"].get("max_long")
    if not (min_lng <= lng <= max_lng):
        raise HTTPException(
            status_code=400,
            detail=f"Longitude for {model} must be between {min_lng} and {max_lng}.",
        )
    return lng


def validate_height(model: str, height: int, height_type: str) -> int:
    """Validate height parameter"""
    valid_heights = MODEL_CONFIG[model]["heights"].get(height_type)
    if not valid_heights:
        raise HTTPException(
            status_code=400,
            detail=f"Model {model} doesn't support heights for {height_type}.",
        )
    if height in valid_heights:
        return height
    # Only windspeed is interpolated, winddirection must be a native height.
    if height_type != "windspeed" or not MODEL_CONFIG[model].get(
        "interpolation", False
    ):
        raise HTTPException(
            status_code=400,
            detail=f"Invalid height for {model}. Must be one of: {valid_heights} for {height_type}",
        )
    # Interpolation check
    min_h, max_h = min(valid_heights), max(valid_heights)
    if not (min_h <= height <= max_h):
        raise HTTPException(400, f"Height must be between {min_h}m and {max_h}m")
    return height


def validate_powercurve(
    powercurve: Optional[str], custom_power_curve: Optional[PowerCurveData] = None
) -> PowerCurve:
    """
    Validate reference power curve name or custom power curve data.
    Returns PowerCurve object.
    """
    # Import here to avoid circular dependency
    from app.power_curve.global_power_curve_manager import power_curve_manager

    # Custom power curve provided — no turbine name needed
    if custom_power_curve is not None:
        parsed_data = [
            {"Wind Speed (m/s)": ws, "Turbine Output (kW)": to}
            for ws, to in zip(
                custom_power_curve.wind_speed_ms, custom_power_curve.turbine_output_kw
            )
        ]
        if len(parsed_data) < 2:
            raise HTTPException(
                status_code=400,
                detail="Power curve data must have at least 2 data points.",
            )

        if len(custom_power_curve.wind_speed_ms) != len(
            custom_power_curve.turbine_output_kw
        ):
            raise HTTPException(
                status_code=400,
                detail="wind_speed_ms and turbine_output_kw must have same number of values.",
            )

        parsed_data = sorted(parsed_data, key=lambda d: d["Wind Speed (m/s)"])

        wind_speeds = [d["Wind Speed (m/s)"] for d in parsed_data]
        turbine_outputs = [d["Turbine Output (kW)"] for d in parsed_data]

        # wind speeds must be unique (no duplicates after sorting)
        for i in range(1, len(wind_speeds)):
            if wind_speeds[i] == wind_speeds[i - 1]:
                raise HTTPException(
                    status_code=400,
                    detail=f"Duplicate wind_speed value: {wind_speeds[i]} found.",
                )

        # Must have at least one positive output
        if max(turbine_outputs) <= 0:
            raise HTTPException(
                status_code=400,
                detail="Power curve must have at least one positive turbine output value.",
            )
        return PowerCurve(data=parsed_data)

    # No custom curve — turbine name is required
    if not powercurve:
        raise HTTPException(
            status_code=400,
            detail="Either 'turbine' for reference turbine or 'custom_power_curve' must be provided.",
        )

    if not re.match(r"^[\w\-.\s]+$", powercurve):
        raise HTTPException(status_code=400, detail="Invalid power curve name.")
    if powercurve not in power_curve_manager.power_curves:
        raise HTTPException(status_code=400, detail="Power curve not found.")

    return power_curve_manager.power_curves[powercurve]


def validate_limit(limit: int) -> int:
    """Validate limit parameter for grid points"""
    if not 1 <= limit <= 4:
        raise HTTPException(
            status_code=400,
            detail="Invalid limit. Currently supporting up to 4 nearest grid points",
        )
    return limit


def validate_data_with_temporal_schema(df, schema: str):
    """Validate the dataframe with repect to temporal schema config."""
    temporal_schema_config = TEMPORAL_SCHEMAS.get(schema, {})

    column_config = temporal_schema_config.get("column_config", {})

    df_cols = set(df.columns.str.lower())

    # validate required columns
    required_cols = column_config.get("temporal_columns", []) + column_config.get(
        "probability_columns", []
    )
    missing_cols = [col for col in required_cols if col.lower() not in df_cols]
    if missing_cols:
        raise ValueError(f"Missing columns: {missing_cols} for the schema {schema}.")

    # validate for no temporal columns
    if not column_config.get("temporal_columns", []):
        temporal_cols = [
            col
            for col in ["year", "month", "day", "hour", "time", "mohr"]
            if col in df_cols
        ]
        if temporal_cols:
            raise ValueError(
                f"Schema '{schema}' validation failed: "
                f"Schema is atemporal and should NOT have temporal columns. "
                f"Found: {temporal_cols}"
            )


def validate_year_range(year_range: str, model: str) -> tuple[int, int]:
    """
    Validates if a string is in YYYY-YYYY format and logic is sound.
    """
    if not re.match(r"^\d{4}-\d{4}$", year_range):
        raise HTTPException(
            status_code=400, detail="year range must be given in format YYYY-YYYY."
        )

    start_year, end_year = map(int, year_range.split("-"))

    if start_year > end_year:
        raise HTTPException(
            status_code=400,
            detail=f"Invalid range: Start year ({start_year}) cannot be greater than end year ({end_year}).",
        )

    valid_years = set(MODEL_CONFIG[model]["years"].get("full", []))
    if start_year < min(valid_years) or end_year > max(valid_years):
        valid_range = f"{min(valid_years)}-{max(valid_years)}"
        raise HTTPException(
            status_code=400,
            detail=f"Invalid range for {model}: {start_year}-{end_year}. Currently supporting years {valid_range}",
        )

    return start_year, end_year


def validate_year_set(year_set: str) -> str:
    """
    Validate year set for timeseries data download
    """
    VALID_YEAR_SETS = (
        "full",
        "sample",
    )
    if year_set not in VALID_YEAR_SETS:
        raise HTTPException(
            status_code=400,
            detail=f"Invalid year_set: {year_set}. Valid year sets: {list(VALID_YEAR_SETS)}",
        )
    return year_set


def validate_heights(
    model: str, heights: Optional[list[int]], height_type: str = "windspeed"
) -> list[int]:
    """Validate an explicit list of heights (native or interpolatable)."""
    if not heights:
        return MODEL_CONFIG[model]["heights"].get(height_type)
    return [validate_height(model, h, height_type) for h in heights]


def validate_years(years: list[int], model: str) -> list[int]:
    """Validate list of years"""
    valid_years = set(MODEL_CONFIG[model]["years"].get("full", []))
    invalid_years = [year for year in years if year not in valid_years]

    if invalid_years:
        year_range = f"{min(valid_years)}-{max(valid_years)}"
        raise HTTPException(
            status_code=400,
            detail=f"Invalid years for {model}: {invalid_years}. Currently supporting years {year_range}",
        )
    return years


def validate_sectors(sectors: int) -> int:
    "Validate number of sectors for Rose"
    if sectors not in (4, 8, 16):
        raise HTTPException(
            status_code=400,
            detail="sectors must be 4, 8, or 16",
        )
    return sectors


VALID_ROSE_TYPES = ("windspeed", "power")


def validate_rose_type(rose_type: str) -> str:
    """Validate rose_type parameter"""
    if rose_type not in VALID_ROSE_TYPES:
        raise HTTPException(
            status_code=400,
            detail=f"Invalid rose_type '{rose_type}'. Must be one of: {list(VALID_ROSE_TYPES)}.",
        )
    return rose_type


def validate_calm_threshold(
    calm_threshold: float, rose_type: str = "windspeed"
) -> float:
    """Validate calm threshold for Wind Rose."""
    if rose_type == "power":
        if calm_threshold < 0:
            raise HTTPException(
                status_code=400,
                detail="calm_threshold must be >= 0 kW.",
            )
    elif rose_type == "windspeed":
        if not (0 <= calm_threshold < 3):
            raise HTTPException(
                status_code=400,
                detail="calm_threshold must be between 0 and 3 m/s.",
            )
    return calm_threshold


def validate_bin(bin: int) -> int:
    """Validate bin parameter for Rose"""
    if bin <= 0 or bin > 10:
        raise HTTPException(
            status_code=400,
            detail="Incorrect bin value. Valid bin value range is [1,10].",
        )
    return bin


def validate_model_for_timeseries(model: str) -> str:
    """Validation that model supports timeseries downloads"""
    model_schema_cfg = TEMPORAL_SCHEMAS[MODEL_CONFIG[model]["schema"]]
    if not model_schema_cfg["period_type"].get("timeseries"):
        raise HTTPException(
            status_code=400,
            detail=f"Model '{model}' does not support timeseries downloads.",
        )
    return model
