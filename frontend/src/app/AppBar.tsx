import { History, RotateCcw, Undo2 } from "lucide-react";
import {
  Box,
  Button,
  FormControl,
  IconButton,
  InputLabel,
  MenuItem,
  Select,
  Stack,
  Tooltip,
} from "@mui/material";
import type { api } from "../services/api";
import type { RealDatasetKey } from "../types";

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
const GOVERNED = "__governed__";

/** App bar: the interface's blue as chrome, white controls, and a display face for the name. */
export function AppBar({
  showDatasetSelector,
  datasets,
  datasetKey,
  onDatasetChange,
  governed = null,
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
  /** Text populations with reference governance, offered as one more entry; selected while one is open. */
  governed?: { label: string; selected: boolean; onSelect: () => void } | null;
  reviewMention: string;
  taskTitle: string;
  undoDisabled: boolean;
  onUndo: () => void;
  revertDisabled: boolean;
  onRevert: () => void;
  historyDisabled: boolean;
  onOpenHistory: () => void;
}) {
  return (
    <header className="flex min-h-[48px] min-w-[1180px] items-center gap-3 overflow-hidden border-b border-[#174d91] bg-[#1f5fb0] px-3 text-white shadow-[0_1px_0_rgba(255,255,255,.08)_inset]">
      <a
        href="/"
        className="shrink-0 px-1.5 text-[21px] font-bold leading-none tracking-[-0.01em] text-white no-underline hover:text-white/85"
        style={{
          fontFamily: "'Space Grotesk', 'Avenir Next', system-ui, sans-serif",
        }}
      >
        VisRevamp
      </a>
      <div className="h-6 w-px shrink-0 bg-white/25" />
      {showDatasetSelector && (
        <FormControl size="small" sx={appBarSelect}>
          <InputLabel>Dataset</InputLabel>
          <Select
            data-testid="dataset-selector"
            label="Dataset"
            value={governed?.selected ? GOVERNED : datasetKey}
            onChange={(event) =>
              event.target.value === GOVERNED ? governed?.onSelect() : onDatasetChange(event.target.value as RealDatasetKey)
            }
          >
            {datasets.map((item) => (
              <MenuItem
                key={item.key}
                value={item.key}
                disabled={!item.available}
              >
                {item.name}
              </MenuItem>
            ))}
            {governed && <MenuItem value={GOVERNED} data-testid="dataset-option-governed">{governed.label}</MenuItem>}
          </Select>
        </FormControl>
      )}
      <Box minWidth={0} className="flex-1 overflow-hidden">
        <p className="m-0 text-[11px] font-medium text-white/70">
          Current task
        </p>
        <p className="m-0 truncate text-[13px] font-semibold text-white">
          “{reviewMention}” · {taskTitle}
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
