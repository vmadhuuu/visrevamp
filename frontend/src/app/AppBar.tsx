import { History, RotateCcw, Undo2 } from "lucide-react";
import {
  Box,
  Button,
  FormControl,
  IconButton,
  InputLabel,
  ListSubheader,
  MenuItem,
  Select,
  Stack,
  Tooltip,
} from "@mui/material";
import type { api } from "../services/api";
import type { PlanDataset, RealDatasetKey } from "../types";

// White-on-blue controls for the app bar (the theme's inputs and chips are styled for white panels).
const appBarControl = {
  color: "#ffffff",
  "&:hover": { backgroundColor: "rgba(255,255,255,.12)" },
  "&.Mui-disabled": { color: "rgba(255,255,255,.4)" },
} as const;
const appBarSelect = {
  width: 158,
  "& .MuiInputLabel-root, & .MuiInputLabel-root.Mui-focused": {
    color: "rgba(255,255,255,.78)",
  },
  "& .MuiOutlinedInput-root": {
    color: "#ffffff",
    background: "rgba(255,255,255,.12)",
    backdropFilter: "none",
  },
  "& .MuiOutlinedInput-notchedOutline, & .MuiOutlinedInput-root:hover .MuiOutlinedInput-notchedOutline, & .MuiOutlinedInput-root.Mui-focused .MuiOutlinedInput-notchedOutline":
    { borderColor: "rgba(255,255,255,.45)" },
  "& .MuiSelect-icon": { color: "#ffffff" },
} as const;

type DatasetSummaries = Awaited<ReturnType<typeof api.realBoundaryDatasets>>;
const TEXT = "text:";

