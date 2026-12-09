import { useMediaQuery } from "@mui/material";
import { useTheme } from "@mui/material/styles";
import { LayoutDesktop } from "./desktop-view";
import { LayoutMobile } from "./mobile-view";
import { MOBILE_BREAKPOINT } from "../constants";

export const Layout = () => {
  const theme = useTheme();
  const isMobile = useMediaQuery(theme.breakpoints.down(MOBILE_BREAKPOINT));

  return isMobile ? <LayoutMobile /> : <LayoutDesktop />;
};
