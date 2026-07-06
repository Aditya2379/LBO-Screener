

import csv
import logging
import os
from pathlib import Path
from typing import List, Optional

from rich.console import Console
from rich.progress import (
    BarColumn,
    MofNCompleteColumn,
    Progress,
    SpinnerColumn,
    TextColumn,
    TimeElapsedColumn,
)

from src import CFin, LBORes, ScreeningResult

logger = logging.getLogger(__name__)
console = Console()

def load_tickers(source: str) -> List[str]:
    
    tickers: List[str] = []
    source_path = Path(source)

    if source_path.is_file():
        ext = source_path.suffix.lower()
        logger.info("Loading tickers from file: %s", source_path)

        if ext == ".csv":
            tickers = _load_tickers_csv(source_path)
        else:
            # .txt or any other plain-text format
            tickers = _load_tickers_txt(source_path)
    else:
        # Treat as comma-separated string
        tickers = [t.strip().upper() for t in source.split(",") if t.strip()]

    # De-duplicate while preserving order
    seen: set[str] = set()
    unique: List[str] = []
    for t in tickers:
        if t and t not in seen:
            seen.add(t)
            unique.append(t)

    logger.info("Loaded %d unique tickers", len(unique))
    return unique

def _load_tickers_txt(path: Path) -> List[str]:
    
    tickers: List[str] = []
    with open(path, "r", encoding="utf-8") as fh:
        for line in fh:
            cleaned = line.strip().upper()
            # Skip blank lines and comments
            if cleaned and not cleaned.startswith("#"):
                tickers.append(cleaned)
    return tickers

def _load_tickers_csv(path: Path) -> List[str]:
    
    tickers: List[str] = []
    with open(path, "r", encoding="utf-8", newline="") as fh:
        reader = csv.reader(fh)
        for row_idx, row in enumerate(reader):
            if not row:
                continue
            cell = row[0].strip().upper()
            if row_idx == 0 and cell in (
                "TICKER", "SYMBOL", "STOCK", "CODE", "NAME",
            ):
                continue
            if cell:
                tickers.append(cell)
    return tickers

def screen_companies(
    tickers: List[str],
    asm: dict,
    ent_m: Optional[float] = None,
    ext_m: Optional[float] = None,
) -> List[ScreeningResult]:
    
    # Lazy imports to avoid circular dependencies
    from src.data_fetcher import fetch_company_data
    from src.lbo_model import run_lbo_model

    # Apply optional overrides
    if ent_m is not None:
        asm = {**asm, "ent_m": ent_m}
    if ext_m is not None:
        asm = {**asm, "ext_m": ext_m}

    results: List[ScreeningResult] = []

    with Progress(
        SpinnerColumn(),
        TextColumn("[bold blue]{task.description}"),
        BarColumn(bar_width=40),
        MofNCompleteColumn(),
        TimeElapsedColumn(),
        console=console,
    ) as progress:
        task = progress.add_task("Screening companies…", total=len(tickers))

        for ticker in tickers:
            progress.update(task, description=f"Screening {ticker}")

            try:
                company: CFin = fetch_company_data(ticker)
                lbo_result: LBORes = run_lbo_model(company, asm)

                if lbo_result.error:
                    results.append(
                        ScreeningResult(
                            rank=0,
                            ticker=ticker,
                            company_name=company.company_name,
                            market=company.market,
                            ev_ebitda=company.ev_ebitda,
                            entry_equity=0.0,
                            irr=0.0,
                            moic=0.0,
                            total_leverage=0.0,
                            status="error",
                            error_message=lbo_result.error,
                        )
                    )
                else:
                    results.append(
                        ScreeningResult(
                            rank=0,
                            ticker=ticker,
                            company_name=company.company_name,
                            market=company.market,
                            ev_ebitda=company.ev_ebitda,
                            entry_equity=lbo_result.returns.entry_equity,
                            irr=lbo_result.returns.irr,
                            moic=lbo_result.returns.moic,
                            total_leverage=lbo_result.sources_and_uses.total_leverage,
                            status="success",
                        )
                    )

            except Exception as exc:
                logger.warning("Failed to screen %s: %s", ticker, exc, exc_info=True)
                results.append(
                    ScreeningResult(
                        rank=0,
                        ticker=ticker,
                        company_name=ticker,  # Best we have
                        market="",
                        ev_ebitda=0.0,
                        entry_equity=0.0,
                        irr=0.0,
                        moic=0.0,
                        total_leverage=0.0,
                        status="error",
                        error_message=str(exc)[:200],
                    )
                )

            progress.advance(task)

    results.sort(
        key=lambda r: (r.status != "success", -r.irr, r.ticker),
    )
    for i, r in enumerate(results, start=1):
        r.rank = i

    logger.info(
        "Screening complete: %d/%d succeeded",
        sum(1 for r in results if r.status == "success"),
        len(results),
    )
    return results
