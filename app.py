"""Command-line entry point for the local mechanic manual retriever."""
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent / 'work'))

from manual_rag import main


if __name__ == '__main__':
    # Preserve Thai text when stdout is redirected in Windows terminals.
    if hasattr(sys.stdout, 'reconfigure'):
        sys.stdout.reconfigure(encoding='utf-8')
    main()
