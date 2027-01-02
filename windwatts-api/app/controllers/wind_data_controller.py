from typing import List, Optional
from fastapi import APIRouter, HTTPException, Path, Query
from fastapi.responses import StreamingResponse
import zipfile
import tempfile
import re
import os

from app.config_manager import ConfigManager
from app.config.model_config import MODEL_CONFIG, TEMPORAL_SCHEMAS, S3_SCHEMAS
from app.data_fetchers.s3_data_fetcher import S3DataFetcher
from app.data_fetchers.athena_data_fetcher import AthenaDataFetcher
from app.data_fetchers.data_fetcher_router import DataFetcherRouter
from app.utils.data_fetcher_utils import format_coordinate, chunker
from app.utils.validation import (
    validate_model_exists,
    validate_limit,
)
from app.utils.wind_data_core import (
    get_windspeed_core,
    get_production_core,
    get_timeseries_core,
    get_timeseries_energy_core,
    get_windrose_core,
)

from app.power_curve.global_power_curve_manager import power_curve_manager

from app.spatial.global_spatial_manager import init_spatial, spatial_manager
from app.types.spatial import NoLandCellError

from app.schemas import (
    AvailableTurbinesResponse,
    RoseRequestPayload,
    WindSpeedResponse,
    AvailablePowerCurvesResponse,
    EnergyProductionResponse,
    NearestLocationsResponse,
    TimeseriesBatchRequestPayload,
    TimeseriesEnergyRequestPayload,
    TimeseriesEnergyBatchRequestPayload,
    ModelInfoResponse,
    AvailableModelsResponse,
    RoseResponse,
    ProductionRequestPayload,
    AthenaConfig,
    S3Config,
)

router = APIRouter()

# Initialize DataFetcherRouter
data_fetcher_router = DataFetcherRouter()
_skip_data_init = os.environ.get("SKIP_DATA_INIT", "0") == "1"

# Initialize data fetchers
athena_data_fetchers = {}
s3_data_fetchers = {}

if not _skip_data_init:
    # Initialize ConfigManager
    config_manager = ConfigManager(
        local_config_path="./app/config/windwatts_data_config.json",
    )
    try:
        athena_config = AthenaConfig(**config_manager.get_config())
    except Exception as e:
        raise RuntimeError(f"Invalid data source configuration: {e}") from e

    # Initialize spatial
    init_spatial()

    # Initialize a data fetcher per model based on its source (athena or s3)
    for model_key, model_cfg in MODEL_CONFIG.items():
        source = model_cfg["source"]
        source_cfg = athena_config.sources.get(model_key)
        if source_cfg is None or (
            source == "athena" and not source_cfg.athena_table_name
        ):
            env_prefix = f"SOURCES_{model_key.upper().replace('-', '_')}"
            required = ["BUCKET_NAME"] + (
                ["ATHENA_TABLE_NAME"] if source == "athena" else []
            )
            env_vars = ", ".join(f"{env_prefix}_{field}" for field in required)
            raise RuntimeError(
                f"Missing data source configuration for '{model_key}' (source={source}). "
                f"Add it under 'sources' in the config file or set {env_vars}."
            )

        if source == "athena":
            athena_data_fetchers[model_key] = AthenaDataFetcher(
                athena_config=athena_config, model_key=model_key
            )
        elif source == "s3":
            s3_schema = S3_SCHEMAS[model_cfg["s3_schema"]]
            s3_config = S3Config(
                bucket=source_cfg.bucket_name,
                prefix=model_cfg["s3_prefix"],
                partition_template=s3_schema["partition_template"],
                partition_columns=s3_schema["partition_columns"],
            )
            s3_data_fetchers[model_key] = S3DataFetcher(
                s3_config=s3_config, model_key=model_key
            )
        else:
            raise RuntimeError(
                f"Invalid source '{source}' for '{model_key}'. Valid sources are 'athena' and 's3'."
            )

    # Register fetchers with DataFetcherRouter
    # Register with simple names: athena, s3 (not athena_era5, s3_era5)
    for model_key in MODEL_CONFIG.keys():
        if model_key in athena_data_fetchers:
            data_fetcher_router.register_fetcher(
                f"athena_{model_key}", athena_data_fetchers[model_key]
            )
        if model_key in s3_data_fetchers:
            data_fetcher_router.register_fetcher(
                f"s3_{model_key}", s3_data_fetchers[model_key]
            )


