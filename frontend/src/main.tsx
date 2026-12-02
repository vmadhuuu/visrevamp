import React from "react";
import ReactDOM from "react-dom/client";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { ThemeProvider } from "@mui/material";
import { BoundaryEditorPage } from "./app/BoundaryEditorPage";
import { resetStudyCase } from "./app/studyReset";
import { theme } from "./styles/theme";
import "./styles.css";

const queryClient = new QueryClient({
  defaultOptions: { queries: { staleTime: 15_000, retry: 1 } },
});

document.documentElement.className = "h-full w-full overflow-hidden bg-[#edf2f8] antialiased";
document.body.className = "m-0 h-full min-w-[1024px] overflow-hidden text-[13px]";
document.getElementById("root")!.className = "h-full w-full overflow-hidden";

// A study session (?study=fresh or ?study=prepared) resets its case before the first query, so a refresh starts clean too.
void resetStudyCase(window.location.search).finally(() => ReactDOM.createRoot(document.getElementById("root")!).render(
  <React.StrictMode>
    <QueryClientProvider client={queryClient}>
      <ThemeProvider theme={theme}>
        <BoundaryEditorPage />
      </ThemeProvider>
    </QueryClientProvider>
  </React.StrictMode>,
));
