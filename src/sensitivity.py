

import copy
import logging
from typing import List, Optional

from src import CFin, LBORes

logger = logging.getLogger(__name__)

#  Entry Multiple × Exit Multiple sensitivity

def entry_exit_sensitivity(
    company: CFin,
    asm: dict,
    entry_multiples: List[float],
    exit_multiples: List[float],
) -> List[List[Optional[float]]]:
    
    from src.lbo_model import run_lbo_model

    grid: List[List[Optional[float]]] = []

    for entry_mult in entry_multiples:
        row: List[Optional[float]] = []
        for exit_mult in exit_multiples:
            case_assumptions = copy.deepcopy(asm)

            try:
                result: LBORes = run_lbo_model(
                    company, case_assumptions,
                    ent_m=entry_mult,
                    ext_m=exit_mult,
                )
                irr = result.returns.irr if result.error is None else None
            except Exception:
                logger.debug(
                    "Model failed for entry=%.1fx, exit=%.1fx",
                    entry_mult,
                    exit_mult,
                    exc_info=True,
                )
                irr = None

            row.append(irr)
        grid.append(row)

    logger.info(
        "Entry/Exit sensitivity: %d × %d = %d scenarios evaluated",
        len(entry_multiples),
        len(exit_multiples),
        len(entry_multiples) * len(exit_multiples),
    )
    return grid

#  Leverage Ratio × Exit Multiple sensitivity

def leverage_exit_sensitivity(
    company: CFin,
    asm: dict,
    leverage_ratios: List[float],
    exit_multiples: List[float],
) -> List[List[Optional[float]]]:
    
    from src.lbo_model import run_lbo_model

    grid: List[List[Optional[float]]] = []

    for lev_ratio in leverage_ratios:
        row: List[Optional[float]] = []
        for exit_mult in exit_multiples:
            case_assumptions = copy.deepcopy(asm)

            case_assumptions["debt_pct"] = lev_ratio

            try:
                result: LBORes = run_lbo_model(
                    company, case_assumptions,
                    ext_m=exit_mult,
                )
                irr = result.returns.irr if result.error is None else None
            except Exception:
                logger.debug(
                    "Model failed for leverage=%.0f%%, exit=%.1fx",
                    lev_ratio * 100,
                    exit_mult,
                    exc_info=True,
                )
                irr = None

            row.append(irr)
        grid.append(row)

    logger.info(
        "Leverage/Exit sensitivity: %d × %d = %d scenarios evaluated",
        len(leverage_ratios),
        len(exit_multiples),
        len(leverage_ratios) * len(exit_multiples),
    )
    return grid