# API Endpoints
@router.get(
    "/{model}/windspeed",
    summary="Retrieve wind speed data for a location",
    response_model=WindSpeedResponse,
    responses={
        200: {
            "description": "Wind speed data retrieved successfully",
            "model": WindSpeedResponse,
        },
        400: {"description": "Bad request - invalid parameters"},
        404: {"description": "Data not found"},
        500: {"description": "Internal server error"},
    },
)
def get_windspeed(
    model: str = Path(
        ...,
        description="Data model: era5-quantiles, wtk-timeseries, or ensemble-quantiles",
    ),
    lat: float = Query(..., description="Latitude of the location"),
    lng: float = Query(..., description="Longitude of the location"),
    height: int = Query(..., description="Height in meters"),
    period: str = Query(
        "all", description="Time period: all, annual, monthly, hourly (varies by model)"
    ),
    source: Optional[str] = Query(
        None,
        description="Data source: athena or s3. Defaults to model's default source (athena).",
    ),
):
    """
    Retrieve wind speed data for a specific location and height.

    - **model**: Data model (era5-quantiles, wtk-timeseries, or ensemble-quantiles)
    - **lat**: Latitude (varies by model, refer info endpoint for coordinate bounds)
    - **lng**: Longitude (varies by model, refer info endpoint for coordinate bounds)
    - **height**: Height in meters (varies by model, refer info endpoint for the available heights)
    - **period**: Time aggregation period (default: all)
    - **source**: Optional data source override
    """
    try:
        # Catch invalid model before core function call
        model = validate_model_exists(model)

        # Use default source if not provided
        if source is None:
            source = MODEL_CONFIG.get(model, {}).get("source")

        return get_windspeed_core(
            model, lat, lng, height, period, source, data_fetcher_router
        )
    except HTTPException:
        raise
    except Exception:
        raise HTTPException(status_code=500, detail="Internal server error")


@router.get(
    "/{model}/production",
    summary="Get energy production estimate for a location with a power curve",
    deprecated=True,
    response_model=EnergyProductionResponse,
    response_model_exclude_none=True,
    responses={
        200: {
            "description": "Energy production data retrieved successfully",
            "model": EnergyProductionResponse,
        },
        400: {"description": "Bad request - invalid parameters"},
        404: {"description": "Data not found"},
        500: {"description": "Internal server error"},
    },
)
def get_production(
    model: str = Path(
        ...,
        description="Data model: era5-quantiles, wtk-timeseries, or ensemble-quantiles",
    ),
    lat: float = Query(..., description="Latitude of the location"),
    lng: float = Query(..., description="Longitude of the location"),
    height: int = Query(..., description="Height in meters"),
    turbine: Optional[str] = Query(
        None, description="Turbine model identifier (e.g., nlr-reference-100kW)"
    ),
    powercurve: Optional[str] = Query(
        None,
        deprecated=True,
        description="Deprecated: use 'turbine' instead. Power curve identifier.",
    ),
    period: str = Query(
        "all",
        description="Time period: all, summary, annual, monthly (varies by model)",
    ),
    source: Optional[str] = Query(
        None,
        description="Data source: athena or s3. Defaults to model's default source (athena).",
    ),
):
    """
    Retrieve energy production estimates for a specific location, height, and turbine.

    - **model**: Data model (era5-quantiles, wtk-timeseries, or ensemble-quantiles)
    - **lat**: Latitude (varies by model, refer info endpoint for coordinate bounds)
    - **lng**: Longitude (varies by model, refer info endpoint for coordinate bounds)
    - **height**: Height in meters (varies by model, refer info endpoint for the available heights)
    - **turbine**: Turbine model to use for calculations
    - **powercurve**: Deprecated parameter, use 'turbine' instead
    - **period**: Time aggregation period (default: all)
    - **source**: Optional data source override
    """
    try:
        # Catch invalid model before core function call
        model = validate_model_exists(model)

        # Backward compatibility for 'powercurve'
        turbine = turbine or powercurve
        if not turbine:
            raise HTTPException(
                status_code=400,
                detail="Either 'turbine' or 'powercurve' parameter is required",
            )

        # Use default source if not provided
        if source is None:
            source = MODEL_CONFIG.get(model, {}).get("source")

        return get_production_core(
            model,
            lat,
            lng,
            height,
            powercurve=turbine,
            custom_power_curve=None,
            period=period,
            source=source,
            data_fetcher_router=data_fetcher_router,
        )
    except HTTPException:
        raise
    except Exception:
        raise HTTPException(status_code=500, detail="Internal server error")


