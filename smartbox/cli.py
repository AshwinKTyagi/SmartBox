from __future__ import annotations
import sys
from pathlib import Path

import click

from .store import SmartBoxStore
from .ingest import ingest_file
from .query import run_query
from .manifest import (
    load_manifest,
    save_manifest,
    record_file,
    remove_file,
    get_entry,
    is_stale,
)


@click.group()
def main() -> None:
    """SmartBox — query your documents with local AI."""


@main.command()
@click.argument("files", nargs=-1, required=True, type=click.Path(exists=True, path_type=Path))
def add(files: tuple[Path, ...]) -> None:
    """Parse and index one or more documents."""
    store = SmartBoxStore()
    manifest = load_manifest()
    for path in files:
        abs_path = path.resolve()
        existing = get_entry(manifest, path.name)
        if existing and existing["abs_path"] != str(abs_path):
            click.echo(
                f"  Warning: '{path.name}' is already tracked from {existing['abs_path']}.\n"
                f"  Replacing with {abs_path}."
            )
            if not click.confirm("  Continue?", default=True):
                click.echo(f"  Skipped {path.name}.")
                continue

        click.echo(f"Indexing {path.name}...")
        try:
            removed = store.delete_doc(path.name)
            if removed:
                click.echo(f"  Replaced {removed} existing chunks.")
            chunks = ingest_file(path)
            if not chunks:
                click.echo(f"  Warning: no text extracted from {path.name}.", err=True)
                continue
            count = store.add_chunks(chunks)
            click.echo(f"  Added {count} chunks from {path.name}.")
            record_file(manifest, abs_path)
            save_manifest(manifest)
        except ValueError as e:
            click.echo(f"  Error: {e}", err=True)
        except Exception as e:
            click.echo(f"  Failed to index {path.name}: {e}", err=True)


@main.command(name="add-dir")
@click.argument("directory", type=click.Path(exists=True, file_okay=False, path_type=Path))
@click.option("--recursive", "-r", is_flag=True, help="Also scan subdirectories.")
def add_dir(directory: Path, recursive: bool) -> None:
    """Index all PDF, DOCX, TXT, and MD files in a directory."""
    extensions = {".pdf", ".docx", ".txt", ".md"}
    glob = "**/*" if recursive else "*"
    files = [f for f in directory.glob(glob) if f.is_file() and f.suffix.lower() in extensions]
    if not files:
        click.echo(f"No supported files found in {directory}.")
        return
    click.echo(f"Found {len(files)} file(s) in {directory}. Indexing...")
    store = SmartBoxStore()
    manifest = load_manifest()
    for path in sorted(files):
        abs_path = path.resolve()
        existing = get_entry(manifest, path.name)
        if existing and existing["abs_path"] != str(abs_path):
            click.echo(
                f"  Skipping {path.name}: already tracked from a different path "
                f"({existing['abs_path']}). Use 'smartbox add {path}' to override."
            )
            continue
        click.echo(f"  Indexing {path.name}...")
        try:
            removed = store.delete_doc(path.name)
            if removed:
                click.echo(f"    Replaced {removed} existing chunks.")
            chunks = ingest_file(path)
            if not chunks:
                click.echo(f"    Warning: no text extracted.", err=True)
                continue
            count = store.add_chunks(chunks)
            click.echo(f"    Added {count} chunks.")
            record_file(manifest, abs_path)
            save_manifest(manifest)
        except ValueError as e:
            click.echo(f"    Error: {e}", err=True)
        except Exception as e:
            click.echo(f"    Failed: {e}", err=True)


@main.command()
@click.argument("question")
def query(question: str) -> None:
    """Ask a question against the indexed documents."""
    store = SmartBoxStore()
    run_query(question, store)


@main.command(name="list")
def list_docs() -> None:
    """List all indexed documents."""
    store = SmartBoxStore()
    docs = store.list_docs_with_counts()
    if not docs:
        click.echo("No documents indexed. Use: smartbox add <file>")
        return
    manifest = load_manifest()
    click.echo(f"{len(docs)} document(s) in knowledge base:\n")
    for name, chunk_count in docs.items():
        entry = get_entry(manifest, name)
        if entry:
            click.echo(f"  {name}  ({chunk_count} chunks)")
            click.echo(f"    path:    {entry['abs_path']}")
            click.echo(f"    indexed: {entry['last_indexed']}")
        else:
            click.echo(f"  {name}  ({chunk_count} chunks)")
            click.echo(f"    path:    not tracked — re-add to enable path memory")


@main.command()
@click.argument("filename")
def remove(filename: str) -> None:
    """Remove a document from the index by filename."""
    store = SmartBoxStore()
    manifest = load_manifest()
    count = store.delete_doc(filename)
    if count:
        click.echo(f"Removed {count} chunks for '{filename}'.")
        remove_file(manifest, filename)
        save_manifest(manifest)
    else:
        orphan = get_entry(manifest, filename)
        if orphan:
            click.echo(f"No chunks found for '{filename}', but it has a manifest entry.")
            if click.confirm("Remove orphaned manifest entry?", default=True):
                remove_file(manifest, filename)
                save_manifest(manifest)
                click.echo("Manifest entry removed.")
        else:
            click.echo(f"No document named '{filename}' found in the index.")


@main.command()
@click.argument("filename", required=False)
@click.option("--force", is_flag=True, help="Re-ingest even if file appears unchanged.")
def sync(filename: str | None, force: bool) -> None:
    """Re-ingest changed files. Syncs all tracked files if no filename given."""
    store = SmartBoxStore()
    manifest = load_manifest()

    if not manifest:
        click.echo("No tracked files. Use 'smartbox add <file>' first.")
        return

    targets = {filename: manifest[filename]} if filename else manifest
    if filename and filename not in manifest:
        click.echo(f"'{filename}' is not in the manifest. Use 'smartbox add' to track it.")
        sys.exit(1)

    any_missing = False
    for name, entry in targets.items():
        path = Path(entry["abs_path"])
        if not path.exists():
            click.echo(f"  {name}: WARNING — file not found at {path}")
            any_missing = True
            continue

        stale, reason = is_stale(entry, path)
        if not stale and not force:
            click.echo(f"  {name}: up to date")
            continue

        action = "forced re-index" if force and not stale else reason
        click.echo(f"  {name}: {action} — re-indexing...")
        try:
            removed = store.delete_doc(name)
            chunks = ingest_file(path)
            if not chunks:
                click.echo(f"    Warning: no text extracted.", err=True)
                continue
            count = store.add_chunks(chunks)
            click.echo(f"    Added {count} chunks.")
            record_file(manifest, path)
            save_manifest(manifest)
        except Exception as e:
            click.echo(f"    Failed: {e}", err=True)

    if any_missing:
        sys.exit(1)
