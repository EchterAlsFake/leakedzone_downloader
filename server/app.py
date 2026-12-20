"""Private release intake and public, read-only Stable distribution on the origin."""

import asyncio
import hashlib
import hmac
import os
import tempfile
from pathlib import Path

from aiohttp import web

from downloader import release


def checked_path(value):
    try:
        return release.safe_name(value)
    except ValueError:
        raise web.HTTPNotFound() from None


def application(directory, token_digest):
    data = Path(directory)
    blobs = data / "objects"
    blobs.mkdir(parents=True, exist_ok=True)
    pointer = data / "stable.json"
    app = web.Application(client_max_size=release.MANIFEST_LIMIT)
    writing = asyncio.Lock()

    def authorize(request):
        token = request.headers.get("Authorization", "")
        if not token.startswith("Bearer ") or not hmac.compare_digest(
            hashlib.sha256(token[7:].encode()).hexdigest(), token_digest
        ):
            raise web.HTTPUnauthorized()
        if request.headers.get("Content-Encoding"):
            raise web.HTTPUnsupportedMediaType()

    async def upload(request):
        authorize(request)
        digest = request.match_info["digest"]
        dest = blobs / digest
        size = request.content_length
        if not size or size > release.LIMIT:
            raise web.HTTPBadRequest()
        async with writing:
            temp = tempfile.NamedTemporaryFile(dir=blobs, delete=False)
            try:
                checksum = hashlib.sha256()
                with temp:
                    async for chunk in request.content.iter_chunked(256 * 1024):
                        checksum.update(chunk)
                        await asyncio.to_thread(temp.write, chunk)
                    if temp.tell() != size or checksum.hexdigest() != digest:
                        raise web.HTTPBadRequest()
                    temp.flush()
                    os.fsync(temp.fileno())
                os.replace(temp.name, dest)
            finally:
                Path(temp.name).unlink(missing_ok=True)
        return web.Response(status=204)

    async def publish(request):
        authorize(request)
        blob = await request.read()
        try:
            new = release.verify(blob)
        except Exception as exc:
            raise web.HTTPBadRequest() from exc
        async with writing:
            if pointer.exists():
                old = release.verify(pointer.read_bytes(), allow_expired=True)
                previous, proposed = release.info_of(old), release.info_of(new)
                if (
                    new.signed.version <= old.signed.version
                    or release.version(proposed["version"]) < release.version(previous["version"])
                    or (
                        previous["version"] == proposed["version"]
                        and (previous != proposed or old.signed.targets != new.signed.targets)
                    )
                ):
                    raise web.HTTPConflict()
            for target in new.signed.targets.values():
                path = blobs / target.hashes["sha256"]
                if not path.is_file() or path.stat().st_size != target.length:
                    raise web.HTTPConflict()
            # Preserve old download links. Only the atomic pointer selects the live feed.
            record = data / (release.info_of(new)["version"] + ".json")
            for dest in (record, pointer):
                temp = dest.with_suffix(".tmp")
                temp.write_bytes(blob)
                temp.replace(dest)
        return web.Response(status=204)

    async def metadata(request):
        headers = {"Cache-Control": "no-store"}
        if request.path.endswith("release.json"):
            if not pointer.exists():
                raise web.HTTPNotFound(headers=headers)
            return web.Response(
                body=pointer.read_bytes(), content_type="application/json", headers=headers
            )
        if not pointer.exists():
            return web.json_response({"channel": "stable", "files": []}, headers=headers)
        try:
            current = release.verify(pointer.read_bytes())
        except Exception as exc:
            raise web.HTTPServiceUnavailable(headers=headers) from exc
        return web.json_response(release.catalog(current), headers=headers)

    async def download(request):
        key = checked_path(request.match_info["name"])
        ver = request.match_info["version"]
        record = data / (ver + ".json")
        if not record.is_file():
            raise web.HTTPNotFound()
        meta = release.verify(record.read_bytes(), allow_expired=True)
        target = meta.signed.targets.get(key)
        if target is None:
            raise web.HTTPNotFound()
        return web.FileResponse(
            blobs / target.hashes["sha256"],
            headers={
                "Content-Disposition": f'attachment; filename="{Path(key).name}"',
                "Content-Type": "application/octet-stream",
                "Cache-Control": "public, max-age=31536000, immutable",
                "X-Robots-Tag": "noindex",
            },
        )

    app.router.add_get("/api/releases/stable", metadata)
    app.router.add_get("/repo/stable/release.json", metadata)
    app.router.add_get(r"/downloads/{version:[0-9]+\.[0-9]+\.[0-9]+}/{name:.+}", download)
    app.router.add_put(r"/ci/objects/{digest:[0-9a-f]{64}}", upload)
    app.router.add_put("/ci/stable", publish)
    return app


if __name__ == "__main__":
    web.run_app(
        application(os.environ["STATE_DIRECTORY"], os.environ["TOKEN_DIGEST"]),
        host="127.0.0.1",
        port=18167,
        access_log=None,
        print=None,
    )