def _get_available_turbines(field_name: str = "turbines"):
    """
    Retrieve all available turbines/power curves.

    Returns sorted list with NLR reference turbines first (by capacity),
    followed by other turbines alphabetically.

    Args:
        field_name: "turbines" or "power curves"
    """
    all_curves = list(power_curve_manager.power_curves.keys())

    def extract_kw(curve_name: str):
        # Extracts the kw value from nlr curves, e.g. "nlr-reference-2.5kW" -> 2.5
        match = re.search(r"nlr-reference-([0-9.]+)kW", curve_name)
        if match:
            return float(match.group(1))
        return float("inf")

    nlr_curves = [c for c in all_curves if c.startswith("nlr-reference-")]
    other_curves = [c for c in all_curves if not c.startswith("nlr-reference-")]

    nlr_curves_sorted = sorted(nlr_curves, key=extract_kw)
    other_curves_sorted = sorted(other_curves)

    ordered_curves = nlr_curves_sorted + other_curves_sorted
    return {f"available_{field_name}": ordered_curves}


@router.get(
    "/turbines",
    summary="Fetch all available turbines",
    response_model=AvailableTurbinesResponse,
    responses={
        200: {
            "description": "Available turbines retrieved successfully",
            "model": AvailableTurbinesResponse,
        },
        500: {"description": "Internal server error"},
    },
)
def get_turbines():
    """
    Retrieve a list of all available turbines.

    Turbines are model-agnostic and can be used with any dataset (era5-quantiles, era5-timeseries, wtk-timeseries or ensemble-quantiles).
    """
    try:
        return _get_available_turbines("turbines")
    except Exception:
        raise HTTPException(status_code=500, detail="Internal server error")


@router.post(
    "/{model}/production",
    summary="Calculate energy production using reference or custom powercurve",
    response_model=EnergyProductionResponse,
    response_model_exclude_none=True,
    responses={
        200: {
            "description": "Energy production data retrieved successfully",
            "model": EnergyProductionResponse,
        },
        400: {"description": "Bad request - invalid parameters"},
        404: {"description": "Data not found"},
        500: {"description": "Internal server error"},
    },
)
def get_post_production(
    payload: ProductionRequestPayload,
    model: str = Path(
        ...,
        description="Data model: era5-quantiles, wtk-timeseries, or ensemble-quantiles",
    ),
):
    try:
        source = MODEL_CONFIG.get(model, {}).get("source")

        return get_production_core(
            model,
            payload.lat,
            payload.lng,
            payload.height,
            payload.turbine,
            payload.custom_power_curve,
            payload.period,
            source,
            data_fetcher_router,
        )
    except HTTPException:
        raise
    except Exception:
        raise HTTPException(status_code=500, detail="Internal server error")


