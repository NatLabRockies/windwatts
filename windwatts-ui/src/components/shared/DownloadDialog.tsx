import {
  Dialog,
  DialogTitle,
  DialogContent,
  DialogActions,
  DialogContentText,
  Button,
  Box,
  Typography,
  CircularProgress,
  Alert,
  Skeleton,
  FormControlLabel,
  RadioGroup,
  Radio,
  Checkbox,
  Card,
  CardContent,
  Tooltip,
  ToggleButton,
  TextField,
  InputAdornment,
  Chip,
} from "@mui/material";
import InfoOutlinedIcon from "@mui/icons-material/InfoOutlined";
import { useState, useContext } from "react";
import { DATA_MODEL_INFO, MAX_EXPORT_HEIGHTS } from "../../constants";
import { useDownloadCSVFile, useNearestGridLocation } from "../../hooks";
import { SettingsContext } from "../../providers/SettingsContext";
import { formatCoordinate, validateExportHeight } from "../../utils";
import { SettingToggleButtonGroup } from "../settings/SettingToggleButtonGroup";

export const DownloadDialog = ({ onClose }: { onClose: () => void }) => {
  const [downloadError, setDownloadError] = useState<string | null>(null);
  const [heightInput, setHeightInput] = useState("");
  const [heightInputError, setHeightInputError] = useState<string | null>(null);

  const [n_neighbors, setN_neighbors] = useState(1); // single nearest neighbor
  void setN_neighbors; // avoid unused variable warning

  const {
    canDownload,
    isDownloading,
    downloadFile,
    downloadBatchFiles,
    turbine,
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
  } = useDownloadCSVFile();

  const { currentPosition, preferredModel, hubHeight } =
    useContext(SettingsContext);

  const hasHeightOptions = availableHeights.length > 0;
  const hasSelectedHeights = heightMode === "all" || selectedHeights.length > 0;
  const minHeight = Math.min(...availableHeights);
  const maxHeight = Math.max(...availableHeights);
  const sortedSelectedHeights = [...selectedHeights].sort((a, b) => a - b);
  const interpolatedHeights = sortedSelectedHeights.filter(
    (h) => !availableHeights.includes(h)
  );
  const isWindDirectionChecked =
    includeWindDirection && canIncludeWindDirection;
  const formatHeights = (heights: number[], separator: string) => {
    return heights.map((h) => `${h}m`).join(separator);
  };
  const windDirectionCaption = canIncludeWindDirection
    ? `Add wind direction at ${formatHeights(exportDirectionHeights, ", ")} (native heights, not interpolated)`
    : period !== "hourly" || includeEnergy
      ? "Available for hourly exports without energy results"
      : `Select ${formatHeights(windDirectionHeights, " or ")} to include wind direction`;

  const handleNativeHeightsChange = (
    _: React.MouseEvent<HTMLElement>,
    newNativeHeights: number[]
  ) => {
    const newHeights = [...newNativeHeights, ...interpolatedHeights];
    if (newHeights.length > MAX_EXPORT_HEIGHTS) return;
    setSelectedHeights(newHeights);
  };

  const handleHeightModeChange = (newMode: "all" | "custom") => {
    setHeightMode(newMode);
    if (newMode === "custom" && selectedHeights.length === 0) {
      const roundedHubHeight = Math.round(hubHeight);
      const isSelectable = canInterpolate
        ? roundedHubHeight >= minHeight && roundedHubHeight <= maxHeight
        : availableHeights.includes(roundedHubHeight);
      if (isSelectable) {
        setSelectedHeights([roundedHubHeight]);
      }
    }
  };

  const addCustomHeight = () => {
    if (heightInput.trim() === "") return;
    const parsed = Number(heightInput);
    const error = validateExportHeight(
      parsed,
      selectedHeights,
      availableHeights,
      MAX_EXPORT_HEIGHTS
    );
    if (error) {
      setHeightInputError(error);
      return;
    }
    setSelectedHeights([...selectedHeights, parsed]);
    setHeightInput("");
    setHeightInputError(null);
  };

  const removeHeight = (height: number) => {
    setSelectedHeights(selectedHeights.filter((h) => h !== height));
  };

  const handleHeightInputKeyDown = (
    e: React.KeyboardEvent<HTMLInputElement>
  ) => {
    if (e.key === "Enter") addCustomHeight();
  };

  const {
    gridLocations,
    isLoading: isLoadingGridLocation,
    error: gridLocationError,
    retry: retryGridLocation,
  } = useNearestGridLocation(n_neighbors);

  const { lat, lng } = currentPosition || {};
  const dataModel =
    preferredModel === "wem-quantiles" ? "era5-quantiles" : preferredModel;
  const downloadInfo = dataModel ? DATA_MODEL_INFO[dataModel] : null;

  const nearestGridLocation =
    gridLocations.length > 0 ? gridLocations[0] : null;
  const hasError = !!(gridLocationError || downloadError);
  const isProcessing = isDownloading || isLoadingGridLocation;

  const hasEnoughNeighbors =
    (n_neighbors === 1 && gridLocations.length >= 1) ||
    (n_neighbors > 1 && gridLocations.length >= n_neighbors);

  const canConfirm =
    !isProcessing &&
    !hasError &&
    !!gridLocations &&
    hasEnoughNeighbors &&
    hasSelectedHeights;

  const handleConfirm = async () => {
    setDownloadError(null);

    if (gridLocations.length === 0) {
      setDownloadError("No nearest grid locations available.");
      return;
    }

    try {
      if (n_neighbors === 1 && nearestGridLocation) {
        const result = await downloadFile(
          nearestGridLocation.latitude!,
          nearestGridLocation.longitude!,
          nearestGridLocation.index
        );

        if (!result.success) {
          const errorMessage =
            result.error instanceof Error
              ? result.error.message
              : "Download failed";
          setDownloadError(errorMessage);
          return;
        }

        onClose();
      } else if (n_neighbors > 1) {
        const selection = gridLocations.slice(0, n_neighbors);
        if (selection.length < 2) {
          setDownloadError(
            "Not enough neighbor grid points available for batch download."
          );
          return;
        }

        const result = await downloadBatchFiles(selection);
        if (!result.success) {
          const errorMessage =
            result.error instanceof Error
              ? result.error.message
              : "Batch download failed";
          setDownloadError(errorMessage);
          return;
        }

        onClose();
      }
    } catch (error) {
      const errorMessage =
        error instanceof Error ? error.message : "Unexpected error occurred";
      setDownloadError(errorMessage);
    }
  };

  const handleClose = () => {
    if (isProcessing) return;
    setDownloadError(null);
    onClose();
  };

  const handleRetry = () => {
    if (gridLocationError) {
      retryGridLocation();
    } else if (downloadError) {
      handleConfirm();
    }
  };

  const handleAction = hasError ? handleRetry : handleConfirm;

  return (
    <Dialog
      open={true}
      onClose={handleClose}
      aria-labelledby="download-dialog-title"
      aria-describedby="download-dialog-description"
      maxWidth="sm"
      fullWidth
    >
      <DialogTitle id="download-dialog-title">
        Export Wind Data
        {isProcessing && <CircularProgress size={20} sx={{ ml: 2 }} />}
      </DialogTitle>
      <DialogContent>
        <DialogContentText id="download-dialog-description" component="div">
          {/* Missing data warning */}
          {!canDownload && (
            <Alert severity="warning" sx={{ mb: 2 }}>
              <Typography variant="body2">
                <strong>Missing required information</strong>
              </Typography>
              <Typography variant="body2" sx={{ mt: 1, fontSize: "0.85em" }}>
                Please select a location and data model from the settings before
                downloading.
              </Typography>
            </Alert>
          )}

          {/* Selected coordinates */}
          {canDownload && lat !== undefined && lng !== undefined && (
            <Typography variant="body2" sx={{ mb: 1 }}>
              <strong>Selected Coordinates:</strong> ({formatCoordinate(lat)},{" "}
              {formatCoordinate(lng)})
            </Typography>
          )}

          {/* Grid location loading */}
          {isLoadingGridLocation && (
            <Box sx={{ mb: 1 }}>
              <Typography variant="body2" sx={{ mb: 1 }}>
                <strong>Data Grid Coordinates:</strong>
              </Typography>
              <Skeleton variant="text" width="60%" height={20} />
              <Skeleton
                variant="text"
                width="80%"
                height={16}
                sx={{ mt: 0.5 }}
              />
            </Box>
          )}

          {/* Grid location error */}
          {gridLocationError && (
            <Alert severity="error" sx={{ mb: 2 }}>
              <Typography variant="body2">
                <strong>Failed to fetch grid location:</strong>{" "}
                {gridLocationError}
              </Typography>
              <Typography variant="body2" sx={{ mt: 1, fontSize: "0.85em" }}>
                Please try again or contact support if the problem persists.
              </Typography>
            </Alert>
          )}

          {/* Download error */}
          {downloadError && (
            <Alert severity="error" sx={{ mb: 2 }}>
              <Typography variant="body2">
                <strong>Download failed:</strong> {downloadError}
              </Typography>
              <Typography variant="body2" sx={{ mt: 1, fontSize: "0.85em" }}>
                Please try again.
              </Typography>
            </Alert>
          )}

          {/* Grid location success */}
          {nearestGridLocation && !isLoadingGridLocation && (
            <Box sx={{ mb: 1 }}>
              <Typography variant="body2">
                <Tooltip
                  title="Wind data is available at specific grid points. The download will contain data from the nearest grid point to your selected location."
                  placement="top"
                  arrow
                >
                  <Box
                    component="span"
                    sx={{
                      display: "inline-flex",
                      alignItems: "center",
                      gap: 0.3,
                    }}
                  >
                    <strong>Data Grid Coordinates</strong>
                    <InfoOutlinedIcon sx={{ fontSize: 14 }} />
                  </Box>
                </Tooltip>
                : ({formatCoordinate(nearestGridLocation.latitude!)},{" "}
                {formatCoordinate(nearestGridLocation.longitude!)})
              </Typography>
            </Box>
          )}

          {/* Data model information */}
          {isLoadingGridLocation ? (
            <Box>
              <Skeleton variant="text" width="70%" height={20} sx={{ mb: 1 }} />
              <Skeleton variant="text" width="50%" height={20} sx={{ mb: 1 }} />
              <Skeleton variant="text" width="90%" height={20} sx={{ mb: 1 }} />
              <Skeleton variant="text" width="85%" height={20} />
            </Box>
          ) : (
            downloadInfo && (
              <>
                <Typography variant="body2" sx={{ mb: 1 }}>
                  <strong>Data Source:</strong> {downloadInfo.description}
                </Typography>
              </>
            )
          )}

          {/* Download progress */}
          {isDownloading && (
            <Alert severity="info" sx={{ mt: 2 }}>
              <Box sx={{ display: "flex", alignItems: "center" }}>
                <CircularProgress size={16} sx={{ mr: 1 }} />
                <Typography variant="body2">
                  Preparing your download... This may take a few moments.
                </Typography>
              </Box>
            </Alert>
          )}
        </DialogContentText>

        {/* Download Options */}
        {canDownload && !isLoadingGridLocation && (
          <Box sx={{ mt: 2, display: "flex", flexDirection: "column", gap: 2 }}>
            {/* Time Period Selection Card */}
            <Card variant="outlined">
              <CardContent>
                <RadioGroup
                  row
                  value={period}
                  onChange={(e) =>
                    setPeriod(e.target.value as "hourly" | "monthly")
                  }
                  sx={{ gap: 2, mb: -1 }}
                >
                  <FormControlLabel
                    value="hourly"
                    control={<Radio size="small" />}
                    label={
                      <Box sx={{ ml: 0.5 }}>
                        <Typography variant="body2" sx={{ fontWeight: 500 }}>
                          Hourly Data
                        </Typography>
                        <Typography
                          variant="caption"
                          sx={{ color: "text.secondary", display: "block" }}
                        >
                          Full resolution (~8,760 records/year)
                        </Typography>
                      </Box>
                    }
                  />
                  <FormControlLabel
                    value="monthly"
                    control={<Radio size="small" />}
                    label={
                      <Box sx={{ ml: 0.5 }}>
                        <Typography variant="body2" sx={{ fontWeight: 500 }}>
                          Monthly Data
                        </Typography>
                        <Typography
                          variant="caption"
                          sx={{ color: "text.secondary", display: "block" }}
                        >
                          Aggregated (~12 records/year)
                        </Typography>
                      </Box>
                    }
                  />
                </RadioGroup>
              </CardContent>
            </Card>

            {/* Height Selection Card */}
            <Card variant="outlined">
              <CardContent>
                <Typography
                  variant="subtitle2"
                  sx={{ fontWeight: 600, mb: 1.5 }}
                >
                  Heights
                </Typography>
                <RadioGroup
                  row
                  value={heightMode}
                  onChange={(e) =>
                    handleHeightModeChange(e.target.value as "all" | "custom")
                  }
                  sx={{ gap: 2, mb: heightMode === "all" ? -1 : 0 }}
                >
                  <FormControlLabel
                    value="all"
                    control={<Radio size="small" />}
                    label={
                      <Box sx={{ ml: 0.5 }}>
                        <Typography variant="body2" sx={{ fontWeight: 500 }}>
                          All Heights
                        </Typography>
                        <Typography
                          variant="caption"
                          sx={{ color: "text.secondary", display: "block" }}
                        >
                          {isLoadingModelInfo ? (
                            <Skeleton variant="text" width={120} />
                          ) : hasHeightOptions ? (
                            <Tooltip
                              title={`Windspeed at ${availableHeights.map((h) => `${h}m`).join(", ")}`}
                              placement="top"
                              arrow
                            >
                              <Box
                                component="span"
                                sx={{
                                  display: "inline-flex",
                                  alignItems: "center",
                                  gap: 0.3,
                                }}
                              >
                                {availableHeights.length} heights, {minHeight}–
                                {maxHeight}m
                                <InfoOutlinedIcon sx={{ fontSize: 12 }} />
                              </Box>
                            </Tooltip>
                          ) : (
                            "All supported heights"
                          )}
                        </Typography>
                      </Box>
                    }
                  />
                  <FormControlLabel
                    value="custom"
                    disabled={!hasHeightOptions}
                    control={<Radio size="small" />}
                    label={
                      <Box sx={{ ml: 0.5 }}>
                        <Typography variant="body2" sx={{ fontWeight: 500 }}>
                          Choose Heights
                        </Typography>
                        <Typography
                          variant="caption"
                          sx={{ color: "text.secondary", display: "block" }}
                        >
                          Specific or custom heights
                        </Typography>
                      </Box>
                    }
                  />
                </RadioGroup>

                {heightMode === "custom" && (
                  <Box sx={{ mt: 2 }}>
                    {/* Native heights */}
                    <SettingToggleButtonGroup
                      value={selectedHeights.filter((h) =>
                        availableHeights.includes(h)
                      )}
                      onChange={handleNativeHeightsChange}
                      size="small"
                      aria-label="export heights"
                      sx={{ flexWrap: "wrap" }}
                    >
                      {availableHeights.map((h) => (
                        <ToggleButton key={h} value={h}>
                          <Typography variant="body2">{h}m</Typography>
                        </ToggleButton>
                      ))}
                    </SettingToggleButtonGroup>
                    {/* Custom height input (only when the model interpolates) */}
                    {canInterpolate && (
                      <Box
                        sx={{
                          display: "flex",
                          alignItems: "flex-start",
                          gap: 1,
                          mt: 2,
                        }}
                      >
                        <TextField
                          value={heightInput}
                          onChange={(e) => {
                            setHeightInput(e.target.value);
                            setHeightInputError(null);
                          }}
                          onKeyDown={handleHeightInputKeyDown}
                          size="small"
                          type="number"
                          label="Custom height"
                          error={!!heightInputError}
                          helperText={heightInputError}
                          slotProps={{
                            input: {
                              endAdornment: (
                                <InputAdornment position="end">
                                  m
                                </InputAdornment>
                              ),
                            },
                            htmlInput: {
                              min: minHeight,
                              max: maxHeight,
                              step: 1,
                              "aria-label": "custom height input",
                            },
                          }}
                          sx={{ width: 160 }}
                        />
                        <Button
                          onClick={addCustomHeight}
                          variant="outlined"
                          disabled={heightInput.trim() === ""}
                          sx={{ textTransform: "none", height: 40 }}
                        >
                          Add
                        </Button>
                      </Box>
                    )}

                    {/* Custom (interpolated) heights */}
                    {interpolatedHeights.length > 0 && (
                      <Box
                        sx={{
                          display: "flex",
                          flexWrap: "wrap",
                          gap: 1,
                          mt: 1,
                        }}
                      >
                        {interpolatedHeights.map((h) => (
                          <Chip
                            key={h}
                            label={`${h}m`}
                            size="small"
                            variant="outlined"
                            color="primary"
                            onDelete={() => removeHeight(h)}
                          />
                        ))}
                      </Box>
                    )}

                    {canInterpolate && (
                      <Typography
                        variant="caption"
                        sx={{ mt: 1, display: "block" }}
                      >
                        * Heights between {minHeight}m and {maxHeight}m that are
                        not listed above are interpolated (no extrapolation).
                      </Typography>
                    )}
                    {/* Summary */}
                    {sortedSelectedHeights.length > 0 ? (
                      <Typography variant="body2" sx={{ mt: 1 }}>
                        <strong>Export includes:</strong>{" "}
                        {sortedSelectedHeights.map((h) => `${h}m`).join(", ")}
                        {includeEnergy && " (with energy for each height)"}
                      </Typography>
                    ) : (
                      <Typography
                        variant="body2"
                        sx={{ mt: 1, color: "warning.main" }}
                      >
                        Select at least one height to export.
                      </Typography>
                    )}
                  </Box>
                )}
              </CardContent>
            </Card>

            {/* Include Winddirection Option Card */}
            {windDirectionHeights.length > 0 && (
              <Card
                variant="outlined"
                sx={{
                  bgcolor: isWindDirectionChecked
                    ? "action.hover"
                    : "transparent",
                  transition: "all 0.2s ease",
                }}
              >
                <CardContent>
                  <FormControlLabel
                    disabled={!canIncludeWindDirection}
                    control={
                      <Checkbox
                        checked={isWindDirectionChecked}
                        onChange={(e) =>
                          setIncludeWindDirection(e.target.checked)
                        }
                        size="small"
                      />
                    }
                    label={
                      <Box sx={{ ml: 1 }}>
                        <Typography
                          variant="subtitle2"
                          sx={{
                            fontWeight: 600,
                            color: isWindDirectionChecked
                              ? "primary.main"
                              : canIncludeWindDirection
                                ? "text.primary"
                                : "text.disabled",
                          }}
                        >
                          Include Wind Direction
                        </Typography>
                        <Typography
                          variant="caption"
                          sx={{
                            color: "text.secondary",
                            display: "block",
                            mt: 0.5,
                          }}
                        >
                          {windDirectionCaption}
                        </Typography>
                      </Box>
                    }
                    sx={{ width: "100%", alignItems: "flex-start", mb: -1 }}
                  />
                </CardContent>
              </Card>
            )}

            {/* Include Energy Option Card */}
            <Card
              variant="outlined"
              sx={{
                bgcolor: includeEnergy ? "action.hover" : "transparent",
                transition: "all 0.2s ease",
              }}
            >
              <CardContent>
                <FormControlLabel
                  control={
                    <Checkbox
                      checked={includeEnergy}
                      onChange={(e) => setIncludeEnergy(e.target.checked)}
                      size="small"
                    />
                  }
                  label={
                    <Box sx={{ ml: 1 }}>
                      <Typography
                        variant="subtitle2"
                        sx={{
                          fontWeight: 600,
                          color: includeEnergy
                            ? "primary.main"
                            : "text.primary",
                        }}
                      >
                        Include Energy Results
                      </Typography>
                      <Typography
                        variant="caption"
                        sx={{
                          color: "text.secondary",
                          display: "block",
                          mt: 0.5,
                        }}
                      >
                        Add calculated energy output columns using {turbine}{" "}
                        power curve
                      </Typography>
                    </Box>
                  }
                  sx={{ width: "100%", alignItems: "flex-start", mb: -1 }}
                />
              </CardContent>
            </Card>

            {/* Dataset Selection Card */}
            <Card variant="outlined">
              <CardContent>
                <Typography
                  variant="subtitle2"
                  sx={{ fontWeight: 600, mb: 1.5 }}
                >
                  📊 Dataset Size
                </Typography>
                <RadioGroup
                  row
                  value={yearSet}
                  onChange={(e) =>
                    setYearSet(e.target.value as "full" | "sample")
                  }
                  sx={{ gap: 2, mb: -1 }}
                >
                  <FormControlLabel
                    value="full"
                    control={<Radio size="small" />}
                    label={
                      <Box sx={{ ml: 0.5 }}>
                        <Typography variant="body2" sx={{ fontWeight: 500 }}>
                          Complete Dataset
                        </Typography>
                        <Typography
                          variant="caption"
                          sx={{ color: "text.secondary", display: "block" }}
                        >
                          {fullYearRange}
                        </Typography>
                      </Box>
                    }
                  />
                  <FormControlLabel
                    value="sample"
                    control={<Radio size="small" />}
                    label={
                      <Box sx={{ ml: 0.5 }}>
                        <Typography variant="body2" sx={{ fontWeight: 500 }}>
                          Sample Preview
                        </Typography>
                        <Typography
                          variant="caption"
                          sx={{ color: "text.secondary", display: "block" }}
                        >
                          {sampleYearRange}
                        </Typography>
                      </Box>
                    }
                  />
                </RadioGroup>
              </CardContent>
            </Card>
          </Box>
        )}
      </DialogContent>
      <DialogActions sx={{ px: 3, pb: 2 }}>
        <Button
          onClick={handleClose}
          variant="outlined"
          sx={{ textTransform: "none" }}
        >
          Cancel
        </Button>
        <Button
          onClick={handleAction}
          variant="contained"
          disabled={!canConfirm}
          sx={{ textTransform: "none" }}
        >
          {isDownloading
            ? "Exporting..."
            : isLoadingGridLocation
              ? "Loading..."
              : hasError
                ? "Retry"
                : "Export Data"}
        </Button>
      </DialogActions>
    </Dialog>
  );
};
