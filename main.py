import sys

if __name__ == "__main__":
    if sys.platform == "ios":
        sys.argv = ["LeakedZone"]
    from downloader.app import main

    raise SystemExit(main())