@router.get(
    "/powercurves",
    summary="Fetch all available power curves",
    response_model=AvailablePowerCurvesResponse,
    deprecated=True,
    responses={
        200: {
            "description": "Available power curves retrieved successfully",
            "model": AvailablePowerCurvesResponse,
        },
        500: {"description": "Internal server error"},
    },
)
def get_powercurves():
    """
    Retrieve a list of all available power curves.

    Deprecated: Use /turbines endpoint instead.

    Power curves are model-agnostic and can be used with any dataset (era5-quantiles, era5-timeseries, wtk-timeseries or ensemble-quantiles).
    """
    try:
        return _get_available_turbines("power_curves")
    except Exception:
        raise HTTPException(status_code=500, detail="Internal server error")


@router.get(
    "/{model}/grid-points",
    summary="Find nearest grid locations to a coordinate",
    response_model=NearestLocationsResponse,
    responses={
        200: {"description": "Nearest grid locations retrieved successfully"},
        400: {"description": "Bad request - invalid parameters"},
        500: {"description": "Internal server error"},
    },
)
def get_grid_points(
    model: str = Path(
        ...,
        description="Data model: era5-quantiles, wtk-timeseries, or ensemble-quantiles",
    ),
    lat: float = Query(..., description="Latitude of the target location"),
    lng: float = Query(..., description="Longitude of the target location"),
    limit: int = Query(1, description="Number of nearest grid points to return (1-4)"),
):
    """
    Find the nearest grid points to a given coordinate.

    Returns grid indices and their coordinates for the closest data points in the model's grid.

    - **model**: Data model (era5-quantiles, wtk-timeseries, or ensemble-quantiles)
    - **lat**: (varies by model, refer info endpoint for coordinate bounds)
    - **lng**: (varies by model, refer info endpoint for coordinate bounds)
    - **limit**: Number of nearest points to return (1-4)
    """
    try:
        model = validate_model_exists(model)

        limit = validate_limit(limit)

        result = spatial_manager.find_n_nearest(
            lat=lat, lng=lng, model_key=model, n_neighbors=limit
        )

        locations = [
            {
                "index": point.index,
                "latitude": point.latitude,
                "longitude": point.longitude,
            }
            for point in result
        ]

        return {"locations": locations}
    except HTTPException:
        raise
    except NoLandCellError as e:
        raise HTTPException(status_code=404, detail=str(e))
    except Exception:
        raise HTTPException(status_code=500, detail="Internal server error")


@router.get(
    "/models",
    summary="Get list of available data models",
    response_model=AvailableModelsResponse,
    responses={
        200: {"description": "Available data models retrieved successfully"},
        500: {"description": "Internal server error"},
    },
)
def get_available_data_models():
    """
    Retrieve a list of all available data models.
    """
    try:
        data_models = list(MODEL_CONFIG.keys())
        return {"available_data_models": data_models}
    except HTTPException:
        raise
    except Exception:
        raise HTTPException(status_code=500, detail="Internal server error")


@router.get(
    "/{model}/info",
    summary="Get metadata information about a data model",
    response_model=ModelInfoResponse,
    responses={
        200: {"description": "Model information retrieved successfully"},
        400: {"description": "Invalid model"},
        500: {"description": "Internal server error"},
    },
)
def get_model_info(
    model: str = Path(
        ...,
        description="Data model: era5-quantiles, ensemble-quantiles, wtk-timeseries or era5-timeseries",
    ),
):
    """
    Retrieve metadata and configuration information about a specific data model.

    Returns information about:
    - Supported time periods
    - Available years for timeseries downloads
    - Available heights
    - Grid information (model's geographic coverage and spatial-temporal resolution)
    - Links & References

    - **model**: Data model (era5-quantiles, wtk-timeseries, ensemble-quantiles)
    """
    try:
        model = validate_model_exists(model)
        config = MODEL_CONFIG[model]
        schema = config["schema"]
        temporal_config = TEMPORAL_SCHEMAS[schema]
        return {
            "model": model,
            # "available_sources": config["sources"],
            # "default_source": config["default_source"],
            "supported_periods": temporal_config["period_type"],
            "available_years": config.get("years", {}).get("full", []),
            "sample_years": config.get("years", {}).get("sample", []),
            "available_heights": config.get("heights", []),
            "supports_interpolation": str(config.get("interpolation")),
            "grid_info": config.get("grid_info", {}),
            "links": config.get("links", []),
            "references": config.get("references", []),
        }
    except HTTPException:
        raise
    except Exception:
        raise HTTPException(status_code=500, detail="Internal server error")


