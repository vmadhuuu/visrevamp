.PHONY: sim

sim:
	MPLBACKEND=Agg MPLCONFIGDIR=/tmp/visrevamp-matplotlib python3 -m sim.runner
