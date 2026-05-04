from __future__ import annotations
import sys
from pathlib import Path

import click

from .store import SmartBoxStore
from .ingest import ingest_file
from .query import run_query


@click.group()
def main() -> None:
    """SmartBox — query your documents with local AI."""


@main.command()
@click.argument("files", nargs=-1, required=True, type=click.Path(exists=True, path_type=Path))
def add(files: tuple[Path, ...]) -> None:
    """Parse and index one or more documents."""
    store = SmartBoxStore()
    for path in files:
        click.echo(f"Indexing {path.name}...")
        try:
            # Remove existing chunks for this file before re-indexing
            removed = store.delete_doc(path.name)
            if removed:
                click.echo(f"  Replaced {removed} existing chunks.")
            chunks = ingest_file(path)
            if not chunks:
                click.echo(f"  Warning: no text extracted from {path.name}.", err=True)
                continue
            count = store.add_chunks(chunks)
            click.echo(f"  Added {count} chunks from {path.name}.")
        except ValueError as e:
            click.echo(f"  Error: {e}", err=True)
        except Exception as e:
            click.echo(f"  Failed to index {path.name}: {e}", err=True)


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
    docs = store.list_docs()
    if not docs:
        click.echo("No documents indexed. Use: smartbox add <file>")
        return
    click.echo(f"{len(docs)} document(s) in knowledge base:\n")
    for doc in docs:
        click.echo(f"  {doc}")


@main.command()
@click.argument("filename")
def remove(filename: str) -> None:
    """Remove a document from the index by filename."""
    store = SmartBoxStore()
    count = store.delete_doc(filename)
    if count:
        click.echo(f"Removed {count} chunks for '{filename}'.")
    else:
        click.echo(f"No document named '{filename}' found in the index.")
