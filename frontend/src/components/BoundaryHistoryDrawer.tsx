import { Box, Button, Divider, Drawer, Stack, Typography } from "@mui/material";
import type { BoundaryProvenance, RepairBoundary } from "../types";
import { bodyText, cx, emphasisText, labelText, microLabel } from "../styles/boundaryUi";

type Props = {
  open: boolean;
  onClose: () => void;
  versions: RepairBoundary[];
  provenance: BoundaryProvenance[];
  historicalVersion: number | null;
  onSelectVersion: (version: number) => void;
};

export function BoundaryHistoryDrawer({ open, onClose, versions, provenance, historicalVersion, onSelectVersion }: Props) {
  return (
    <Drawer anchor="right" open={open} onClose={onClose}>
      <Box className="w-[380px] bg-[#f4f5f7] p-3">
        <Stack direction="row" justifyContent="space-between" alignItems="center">
          <Typography className={cx(emphasisText, "!text-[15px]")}>Boundary history</Typography>
          <Button onClick={onClose}>Close</Button>
        </Stack>
        <p className={cx(labelText, "m-0")}>Immutable saved versions and provenance</p>
        <Divider className="!my-2.5" />
        <p className={cx(microLabel, "m-0 mb-1.5")}>Versions</p>
        <Stack spacing={0.75}>
          {versions.slice().reverse().map((item) => (
            <Button key={item.boundary_version} variant={historicalVersion === item.boundary_version ? "contained" : "outlined"} color="inherit" onClick={() => onSelectVersion(item.boundary_version)}>
              Version {item.boundary_version} · {item.status}
            </Button>
          ))}
        </Stack>
        <Divider className="!my-3" />
        <p className={cx(microLabel, "m-0 mb-1.5")}>Provenance</p>
        <Stack spacing={0.75}>
          {provenance.slice().reverse().map((event) => (
            <div key={event.id} className="rounded-xl border border-slate-200 bg-white p-2">
              <b className={cx(bodyText, "block font-semibold capitalize text-slate-900")}>{event.event_type.replaceAll("_", " ")} · v{event.boundary_version}</b>
              <p className={cx(labelText, "m-0")}>{event.actor} · {new Date(event.timestamp).toLocaleString()}</p>
              {event.reason && <p className={cx(labelText, "m-0")}>{event.reason}</p>}
            </div>
          ))}
        </Stack>
      </Box>
    </Drawer>
  );
}