@router.get(
    "/{model}/timeseries",
    summary="Download timeseries CSV data for a specific grid point",
    responses={
        200: {"description": "CSV file downloaded successfully"},
        400: {"description": "Bad request - invalid parameters"},
        404: {"description": "Data not found"},
        500: {"description": "Internal server error"},
    },
)
def download_timeseries(
    model: str = Path(
        ..., description="Data model, for example, era5-timeseries or wtk-timeseries"
    ),
    gridIndex: str = Query(..., description="Grid index identifier"),
    heights: Optional[List[int]] = Query(
        None, max_length=10, description="List of Heights in meters"
    ),
    include_winddirection: bool = Query(
        False,
        description="Include wind direction for requested heights that have direction data (hourly only).",
    ),
    year_range: Optional[str] = Query(
        None, description="Range of years for download. Format: YYYY-YYYY"
    ),
    year_set: Optional[str] = Query(
        None, description="Download full or sample dataset"
    ),
    years: Optional[List[int]] = Query(
        None, description="Years to download (defaults to sample years)"
    ),
    period: Optional[str] = Query(
        "hourly",
        description="Time aggregation: hourly (raw data) or monthly (yyyy-mm aggregation)",
    ),
    source: str = Query(
        "s3",
        description="Data source: athena or s3 (typically s3 for timeseries downloads)",
    ),
):
    """
    Download timeseries data as CSV for a specific grid point.

    Returns raw timeseries data for the specified grid index and years.

    - **model**: Data model, for example, era5-timeseries or wtk-timeseries
    - **gridIndex**: Grid index from grid-points endpoint
    - **heights**: List of hub heights in meters (optional; defaults to all available heights, interpolated when non-native)
    - **include_winddirection**: Include wind direction for requested heights that have direction data (hourly only).
    - **year_range**: Range of years for download. Format: YYYY-YYYY.
    - **year_set**: Full or Sample dataset to download (optional)
    - **years**: Specific years to include (optional). Example: [2015, 2019, 2022]
    - **period**: Time aggregation (hourly for raw data, monthly for yyyy-mm grouped averages)
    - **source**: Data source (defaults to S3)
    """
    try:
        # Get CSV content from core function
        csv_content = get_timeseries_core(
            model,
            [gridIndex],
            period,
            source,
            data_fetcher_router,
            years,
            year_range,
            year_set,
            heights,
            include_winddirection=include_winddirection,
        )

        return StreamingResponse(
            iter([csv_content]),
            media_type="text/csv; charset=utf-8",
            headers={
                "Content-Disposition": f'attachment; filename="wind_data_{gridIndex}.csv"'
            },
        )

    except HTTPException:
        raise
    except Exception:
        raise HTTPException(status_code=500, detail="Internal server error")