/** App bar: the interface's blue as chrome, white controls, and a display face for the name. */
export function AppBar({
  showDatasetSelector,
  datasets,
  datasetKey,
  onDatasetChange,
  textDatasets = [],
  activeTextDataset = null,
  onTextDatasetChange,
  reviewMention,
  taskTitle,
  undoDisabled,
  onUndo,
  revertDisabled,
  onRevert,
  historyDisabled,
  onOpenHistory,
}: {
  showDatasetSelector: boolean;
  datasets: DatasetSummaries;
  datasetKey: RealDatasetKey;
  onDatasetChange: (next: RealDatasetKey) => void;
  /** Text datasets with reference governance (prototype), and the one open, if any. */
  textDatasets?: PlanDataset[];
  activeTextDataset?: string | null;
  onTextDatasetChange?: (datasetId: string) => void;
  reviewMention: string;
  taskTitle: string;
  undoDisabled: boolean;
  onUndo: () => void;
  revertDisabled: boolean;
  onRevert: () => void;
  historyDisabled: boolean;
  onOpenHistory: () => void;
}) {
  // Research datasets: the text planner populations and the table workspace. MAmmoTab (the table
  // workspace's MAmmoTab25 and the planner's MAmmoTab table fixture) and the hand-picked AIDA reference
  // stress tests (decision 302) are development fixtures.
  const DEVELOPMENT = new Set(["mammotab25", "mammotab", "aida-stress-tests"]);
  const plannerText = textDatasets.filter((item) => item.modality !== "table" && !DEVELOPMENT.has(item.id));
  const plannerTable = textDatasets.filter((item) => item.modality === "table" && !DEVELOPMENT.has(item.id));
  const tableWorkspace = datasets.filter((item) => !DEVELOPMENT.has(item.key));
  const devTable = datasets.filter((item) => DEVELOPMENT.has(item.key) && !activeTextDataset && datasetKey === item.key);
  const devPlanner = textDatasets.filter((item) => DEVELOPMENT.has(item.id) && item.id === activeTextDataset);
  const option = (item: PlanDataset, suffix = "") => (
    <MenuItem key={item.id} value={`${TEXT}${item.id}`} data-testid={`dataset-option-${item.id}`} title={item.status_note}>
      {item.name} · {item.split}{suffix}
    </MenuItem>
  );
  return (
    <header className="flex min-h-[48px] min-w-[1180px] items-center gap-3 overflow-hidden border-b border-[#174d91] bg-[#1f5fb0] px-3 text-white shadow-[0_1px_0_rgba(255,255,255,.08)_inset]">
      <a
        href="/"
        className="shrink-0 px-1.5 text-[21px] font-bold leading-none tracking-[-0.01em] text-white no-underline hover:text-white/85"
        style={{
          fontFamily: "'Space Grotesk', 'Avenir Next', system-ui, sans-serif",
        }}
      >
        ConVera
      </a>
      <div className="h-6 w-px shrink-0 bg-white/25" />
      {showDatasetSelector && (
        <FormControl size="small" sx={appBarSelect}>
          <InputLabel>Dataset</InputLabel>
          <Select
            data-testid="dataset-selector"
            label="Dataset"
            value={activeTextDataset ? `${TEXT}${activeTextDataset}` : datasetKey}
            onChange={(event) => {
              const value = String(event.target.value);
              if (value.startsWith(TEXT)) onTextDatasetChange?.(value.slice(TEXT.length));
              else onDatasetChange(value as RealDatasetKey);
            }}
          >
            {plannerText.length > 0 && <ListSubheader>Text datasets</ListSubheader>}
            {plannerText.map((item) => option(item))}
            {plannerTable.length > 0 && <ListSubheader>Table datasets</ListSubheader>}
            {plannerTable.map((item) => option(item))}
            <ListSubheader>Legacy table workspace (machine boundary)</ListSubheader>
            {tableWorkspace.map((item) => (
              <MenuItem
                key={item.key}
                value={item.key}
                disabled={!item.available}
                data-testid={`dataset-option-${item.key}`}
                title={item.available ? item.scope_label : item.unavailable_reason ?? "Not available"}
              >
                {item.name}{!item.available && " · unavailable"}
              </MenuItem>
            ))}
            {/* Development fixtures (MAmmoTab, MAmmoTab25, AIDA stress tests) are not research datasets: listed only while one is
                open (their routes, e.g. ?dataset=mammotab, keep working for tests and reproducibility). MUI
                Select needs flat children, so the groups are subheaders rather than nested lists. */}
            {(devTable.length > 0 || devPlanner.length > 0) && <ListSubheader>Development fixture (open)</ListSubheader>}
            {devTable.map((item) => <MenuItem key={item.key} value={item.key} data-testid={`dataset-option-${item.key}`}>{item.name} · development fixture</MenuItem>)}
            {devPlanner.map((item) => option(item, " · development fixture"))}
          </Select>
        </FormControl>
      )}
      <Box minWidth={0} className="flex-1 overflow-hidden">
        <p className="m-0 text-[11px] font-medium text-white/70">
          Current task
        </p>
        <p className="m-0 truncate text-[13px] font-semibold text-white">
          “{reviewMention}”{taskTitle.replace(/[“”"]/g, "").trim().toLowerCase() === reviewMention.trim().toLowerCase() ? "" : ` · ${taskTitle}`}
        </p>
      </Box>
      <Stack direction="row" spacing={0.75} alignItems="center">
        <Tooltip title="Undo last unsaved decision">
          <span>
            <IconButton
              size="small"
              aria-label="Undo last unsaved decision"
              disabled={undoDisabled}
              onClick={onUndo}
              sx={appBarControl}
            >
              <Undo2 size={18} />
            </IconButton>
          </span>
        </Tooltip>
        <Tooltip title="Revert all unsaved changes">
          <span>
            <IconButton
              size="small"
              aria-label="Revert all unsaved changes"
              disabled={revertDisabled}
              onClick={onRevert}
              sx={appBarControl}
            >
              <RotateCcw size={18} />
            </IconButton>
          </span>
        </Tooltip>
        <Button
          size="small"
          startIcon={<History />}
          disabled={historyDisabled}
          onClick={onOpenHistory}
          sx={appBarControl}
        >
          History
        </Button>
      </Stack>
    </header>
  );
}
