import { useMediaQuery } from "@mui/material";
import { useTheme } from "@mui/material/styles";
import { MapViewDesktop } from "./desktop-view";
import { MapViewMobile } from "./mobile-view";
import { MOBILE_BREAKPOINT } from "../constants";

export const MapView = () => {
  const theme = useTheme();
  const isMobile = useMediaQuery(theme.breakpoints.down(MOBILE_BREAKPOINT));

  return isMobile ? <MapViewMobile /> : <MapViewDesktop />;
};