@router.post(
    "/{model}/timeseries/batch",
    summary="Download multiple timeseries CSVs as a ZIP file",
    responses={
        200: {"description": "ZIP file downloaded successfully"},
        400: {"description": "Bad request - invalid parameters"},
        404: {"description": "Data not found"},
        500: {"description": "Internal server error"},
    },
)
def download_timeseries_batch(
    payload: TimeseriesBatchRequestPayload,
    model: str = Path(
        ..., description="Data model, for example, era5-timeseries or wtk-timeseries"
    ),
):
    """
    Download timeseries data for multiple grid points as a ZIP archive.

    Accepts a request body with grid locations, optional years, and data source.
    Returns a ZIP file containing CSV files for each location.

    - **model**: Data model (era5-timeseries or wtk-timeseries)
    - **payload**: Request body containing:
      - **heights**: List of hub heights in meters (optional)
      - **include_winddirection**: Include wind direction for requested heights that have direction data (hourly only).
      - **locations**: List of grid locations with indices (use grid-points endpoint)
      - **years**: Specific years to include (optional). Example: [2015, 2019, 2022]
      - **year_range**: Range of years for download. Format: YYYY-YYYY. (optional)
      - **year_set**: Full or Sample dataset to download (optional)
      - **source**: Data source (optional, defaults to s3)
      - **period**: Time aggregation (hourly for raw data, monthly for yyyy-mm grouped averages)
    """
    try:
        # Create spooled temporary file for ZIP
        spooled = tempfile.SpooledTemporaryFile(max_size=30 * 1024 * 1024, mode="w+b")

        with zipfile.ZipFile(spooled, mode="w", compression=zipfile.ZIP_DEFLATED) as zf:
            for loc in payload.locations:
                csv_content = get_timeseries_core(
                    model,
                    [loc.index],
                    payload.period,
                    payload.source,
                    data_fetcher_router,
                    payload.years,
                    payload.year_range,
                    payload.year_set,
                    payload.heights,
                    include_winddirection=payload.include_winddirection,
                )
                file_name = f"wind_data_{format_coordinate(loc.latitude)}_{format_coordinate(loc.longitude)}.csv"
                zf.writestr(file_name, csv_content)

        spooled.seek(0)

        headers = {
            "Content-Disposition": f'attachment; filename="wind_data_{model}_{len(payload.locations)}_points.zip"'
        }

        return StreamingResponse(
            chunker(spooled), media_type="application/zip", headers=headers
        )

    except HTTPException:
        raise
    except Exception:
        raise HTTPException(status_code=500, detail="Internal server error")


@router.get(
    "/{model}/timeseries/energy",
    summary="Download timeseries CSV data along with energy estimates for a selected turbine.",
    deprecated=True,
    responses={
        200: {"description": "CSV file downloaded successfully"},
        400: {"description": "Bad request - invalid parameters"},
        404: {"description": "Data not found"},
        500: {"description": "Internal server error"},
    },
)
def download_energy_timeseries(
    model: str = Path(..., description="Data model, for example, era5-timeseries"),
    gridIndex: str = Query(..., description="Grid index indentifier"),
    turbine: str = Query(..., description="Turbine for energy estimates"),
    year_range: Optional[str] = Query(
        None, description="Range of years for download. Format: YYYY-YYYY"
    ),
    year_set: Optional[str] = Query(
        None, description="Download full or sample dataset"
    ),
    years: Optional[List[int]] = Query(
        None,
        description="Specific years to include (optional). Example: [2015, 2019, 2022]",
    ),
    period: Optional[str] = Query(
        "hourly",
        description="Time aggregation: hourly (raw data) or monthly (yyyy-mm aggregation)",
    ),
    source: str = Query(
        "s3",
        description="Data source: athena or s3 (typically s3 for timeseries downloads)",
    ),
):
    """
    Download energy timeseries data as CSV for a specific grid point.

    Deprecated: Use POST /{model}/timeseries/energy instead for custom power curve support.

    - **model**: Data model, for example, era5-timeseries
    - **gridIndex**: Grid index from grid-points endpoint
    - **turbine**: Turbine model to use for energy calculations
    - **year_range**: Range of years for download. Format: YYYY-YYYY. (optional)
    - **year_set**: Full or Sample dataset to download (optional)
    - **years**: Specific years to include (optional). Example: [2015, 2019, 2022]
    - **period**: Time aggregation (hourly for raw data, monthly for yyyy-mm grouped averages)
    - **source**: Data source (defaults to S3)
    """
    try:
        csv_content = get_timeseries_energy_core(
            model,
            [gridIndex],
            turbine,
            custom_power_curve=None,
            period=period,
            source=source,
            data_fetcher_router=data_fetcher_router,
            years=years,
            year_range=year_range,
            year_set=year_set,
        )

        return StreamingResponse(
            iter([csv_content]),
            media_type="text/csv; charset=utf-8",
            headers={
                "Content-Disposition": f'attachment; filename="wind_energy_data_{gridIndex}.csv"'
            },
        )
    except HTTPException:
        raise
    except Exception:
        raise HTTPException(status_code=500, detail="Internal server error")


