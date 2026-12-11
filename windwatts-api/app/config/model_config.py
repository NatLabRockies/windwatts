"""
Model configuration for WindWatts API.

Defines the configuration for all supported wind data models including
data sources, valid parameters, and model-specific settings.

"""

TEMPORAL_SCHEMAS = {
    "full_hourly": {
        "description": "Full 8760-hour timeseries with datetime index",
        "column_config": {
            "temporal_columns": ["time"],
            "probability_columns": [],
            "temporal_dimensions": ["year", "month", "day", "hour"],
            "encoding": "datetime_full",
        },
        "processing": {"use_swi": False},
        "period_type": {
            "windspeed": [],
            "production": [],
            "timeseries": ["hourly", "monthly"],
        },
    },
    "aggregated_mohr": {
        "description": "Hourly-aggregated (12*24) with month-hour encoding",
        "column_config": {
            "temporal_columns": ["mohr", "year"],
            "probability_columns": [],
            "temporal_dimensions": ["month", "hour", "year"],
            "encoding": "mohr_encoded",
        },
        "processing": {"use_swi": False},
        "period_type": {
            "windspeed": ["all", "annual", "monthly", "hourly"],
            "production": ["all", "summary", "annual", "monthly", "full"],
            "timeseries": [],
        },
    },
    "quantile_yearly": {
        "description": "Quantile distributions per year",
        "column_config": {
            "temporal_columns": ["year"],
            "probability_columns": ["probability"],
            "temporal_dimensions": ["year"],
            "encoding": "yearly_quantile",
        },
        "processing": {"use_swi": True},
        "period_type": {
            "windspeed": ["all", "annual"],
            "production": ["all", "summary", "annual", "full"],
            "timeseries": [],
        },
    },
    "quantile_atemporal": {
        "description": "Global quantiles without temporal dimension",
        "column_config": {
            "temporal_columns": [],
            "probability_columns": ["probability"],
            "temporal_dimensions": [],
            "encoding": "atemporal_quantile",
        },
        "processing": {"use_swi": False},
        "period_type": {
            "windspeed": ["all"],
            "production": ["all"],
            "timeseries": [],
        },
    },
}

S3_SCHEMAS = {
    "year_index_csv": {
        "description": "Gzipped CSV per (year, grid index)",
        "partition_template": "{prefix}/year={year}/index={index}/{year}_{index}.csv.gz",
        "partition_columns": ["year", "index"],
    },
    "year_varset_index_csv": {
        "description": "Gzipped CSV per (year, grid index) with a varset partition (WTK 1224 layout)",
        "partition_template": "{prefix}/year={year}/varset=all/index={index}/{index}_{year}_all.csv.gz",
        "partition_columns": ["year", "index"],
    },
    "index_csv": {
        "description": "Gzipped CSV per grid index, no temporal partition",
        "partition_template": "{prefix}/index={index}/{index}.csv.gz",
        "partition_columns": ["index"],
    },
    "tile_parquet": {
        "description": "Parquet file per spatial tile",
        "partition_template": "{prefix}/tile={tile}/data.parquet",
        "partition_columns": ["tile"],
    },
}

