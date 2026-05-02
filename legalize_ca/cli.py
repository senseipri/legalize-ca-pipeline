"""CLI entry point for legalize-ca-pipeline.

Usage:
    legalize-ca federal [--output-dir DIR] [--include-regs]
    legalize-ca bc [--output-dir DIR]
    legalize-ca all [--output-dir DIR]
"""

from __future__ import annotations

import logging
import sys
from pathlib import Path

import click

from .commit import BOOTSTRAP, commit_law, init_repo
from .fetchers.bc import BCFetcher
from .fetchers.texas import TexasFetcher
from .fetchers.federal import FederalFetcher
from .fetchers.canlii import CanLIIFetcher
from .transform import write_law

logger = logging.getLogger("legalize_ca")


def setup_logging(verbose: bool = False) -> None:
    """Configure logging."""
    level = logging.DEBUG if verbose else logging.INFO
    logging.basicConfig(
        level=level,
        format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
        datefmt="%H:%M:%S",
    )


@click.group()
@click.option("-v", "--verbose", is_flag=True, help="Enable debug logging")
def main(verbose: bool) -> None:
    """legalize-ca: Canadian legislation as Git-tracked Markdown."""
    setup_logging(verbose)


@main.command()
@click.option(
    "--output-dir", "-o",
    type=click.Path(),
    default="./legalize-ca",
    help="Output directory for the Git repository",
)
@click.option(
    "--include-regs",
    is_flag=True,
    default=False,
    help="Also fetch regulations (not just Acts)",
)
@click.option(
    "--local-xml",
    type=click.Path(exists=True),
    default=None,
    help="Path to local clone of justicecanada/laws-lois-xml",
)
@click.option("--limit", type=int, default=0, help="Limit number of laws (0 = all)")
def federal(output_dir: str, include_regs: bool, local_xml: str | None, limit: int) -> None:
    """Fetch and commit Canadian federal legislation."""
    out = Path(output_dir)
    init_repo(out)

    fetcher = FederalFetcher()
    count = 0

    if local_xml:
        logger.info(f"Parsing from local XML: {local_xml}")
        source = fetcher.fetch_from_local_xml(Path(local_xml))
    else:
        logger.info("Fetching federal legislation from Justice Canada...")
        source = fetcher.fetch_all(include_regulations=include_regs)

    for doc in source:
        # Write markdown
        write_law(doc, out)
        # Commit
        commit_law(doc, out, commit_type=BOOTSTRAP)

        count += 1
        if limit and count >= limit:
            logger.info(f"Reached limit of {limit} laws")
            break

    logger.info(f"Done! {count} federal laws committed to {out}")


@main.command()
@click.option(
    "--output-dir", "-o",
    type=click.Path(),
    default="./legalize-ca",
    help="Output directory for the Git repository",
)
@click.option("--limit", type=int, default=0, help="Limit number of laws (0 = all)")
def bc(output_dir: str, limit: int) -> None:
    """Fetch and commit British Columbia legislation."""
    out = Path(output_dir)
    init_repo(out)

    fetcher = BCFetcher()
    count = 0

    logger.info("Fetching BC legislation via CiviX API...")
    for doc in fetcher.fetch_all():
        write_law(doc, out)
        commit_law(doc, out, commit_type=BOOTSTRAP)

        count += 1
        if limit and count >= limit:
            logger.info(f"Reached limit of {limit} laws")
            break

    logger.info(f"Done! {count} BC laws committed to {out}")

@main.command()
@click.option(
    "--output-dir", "-o",
    type=click.Path(),
    default="./legalize-us",
    help="Output directory for the Git repository",
)
@click.option("--limit", type=int, default=0, help="Limit number of laws (0 = all)")
def texas(output_dir: str, limit: int) -> None:
    """Fetch and commit Texas legislation."""
    from pathlib import Path
    from .commit import init_repo, commit_law, BOOTSTRAP
    from .transform import write_law

    out = Path(output_dir)
    init_repo(out)

    fetcher = TexasFetcher()
    count = 0

    logger.info("Fetching Texas legislation...")

    for doc in fetcher.fetch_all():
        write_law(doc, out)
        commit_law(doc, out, commit_type=BOOTSTRAP)

        count += 1
        if limit and count >= limit:
            logger.info(f"Reached limit of {limit}")
            break

    logger.info(f"Done! {count} Texas laws committed.")

