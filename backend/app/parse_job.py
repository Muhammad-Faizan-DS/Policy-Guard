"""Bounded subprocess entry point; invoked only with server-owned file paths."""
import json
from pathlib import Path
import sys
import argparse
from .parsing import parse,ParseFailure


def main():
    cli=argparse.ArgumentParser()
    cli.add_argument('path',type=Path)
    cli.add_argument('--max-bytes',type=int,default=10*1024*1024)
    cli.add_argument('--max-pages',type=int,default=30)
    cli.add_argument('--max-chars',type=int,default=50000)
    args=cli.parse_args()
    path=args.path
    try:
        sections=parse(path.read_bytes(),path.suffix.lower(),max_bytes=args.max_bytes,max_pages=args.max_pages,max_chars=args.max_chars)
        print(json.dumps({'sections':[{'location':s.location,'text':s.text} for s in sections]}))
    except ParseFailure as error:
        print(json.dumps({'error':error.code}))
        return 2
    return 0


if __name__=='__main__':
    raise SystemExit(main())