MODEL_CONFIG = {
    "era5-quantiles": {
        "source": "athena",
        "schema": "quantile_yearly",
        "s3_schema": "year_index_csv",
        "s3_prefix": "era5_quantiles",
        "years": {"full": list(range(2013, 2024)), "sample": [2020, 2021, 2022, 2023]},
        "heights": {"windspeed": [30, 40, 50, 60, 80, 100], "winddirection": []},
        "interpolation": True,
        "grid": "era5",
        "grid_info": {
            "min_lat": 23.402,
            "min_long": -137.725,
            "max_lat": 51.403,
            "max_long": -44.224,
            "spatial_resolution": "31 km",
            "temporal_resolution": "1 hour",
        },
        "links": ["https://www.ecmwf.int/en/forecasts/dataset/ecmwf-reanalysis-v5"],
        "references": [
            'Phillips, C., L. M. Sheridan, P. Conry, D. K. Fytanidis, D. Duplyakin, S. Zisman, N. Duboc, M. Nelson, R. Kotamarthi, R. Linn, M. Broersma, T. Spijkerboer, and H. Tinnesand. 2022. "Evaluation of Obstacle Modelling Approaches for Resource Assessment and Small Wind Turbine Siting: Case Study in the Northern Netherlands." Wind Energy Science 7: 1153-1169. https://doi.org/10.5194/wes-7-1153-2022'
        ],
    },
    "wtk-timeseries": {
        "source": "athena",
        "schema": "aggregated_mohr",
        "s3_schema": "year_varset_index_csv",
        "s3_prefix": "1224",
        "years": {"full": list(range(2000, 2021)), "sample": [2018, 2019, 2020]},
        "heights": {
            "windspeed": [40, 60, 80, 100, 120, 140, 160, 200],
            "winddirection": [],
        },
        "interpolation": True,
        "grid": "wtk",
        "grid_info": {
            "min_lat": 7.75129,
            "min_long": -179.99918,
            "max_lat": 78.392685,
            "max_long": 180.0,
            "spatial_resolution": "2 km",
            "temporal_resolution": "1 hour",
        },
        "s3": {
            "prefix": "1224",
            "partition_template": "{prefix}/year={year}/varset=all/index={index}/{index}_{year}_all.csv.gz",
            "partition_columns": ["year", "index"],
        },
        "links": ["https://www.nlr.gov/grid/wind-toolkit"],
        "references": [
            "Draxl, C., B.M. Hodge, A. Clifton, and J. McCaa. 2015. Overview and Meteorological Validation of the Wind Integration National Dataset Toolkit (Technical Report, NREL/TP-5000-61740). Golden, CO: National Laboratory of the Rockies",
            'Draxl, C., B.M. Hodge, A. Clifton, and J. McCaa. 2015. "The Wind Integration National Dataset (WIND) Toolkit." Applied Energy 151: 355366',
            "King, J., A. Clifton, and B.M. Hodge. 2014. Validation of Power Output for the WIND Toolkit (Technical Report, NREL/TP-5D00-61714). Golden, CO: National Laboratory of the Rockies",
        ],
    },
    "ensemble-quantiles": {
        "source": "athena",
        "schema": "quantile_atemporal",
        "s3_schema": "index_csv",
        "s3_prefix": "ensemble",
        "years": {"full": [], "sample": []},
        "heights": {"windspeed": [30, 40, 50, 60, 80, 100], "winddirection": []},
        "interpolation": True,
        "grid": "era5",
        "grid_info": {
            "min_lat": 23.402,
            "min_long": -137.725,
            "max_lat": 51.403,
            "max_long": -44.224,
            "spatial_resolution": "31 km",
            "temporal_resolution": "1 hour",
        },
        "links": [],
        "references": [
            "Kevin Menear, Sameer Shaik, Lindsay Sheridan, Dmitry Duplyakin, and Caleb Phillips. Methods for High-Accuracy Wind Resource Assessment to Support Distributed Wind Turbine Siting."
        ],
    },
    "wem-quantiles": {
        "source": "athena",
        "schema": "quantile_atemporal",
        "s3_schema": "tile_parquet",
        "s3_prefix": "ensemble_101_gwa_na",
        "years": {"full": [], "sample": []},
        "heights": {"windspeed": [30, 40, 50, 60, 80, 100], "winddirection": []},
        "interpolation": True,
        "grid": "gwa_na",
        "grid_info": {
            "min_lat": 24.545,
            "min_long": -124.7325,
            "max_lat": 49.3675,
            "max_long": -66.98,
            "spatial_resolution": "250m",
            "temporal_resolution": "1 hour",
        },
        "links": [],
        "references": [
            "Kevin Menear, Sameer Shaik, Lindsay Sheridan, Dmitry Duplyakin, and Caleb Phillips. Methods for High-Accuracy Wind Resource Assessment to Support Distributed Wind Turbine Siting."
        ],
    },
    "era5-timeseries": {
        "source": "s3",
        "schema": "full_hourly",
        "s3_schema": "year_index_csv",
        "s3_prefix": "era5_timeseries",
        "years": {"full": list(range(2013, 2024)), "sample": [2020, 2021, 2022, 2023]},
        "heights": {
            "windspeed": [10, 30, 40, 50, 60, 80, 100],
            "winddirection": [10, 100],
        },
        "interpolation": True,
        "grid": "era5",
        "grid_info": {
            "min_lat": 23.402,
            "min_long": -137.725,
            "max_lat": 51.403,
            "max_long": -44.224,
            "spatial_resolution": "31 km",
            "temporal_resolution": "1 hour",
        },
        "links": ["https://www.ecmwf.int/en/forecasts/dataset/ecmwf-reanalysis-v5"],
        "references": [
            'Phillips, C., L. M. Sheridan, P. Conry, D. K. Fytanidis, D. Duplyakin, S. Zisman, N. Duboc, M. Nelson, R. Kotamarthi, R. Linn, M. Broersma, T. Spijkerboer, and H. Tinnesand. 2022. "Evaluation of Obstacle Modelling Approaches for Resource Assessment and Small Wind Turbine Siting: Case Study in the Northern Netherlands." Wind Energy Science 7: 1153-1169. https://doi.org/10.5194/wes-7-1153-2022'
        ],
    },
}
