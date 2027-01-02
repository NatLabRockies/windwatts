import { useState, useContext, useMemo } from "react";
import useSWR from "swr";
import { getExportCSV, getBatchExportCSV, getModelInfo } from "../services/api";
import { downloadWindDataCSV, downloadWindDataZIP } from "../services/download";
import { SettingsContext } from "../providers/SettingsContext";
import { TIMESERIES_DOWNLOAD_MODEL } from "../constants";
import {
  isCustomTurbineId,
  resolveCustomCurve,
  getTurbineLabel,
} from "../utils";
import { GridLocation } from "../types";

export const useDownloadCSVFile = () => {
  const [heightMode, setHeightMode] = useState<"custom" | "all">("all");
  const [selectedHeights, setSelectedHeights] = useState<number[]>([]);
  const [isDownloading, setIsDownloading] = useState(false);
  const [includeEnergy, setIncludeEnergy] = useState(false);
  const [period, setPeriod] = useState<"hourly" | "monthly">("hourly");
  const [yearSet, setYearSet] = useState<"full" | "sample">("full");
  const [includeWindDirection, setIncludeWindDirection] = useState(false);
  const { currentPosition, preferredModel, turbine, customCurves } =
    useContext(SettingsContext);
  const dataModel =
    preferredModel === "wem-quantiles" ? "era5-quantiles" : preferredModel;
  const { lat, lng } = currentPosition || {};

  const isCustomTurbine = isCustomTurbineId(turbine);
  const customCurve = resolveCustomCurve(turbine, customCurves);

  const turbineLabel = getTurbineLabel(turbine, customCurves);

  const canDownload = !!(lat && lng && dataModel);

  // Exports come from the timeseries model, so its /info drives the options
  const downloadModel = TIMESERIES_DOWNLOAD_MODEL;
  const { data: modelInfo, isLoading: isLoadingModelInfo } = useSWR(
    `/api/v1/${downloadModel}/info`,
    () => getModelInfo(downloadModel)
  );

  const availableHeights: number[] = useMemo(() => {
    const heights = modelInfo?.available_heights?.windspeed ?? [];
    return [...heights].sort((a, b) => a - b);
  }, [modelInfo]);
  const canInterpolate: boolean = modelInfo?.supports_interpolation === "True";

  const windDirectionHeights: number[] = useMemo(() => {
    const heights = modelInfo?.available_heights?.winddirection ?? [];
    return [...heights].sort((a, b) => a - b);
  }, [modelInfo]);

  const exportDirectionHeights: number[] =
    heightMode === "all"
      ? windDirectionHeights
      : windDirectionHeights.filter((h) => selectedHeights.includes(h));

  const canIncludeWindDirection: boolean =
    exportDirectionHeights.length > 0 && !includeEnergy && period === "hourly";

  const fullYearRange: string = useMemo(() => {
    if (!modelInfo?.available_years) return "All available years";
    const years = modelInfo.available_years;
    if (years.length === 0) return "All available years";
    if (years.length === 1) return `${years[0]}`;
    return `${years[0]}-${years[years.length - 1]}`;
  }, [modelInfo]);

  const sampleYearRange: string = useMemo(() => {
    if (!modelInfo?.sample_years) return "Recent years";
    const years = modelInfo.sample_years;
    if (years.length === 0) return "Recent years";
    if (years.length === 1) return `${years[0]}`;
    if (years.length <= 4) return years.join(", ");
    return `${years[0]}-${years[years.length - 1]}`;
  }, [modelInfo]);

  const heights: number[] | undefined =
    heightMode === "custom" && selectedHeights.length > 0
      ? [...selectedHeights].sort((a, b) => a - b)
      : undefined;

  const downloadFile = async (
    gridLat: number,
    gridLng: number,
    gridIndex: string
  ) => {
    try {
      setIsDownloading(true);

      const response: Response = await getExportCSV(
        {
          gridIndex: gridIndex,
          dataModel: downloadModel,
          period: period,
          ...(includeEnergy
            ? isCustomTurbine && customCurve
              ? { customPowerCurve: customCurve.data }
              : { turbine }
            : {}),
          yearSet: yearSet,
          heights: heights,
          includeWindDirection: canIncludeWindDirection && includeWindDirection,
        },
        includeEnergy
      );

      await downloadWindDataCSV(response, gridLat, gridLng);
      return { success: true };
    } catch (error) {
      console.error("Download failed:", error);
      return { success: false, error };
    } finally {
      setIsDownloading(false);
    }
  };

  const downloadBatchFiles = async (gridLocations: GridLocation[]) => {
    try {
      setIsDownloading(true);

      const response: Response = await getBatchExportCSV(
        {
          gridLocations: gridLocations,
          dataModel: downloadModel,
          period: period,
          ...(includeEnergy
            ? isCustomTurbine && customCurve
              ? { customPowerCurve: customCurve.data }
              : { turbine }
            : {}),
          yearSet: yearSet,
          heights: heights,
          includeWindDirection: canIncludeWindDirection && includeWindDirection,
        },
        includeEnergy
      );

      await downloadWindDataZIP(response, lat!, lng!);
      return { success: true };
    } catch (error) {
      console.error("Batch Download failed:", error);
      return { success: false, error };
    } finally {
      setIsDownloading(false);
    }
  };

  return {
    canDownload,
    isDownloading,
    downloadFile,
    downloadBatchFiles,
    turbine: turbineLabel,
    includeEnergy,
    setIncludeEnergy,
    period,
    setPeriod,
    yearSet,
    setYearSet,
    fullYearRange,
    sampleYearRange,
    heightMode,
    setHeightMode,
    selectedHeights,
    setSelectedHeights,
    availableHeights,
    canInterpolate,
    isLoadingModelInfo,
    includeWindDirection,
    setIncludeWindDirection,
    windDirectionHeights,
    exportDirectionHeights,
    canIncludeWindDirection,
  };
};