def _canlii_province_command(province_code: str, province_name: str):
    """Factory: creates a Click command for a CanLII province fetcher."""
    @main.command(name=province_code)
    @click.option(
        "--output-dir", "-o",
        type=click.Path(),
        default=f"./legalize-ca-{province_code}",
        help="Output directory for the Git repository",
    )
    @click.option(
        "--api-key", "-k",
        required=True,
        envvar="CANLII_API_KEY",
        help="CanLII API key (or set CANLII_API_KEY env var)",
    )
    @click.option("--include-regs", is_flag=True, default=False, help="Also fetch regulations")
    @click.option("--limit", type=int, default=0, help="Limit number of laws (0 = all)")
    def _cmd(output_dir: str, api_key: str, include_regs: bool, limit: int) -> None:
        f"""Fetch and commit {province_name} legislation via CanLII API."""
        out = Path(output_dir)
        init_repo(out)

        fetcher = CanLIIFetcher(api_key=api_key, province=province_code)
        count = 0

        logger.info(f"Fetching {province_name} legislation via CanLII API...")
        for doc in fetcher.fetch_all(include_regulations=include_regs):
            write_law(doc, out)
            commit_law(doc, out, commit_type=BOOTSTRAP)
            count += 1
            if limit and count >= limit:
                logger.info(f"Reached limit of {limit} laws")
                break

        logger.info(f"Done! {count} {province_name} laws committed to {out}")

    return _cmd


# Register province commands
_canlii_province_command("on", "Ontario")
_canlii_province_command("ab", "Alberta")
_canlii_province_command("qc", "Quebec")


@main.command()
@click.option(
    "--output-dir", "-o",
    type=click.Path(),
    default="./legalize-ca",
    help="Output directory for the Git repository",
)
@click.option("--limit", type=int, default=0, help="Limit per jurisdiction (0 = all)")
def all(output_dir: str, limit: int) -> None:
    """Fetch and commit all available Canadian legislation."""
    from click import Context

    ctx = click.get_current_context()

    logger.info("=== Fetching Federal legislation ===")
    ctx.invoke(federal, output_dir=output_dir, include_regs=True, local_xml=None, limit=limit)

    logger.info("=== Fetching BC legislation ===")
    ctx.invoke(bc, output_dir=output_dir, limit=limit)

    logger.info("=== All done! ===")




@main.command("us-federal")
@click.option(
    "--output-dir", "-o",
    type=click.Path(),
    default="./legalize-us",
    help="Output directory for the Git repository",
)
@click.option("--local-xml", type=click.Path(exists=True), default=None, help="Local directory with USLM XML files")
@click.option("--titles", type=str, default=None, help="Comma-separated title numbers (e.g. 1,5,18)")
@click.option("--limit", type=int, default=0, help="Limit number of titles (0 = all)")
def us_federal(output_dir: str, local_xml: str | None, titles: str | None, limit: int) -> None:
    """Fetch and commit US Code (USLM XML)."""
    from .fetchers.us_federal import USFederalFetcher

    out = Path(output_dir)
    init_repo(out)

    fetcher = USFederalFetcher()
    count = 0

    title_list = None
    if titles:
        title_list = [int(t.strip()) for t in titles.split(",")]

    if local_xml:
        source = fetcher.fetch_from_local_xml(Path(local_xml))
    else:
        source = fetcher.fetch_all(titles=title_list)

    for doc in source:
        write_law(doc, out)
        commit_law(doc, out, commit_type=BOOTSTRAP)
        count += 1
        if limit and count >= limit:
            logger.info(f"Reached limit of {limit} titles")
            break

    logger.info(f"Done! {count} US titles committed to {out}")

if __name__ == "__main__":
    main()