@router.post(
    "/{model}/timeseries/energy",
    summary="Download timeseries CSV data along with energy estimates using reference or custom powercurve.",
    responses={
        200: {"description": "CSV file downloaded successfully"},
        400: {"description": "Bad request - invalid parameters"},
        404: {"description": "Data not found"},
        500: {"description": "Internal server error"},
    },
)
def post_energy_timeseries(
    payload: TimeseriesEnergyRequestPayload,
    model: str = Path(..., description="Data model, for example, era5-timeseries"),
):
    """
    Download energy timeseries data as CSV for a specific grid point using reference or custom power curve.

    - **model**: Data model, for example, era5-timeseries
    - **payload**: Request body containing:
      - **gridIndex**: Grid index identifier (use grid-points endpoint)
      - **turbine**: Turbine name (built-in reference only), ignored for custom power curve.
      - **heights**: List of hub heights in meters (optional).
      - **custom_power_curve**: Power curve data (required for custom curve)
      - **years**: Specific years to include (optional). Example: [2015, 2019, 2022]
      - **year_range**: Range of years for download. Format: YYYY-YYYY. (optional)
      - **year_set**: Full or Sample dataset to download (optional)
      - **source**: Data source (optional, defaults to s3)
      - **period**: Time aggregation (hourly for raw data, monthly for yyyy-mm grouped averages)
    """
    try:
        csv_content = get_timeseries_energy_core(
            model,
            [payload.gridIndex],
            payload.turbine,
            payload.custom_power_curve,
            payload.period,
            payload.source,
            data_fetcher_router,
            payload.years,
            payload.year_range,
            payload.year_set,
            payload.heights,
        )

        return StreamingResponse(
            iter([csv_content]),
            media_type="text/csv; charset=utf-8",
            headers={
                "Content-Disposition": f'attachment; filename="wind_energy_data_{payload.gridIndex}.csv"'
            },
        )
    except HTTPException:
        raise
    except Exception:
        raise HTTPException(status_code=500, detail="Internal server error")


@router.post(
    "/{model}/timeseries/energy/batch",
    summary="Download multiple timeseries CSV data along with energy estimates using reference or custom powercurve as a ZIP file.",
    responses={
        200: {"description": "ZIP file downloaded successfully"},
        400: {"description": "Bad request - invalid parameters"},
        404: {"description": "Data not found"},
        500: {"description": "Internal server error"},
    },
)
def download_timeseries_energy_batch(
    payload: TimeseriesEnergyBatchRequestPayload,
    model: str = Path(..., description="Data model, for example, era5-timeseries"),
):
    """
    Download timeseries data along with energy estimates for multiple grid points as a ZIP archive.

    - **model**: Data model (era5-timeseries)
    - **payload**: Request body containing:
      - **locations**: List of grid locations with indices (use grid-points endpoint)
      - **turbine**:  Turbine name (built-in reference only), ignored for custom power curve.
      - **heights**: List of hub heights in meters (optional).
      - **custom_power_curve**: Power curve data (required for custom curve)
      - **years**: Specific years to include (optional). Example: [2015, 2019, 2022]
      - **year_range**: Range of years for download. Format: YYYY-YYYY. (optional)
      - **year_set**: Full or Sample dataset to download (optional)
      - **source**: Data source (optional, defaults to s3)
      - **period**: Time aggregation (hourly for raw data, monthly for yyyy-mm grouped averages)
    """
    try:
        # Create spooled temporary file for ZIP
        spooled = tempfile.SpooledTemporaryFile(max_size=30 * 1024 * 1024, mode="w+b")

        with zipfile.ZipFile(spooled, mode="w", compression=zipfile.ZIP_DEFLATED) as zf:
            for loc in payload.locations:
                csv_content = get_timeseries_energy_core(
                    model,
                    [loc.index],
                    payload.turbine,
                    payload.custom_power_curve,
                    payload.period,
                    payload.source,
                    data_fetcher_router,
                    payload.years,
                    payload.year_range,
                    payload.year_set,
                    payload.heights,
                )
                file_name = f"wind_energy_data_{format_coordinate(loc.latitude)}_{format_coordinate(loc.longitude)}.csv"
                zf.writestr(file_name, csv_content)

        spooled.seek(0)

        headers = {
            "Content-Disposition": f'attachment; filename="wind_energy_data_{model}_{len(payload.locations)}_points.zip"'
        }

        return StreamingResponse(
            chunker(spooled), media_type="application/zip", headers=headers
        )

    except HTTPException:
        raise
    except Exception:
        raise HTTPException(status_code=500, detail="Internal server error")


