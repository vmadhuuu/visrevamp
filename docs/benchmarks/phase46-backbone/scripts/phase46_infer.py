"""Phase 46: convert a learned representation + reviewer evidence into a repair-boundary support.

NO Poisson or clamped propagation runs here. The only step retained from VisRevamp is the
population-relative calibration -- dividing the signed score by its own spread over untaught
cells -- because the frozen R1 authorization thresholds are defined on that scale. It is a
calibration of the new model's output, not a fallback to the old operator.
"""
import numpy as np
import torch

from phase42_methods import (EXCLUDE_DOMINANCE, INCLUDE_DOMINANCE, INCLUDE_CONNECTION,
                             MINIMUM_CONNECTION, ONE_SIDED_CONNECTION, Inference, connections,
                             decision_include)
from phase44_acquire import FROZEN_LOCAL, FROZEN_RELATIVE


def prototype_support(embeddings, positives, negatives):
    """Score every cell against the corrected-positive prototype and, when present, the
    counterexample prototype."""
    z = torch.nn.functional.normalize(embeddings, dim=1)
    positive = torch.nn.functional.normalize(z[positives].mean(0, keepdim=True), dim=1)
    signed = (z @ positive.T).squeeze(1)
    if negatives:
        negative = torch.nn.functional.normalize(z[negatives].mean(0, keepdim=True), dim=1)
        signed = signed - (z @ negative.T).squeeze(1)
    return signed.detach().cpu().numpy()


def support_from_scores(signed, positives, negatives, n):
    taught = np.zeros(n, dtype=bool)
    taught[list(positives) + list(negatives)] = True
    untaught = ~taught
    spread = float(np.abs(signed[untaught]).max()) if untaught.any() else 0.0
    scaled = np.clip(signed / spread, -1.0, 1.0) if spread > 0 else np.zeros(n)
    support = np.column_stack([(1 + scaled) / 2, (1 - scaled) / 2])
    support[list(positives)] = (1.0, 0.0)
    if negatives:
        support[list(negatives)] = (0.0, 1.0)
    return support


def build_inference(adjacency, support, positives, negatives):
    """Suggestion logic identical to the reference path; only `support` has a new origin."""
    n = adjacency.shape[0]
    one_sided = not (positives and negatives)
    positive_connection = connections(adjacency, list(positives), set(negatives))
    negative_connection = connections(adjacency, list(negatives), set(positives))
    taught = np.zeros(n, dtype=bool)
    taught[list(positives) + list(negatives)] = True
    reachable = (positive_connection > 0) | (negative_connection > 0)
    mass = support.sum(axis=1)
    dominance = np.divide(support[:, 0], mass, out=np.zeros(n), where=mass > 0)
    base_include = np.zeros(n, dtype=bool)
    base_exclude = np.zeros(n, dtype=bool)
    base_include[list(positives)] = True
    base_exclude[list(negatives)] = True
    free = (~taught) & reachable
    if one_sided:
        hit = free & (positive_connection >= ONE_SIDED_CONNECTION)
        base_include |= hit
    else:
        include_dominant = dominance >= INCLUDE_DOMINANCE
        base_include |= free & include_dominant & (positive_connection >= MINIMUM_CONNECTION)
        base_exclude |= (free & ((1 - dominance) >= EXCLUDE_DOMINANCE)
                         & (negative_connection >= MINIMUM_CONNECTION) & ~include_dominant)
    return Inference(support, positive_connection, negative_connection,
                     base_include, base_exclude, one_sided)


def r1_decision(adjacency, inference, positives, negatives):
    lc, rs = (0.0, 0.0) if inference.one_sided else (FROZEN_LOCAL, FROZEN_RELATIVE)
    return decision_include(adjacency, inference, list(positives), list(negatives),
                            local_consistency=lc, minimum_relative_support=rs)
