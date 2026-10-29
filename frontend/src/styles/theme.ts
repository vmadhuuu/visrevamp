import { createTheme } from "@mui/material/styles";

export const theme = createTheme({
  palette: {
    mode: "light",
    primary: { main: "#0a84ff", dark: "#0066cc" },
    secondary: { main: "#bf5af2" },
    background: { default: "#edf2f8", paper: "#ffffff" },
    text: { primary: "#1d1d1f", secondary: "#6e6e73" },
    divider: "rgba(29, 29, 31, 0.10)",
  },
  typography: {
    fontFamily: '-apple-system, BlinkMacSystemFont, "SF Pro Text", "Helvetica Neue", system-ui, sans-serif',
    h1: { fontSize: "1.25rem", fontWeight: 720, letterSpacing: "-0.035em" },
    h2: { fontSize: "1rem", fontWeight: 720, letterSpacing: "-0.015em" },
    body2: { fontSize: "0.81rem" },
    button: { textTransform: "none", fontWeight: 700 },
  },
  shape: { borderRadius: 12 },
  components: {
    MuiButton: {
      defaultProps: { disableElevation: true },
      styleOverrides: {
        root: { borderRadius: 10 },
        contained: {
          boxShadow: "0 5px 14px rgba(10,132,255,.22), inset 0 1px 0 rgba(255,255,255,.28)",
        },
      },
    },
    MuiChip: {
      styleOverrides: {
        root: {
          fontWeight: 650,
          borderColor: "rgba(29,29,31,.13)",
          background: "rgba(255,255,255,.58)",
          backdropFilter: "blur(12px)",
        },
      },
    },
    MuiIconButton: {
      styleOverrides: {
        root: {
          transition: "transform 140ms ease, background-color 140ms ease",
          "&:hover": { transform: "scale(1.04)" },
        },
      },
    },
    MuiOutlinedInput: {
      styleOverrides: {
        root: {
          background: "rgba(255,255,255,.55)",
          backdropFilter: "blur(14px)",
          "& fieldset": { borderColor: "rgba(29,29,31,.14)" },
        },
      },
    },
    MuiTooltip: { defaultProps: { arrow: true } },
  },
});
