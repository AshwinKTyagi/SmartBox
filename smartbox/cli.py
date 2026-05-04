from __future__ import annotations
import os
import sys
from pathlib import Path

os.environ.setdefault("HF_HUB_DISABLE_PROGRESS_BARS", "1")
os.environ.setdefault("TOKENIZERS_PARALLELISM", "false")

import warnings
warnings.filterwarnings("ignore", message=".*unauthenticated.*", category=UserWarning)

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
        click.echo(f"Indexing {path.name}...")
        try:
            removed = store.delete_doc(str(abs_path))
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
        click.echo(f"  Indexing {path.name}...")
        try:
            removed = store.delete_doc(str(abs_path))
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
    for abs_path, chunk_count in docs.items():
        display = Path(abs_path).name
        entry = get_entry(manifest, abs_path)
        if entry:
            click.echo(f"  {display}  ({chunk_count} chunks)")
            click.echo(f"    path:    {abs_path}")
            click.echo(f"    indexed: {entry['last_indexed']}")
        else:
            click.echo(f"  {display}  ({chunk_count} chunks)")
            click.echo(f"    path:    {abs_path}  (manifest entry missing — re-add to refresh)")


@main.command()
@click.argument("filename")
def remove(filename: str) -> None:
    """Remove a document from the index by filename or path."""
    store = SmartBoxStore()
    manifest = load_manifest()

    resolved = str(Path(filename).resolve())
    matching_keys = [k for k in manifest if k == resolved or Path(k).name == filename]

    if len(matching_keys) > 1:
        click.echo(f"Ambiguous: '{filename}' matches multiple tracked files:")
        for k in matching_keys:
            click.echo(f"  {k}")
        click.echo("Re-run with the full path to remove a specific file.")
        sys.exit(1)

    key = matching_keys[0] if matching_keys else resolved

    count = store.delete_doc(key)
    if count:
        click.echo(f"Removed {count} chunks for '{Path(key).name}'.")
        remove_file(manifest, key)
        save_manifest(manifest)
    else:
        orphan = get_entry(manifest, key)
        if orphan:
            click.echo(f"No chunks found for '{Path(key).name}', but it has a manifest entry.")
            if click.confirm("Remove orphaned manifest entry?", default=True):
                remove_file(manifest, key)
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

    if filename:
        resolved = str(Path(filename).resolve())
        if resolved in manifest:
            targets = {resolved: manifest[resolved]}
        else:
            matches = {k: v for k, v in manifest.items() if Path(k).name == filename}
            if not matches:
                click.echo(f"'{filename}' is not in the manifest. Use 'smartbox add' to track it.")
                sys.exit(1)
            if len(matches) > 1:
                click.echo(f"Ambiguous: '{filename}' matches multiple tracked files:")
                for k in matches:
                    click.echo(f"  {k}")
                click.echo("Re-run with the full path to sync a specific file.")
                sys.exit(1)
            targets = matches
    else:
        targets = manifest

    any_missing = False
    for name, entry in targets.items():
        display = Path(name).name
        path = Path(entry["abs_path"])
        if not path.exists():
            click.echo(f"  {display}: WARNING — file not found at {path}")
            any_missing = True
            continue

        stale, reason = is_stale(entry, path)
        if not stale and not force:
            click.echo(f"  {display}: up to date")
            continue

        action = "forced re-index" if force and not stale else reason
        click.echo(f"  {display}: {action} — re-indexing...")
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
