import { useState } from "react";
import { Link as RouterLink, useLocation } from "react-router-dom";
import {
  Link,
  Box,
  AppBar,
  Toolbar,
  Stack,
  IconButton,
  Menu,
  MenuItem,
  useMediaQuery,
} from "@mui/material";
import { useTheme } from "@mui/material/styles";
import { Menu as MenuIcon } from "@mui/icons-material";
import {
  HEADER_LOGO_HEIGHT,
  MOBILE_BREAKPOINT,
  PHONE_HEADER_LOGO_HEIGHT,
  TABLET_HEADER_LOGO_HEIGHT,
} from "../constants";

const NAV_ITEMS = [
  { label: "Map", to: "/" },
  { label: "About", to: "/about" },
  { label: "Research", to: "/research" },
];

const NAV_MENU_ID = "app-nav-menu";

export const AppHeader = () => {
  const APP_TITLE = import.meta.env.VITE_APP_TITLE || "Wind Watts";
  const location = useLocation();
  const theme = useTheme();
  const isMobile = useMediaQuery(theme.breakpoints.down(MOBILE_BREAKPOINT));
  const [menuAnchor, setMenuAnchor] = useState<HTMLElement | null>(null);
  const menuOpen = Boolean(menuAnchor);

  const isActive = (to: string) => location.pathname === to;
  const closeMenu = () => setMenuAnchor(null);

  return (
    <AppBar
      position="static"
      sx={{
        bgcolor: "background.paper",
        borderBottom: "1px solid #ddd",
      }}
    >
      <Toolbar
        sx={{ display: "flex", justifyContent: "space-between", gap: 2 }}
      >
        {isMobile && (
          <>
            <IconButton
              edge="start"
              aria-label="open navigation menu"
              aria-controls={menuOpen ? NAV_MENU_ID : undefined}
              aria-haspopup="true"
              aria-expanded={menuOpen ? "true" : undefined}
              onClick={(event) => setMenuAnchor(event.currentTarget)}
              sx={{ color: "text.primary" }}
            >
              <MenuIcon />
            </IconButton>
            <Menu
              id={NAV_MENU_ID}
              anchorEl={menuAnchor}
              open={menuOpen}
              onClose={closeMenu}
            >
              {NAV_ITEMS.map((item) => (
                <MenuItem
                  key={item.to}
                  component={RouterLink}
                  to={item.to}
                  selected={isActive(item.to)}
                  onClick={closeMenu}
                >
                  {item.label}
                </MenuItem>
              ))}
            </Menu>
          </>
        )}

        {/* Title truncates instead of overflowing on very narrow phones */}
        <Link
          to="/"
          component={RouterLink}
          underline="none"
          sx={{
            typography: { xs: "h6", [MOBILE_BREAKPOINT]: "h5" },
            color: "text.primary",
            whiteSpace: "nowrap",
            overflow: "hidden",
            textOverflow: "ellipsis",
            minWidth: 0,
            flexGrow: isMobile ? 1 : 0,
          }}
        >
          {APP_TITLE}
        </Link>

        {!isMobile && (
          <Stack
            component="nav"
            aria-label="primary navigation"
            direction="row"
            spacing={3}
          >
            {NAV_ITEMS.map((item) => {
              const active = isActive(item.to);
              return (
                <Link
                  key={item.to}
                  to={item.to}
                  component={RouterLink}
                  underline={active ? "always" : "hover"}
                  sx={{
                    color: active ? "primary.main" : "text.secondary",
                    fontWeight: active ? 600 : 400,
                    fontSize: "0.95rem",
                    whiteSpace: "nowrap",
                  }}
                >
                  {item.label}
                </Link>
              );
            })}
          </Stack>
        )}

        <Link
          href="https://www.nlr.gov"
          target="_blank"
          rel="noopener noreferrer"
          underline="none"
        >
          <Box
            component="img"
            sx={{
              height: {
                xs: PHONE_HEADER_LOGO_HEIGHT,
                sm: TABLET_HEADER_LOGO_HEIGHT,
                [MOBILE_BREAKPOINT]: HEADER_LOGO_HEIGHT,
              },
            }}
            src="/assets/nlr-logo-horizontal.svg"
            alt="NLR Logo"
          />
        </Link>
      </Toolbar>
    </AppBar>
  );
};