@router.get(
    "/{model}/windrose",
    summary="Wind speed rose from hourly timeseries",
    deprecated=True,
    response_model=RoseResponse,
    responses={
        200: {"description": "Wind rose data retrieved successfully"},
        400: {"description": "Bad request - invalid parameters"},
        404: {"description": "Data not found"},
        500: {"description": "Internal server error"},
    },
)
def get_windrose(
    model: str = Path(..., description="Data model: era5-timeseries"),
    gridIndex: str = Query(..., description="Grid index identifier"),
    height: int = Query(..., description="Height in meters"),
    bin: int = Query(
        5,
        description="Number of equal-width bins to divide the data range (0 to site max) into per sector. Sorted values and their frequency are returned for each bin. Default: 5.",
    ),
    sectors: int = Query(16, description="Directional sectors: 4, 8 or 16"),
    calm_threshold: float = Query(
        0.0, description="Value below which a row is calm. Defaults to 0."
    ),
    year_set: str = Query("sample", description="Dataset size: full or sample"),
    year_range: Optional[str] = Query(
        None, description="Range of years for download. Format: YYYY-YYYY"
    ),
):
    """Deprecated: use POST /{model}/windrose instead."""
    try:
        return get_windrose_core(
            model,
            [gridIndex],
            height,
            data_fetcher_router,
            bin,
            sectors,
            calm_threshold,
            year_set,
            year_range,
        )
    except HTTPException:
        raise
    except Exception:
        raise HTTPException(status_code=500, detail="Internal server error")


@router.post(
    "/{model}/windrose",
    summary="Wind rose from hourly timeseries (wind speed or power)",
    response_model=RoseResponse,
    responses={
        200: {"description": "Wind rose data retrieved successfully"},
        400: {"description": "Bad request - invalid parameters"},
        404: {"description": "Data not found"},
        500: {"description": "Internal server error"},
    },
)
def post_windrose(
    payload: RoseRequestPayload,
    model: str = Path(..., description="Data model: era5-timeseries"),
):
    """
    Compute a wind rose (wind speed or power) from hourly timeseries data.

    - **model**: Data model, for example, era5-timeseries
    - **payload**: Request body containing:
      - **gridIndex**: Grid index identifier (use grid-points endpoint)
      - **height**: Height in meters
      - **rose_type**: Type of rose to compute: 'windspeed' (default) or 'power'
      - **bin**: Number of equal-width bins. Valid range: [1, 10] (default 5)
      - **sectors**: Directional sectors: 4, 8 or 16 (default 16)
      - **calm_threshold**: Value at or below which a row is calm (default 0)
      - **year_set**: Dataset size: full or sample (default sample)
      - **year_range**: Range of years. Format: YYYY-YYYY (optional)
      - **turbine**: Reference turbine name (see /turbines endpoint); used when rose_type='power'
      - **custom_power_curve**: Custom power curve data; takes precedence over 'turbine' when rose_type='power'
    """
    try:
        result = get_windrose_core(
            model,
            [payload.gridIndex],
            payload.height,
            data_fetcher_router,
            payload.bin,
            payload.sectors,
            payload.calm_threshold,
            payload.year_set,
            payload.year_range,
            turbine=payload.turbine,
            custom_power_curve=payload.custom_power_curve,
            rose_type=payload.rose_type,
        )
        return result
    except HTTPException:
        raise
    except Exception:
        raise HTTPException(status_code=500, detail="Internal server error")
