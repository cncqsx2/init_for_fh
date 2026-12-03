# Docker Image Transfer and Import Verification

Generated on 2026-11-19. All four archives contain `linux/arm64` images.
They are not suitable for a native `linux/amd64`/`x86_64` host unless that
host has working ARM64 emulation.

## Archive checksums

SHA-256 is the primary integrity check. MD5 is included for compatibility with
older systems, but it should not be used as the only security check.

| Image tag | Archive | Bytes | MD5 | SHA-256 |
|---|---|---:|---|---|
| `stream-monitor:ubuntu-26.04` | `stream-monitor_ubuntu-26.04_arm64.tar.gz` | 49,760,881 | `92eae9ebec8510059012e7f85fdc1aae` | `9d6f241ecd4ee799b9abad3c9ec46471f12eef04ee3acfdfb2e6498782077c52` |
| `file2rtsp:ubuntu-26.04` | `file2rtsp_ubuntu-26.04_arm64.tar.gz` | 246,759,193 | `1e48fab4ead4dbb7c1b62fe256159b8a` | `b6cf7ff3d3c63e705c8896d8d2adceeaba4ff7615e0a882562ccebeae8ee4d7e` |
| `mediamtx-api:ubuntu-26.04` | `mediamtx-api_ubuntu-26.04_arm64.tar.gz` | 77,565,870 | `fde83ce99eaa3e434eb1caebc991d311` | `36d4250d76535d3d5eddd946a6cf976ab6ec982b8629739137f9066d91c253ed` |
| `nginx:alpine` | `nginx_alpine_arm64.tar.gz` | 26,294,804 | `9b45deffccab4103f6696b3bef59d7b7` | `879cd0d1bc0c7e0420616fbf9a956ad311b55e62b76b555740ce0a5c21482d70` |

Verify the transferred files before importing them:

```sh
md5sum *_arm64.tar.gz
sha256sum *_arm64.tar.gz

gzip -t stream-monitor_ubuntu-26.04_arm64.tar.gz
gzip -t file2rtsp_ubuntu-26.04_arm64.tar.gz
gzip -t mediamtx-api_ubuntu-26.04_arm64.tar.gz
gzip -t nginx_alpine_arm64.tar.gz
```

If a SHA-256 value differs from the table, do not import that file.

## Import the images

Using `gzip -dc` explicitly is more compatible with older Docker releases than
passing a compressed archive directly to `docker load`:

```sh
gzip -dc stream-monitor_ubuntu-26.04_arm64.tar.gz | docker load
gzip -dc file2rtsp_ubuntu-26.04_arm64.tar.gz | docker load
gzip -dc mediamtx-api_ubuntu-26.04_arm64.tar.gz | docker load
gzip -dc nginx_alpine_arm64.tar.gz | docker load
```

Each command must exit successfully and report the corresponding loaded tag.
If loading fails, an older image with the same tag can remain installed; do not
assume that the tag was updated.

Confirm the host and imported image architectures:

```sh
uname -m

docker inspect --format='tag={{index .RepoTags 0}} id={{.Id}} arch={{.Architecture}}' \
  stream-monitor:ubuntu-26.04
docker inspect --format='tag={{index .RepoTags 0}} id={{.Id}} arch={{.Architecture}}' \
  file2rtsp:ubuntu-26.04
docker inspect --format='tag={{index .RepoTags 0}} id={{.Id}} arch={{.Architecture}}' \
  mediamtx-api:ubuntu-26.04
docker inspect --format='tag={{index .RepoTags 0}} id={{.Id}} arch={{.Architecture}}' \
  nginx:alpine
```

Expected architecture: `arm64` (`uname -m` normally reports `aarch64`).

## Image configuration fingerprints

The following are the SHA-256 digests of the image configuration objects stored
inside the exported archives:

| Image tag | Configuration digest |
|---|---|
| `stream-monitor:ubuntu-26.04` | `03eb457358e4959f0681ef01386161f19e6f7fffefa29ec437ea52dc96e3af84` |
| `file2rtsp:ubuntu-26.04` | `aefd04a1a8683681a78d3b70d181305240852e9a767819df164f85aaca13ecba` |
| `mediamtx-api:ubuntu-26.04` | `9ffa0f10620c7790c4b21d4fb02e7752d08f09afb7cc5c9800afbfd8883f176a` |
| `nginx:alpine` | `7db22640b020292f56a05da2a1ccdf7d44c1f321b71444ffca55192dae23f664` |

Classic content-addressable Docker stores often display this configuration
digest as the image ID. New containerd-backed Docker stores can instead display
a manifest or index digest, so a different displayed image ID does not by itself
prove corruption.

The configuration digest can be read directly from an archive:

```sh
tar -xOf file2rtsp_ubuntu-26.04_arm64.tar.gz manifest.json
```

## Verify image contents without mounts

Run a temporary container with an overridden entrypoint. This checks the image
filesystem itself and avoids Compose bind mounts or volumes.

### file2rtsp

```sh
docker run --rm --entrypoint /bin/sh file2rtsp:ubuntu-26.04 -c '
  ls -l /app/file2rtsp
  sha256sum /app/file2rtsp /app/run.sh /usr/local/bin/mediamtx
'
```

Expected:

```text
661c463ddf162b3710f2c2785e0c93b83ed88e646df54f956ae5cdd763beca2d  /app/file2rtsp
5fe22c91f48f525ca68c419560bf556dd9b5cc3e03245cdc66fd83934a255804  /app/run.sh
a1621ba39c0aa58430809df28263865e37a75bb4d2f1c87e642ddf5f3f67b19d  /usr/local/bin/mediamtx
```

### MediaMTX API

```sh
docker run --rm --entrypoint /bin/sh mediamtx-api:ubuntu-26.04 -c '
  sha256sum /usr/local/bin/mtx-api /usr/local/bin/mediamtx /etc/mediamtx.yml
'
```

Expected:

```text
aa5badd626580f4108c850daef17215eb13291fe2eda51ae57123f100abe29d5  /usr/local/bin/mtx-api
a1621ba39c0aa58430809df28263865e37a75bb4d2f1c87e642ddf5f3f67b19d  /usr/local/bin/mediamtx
092a39e0f73f4ae4ba0680418ee758ab3b60e800232c1240f734c3126e728b78  /etc/mediamtx.yml
```

### Stream monitor

```sh
docker run --rm --entrypoint /bin/sh stream-monitor:ubuntu-26.04 -c '
  sha256sum /usr/local/bin/stream-monitor /usr/share/stream-monitor/hls.min.js
'
```

Expected:

```text
3eb42325d0cd884d3b879708d1a8092ec835b13157b3c40d078f0146875f8d17  /usr/local/bin/stream-monitor
413a83e2bb0c77ed0bf0be105d539d17ef45dfd984a0b13ecd3b14a901383938  /usr/share/stream-monitor/hls.min.js
```

### Nginx

```sh
docker run --rm --entrypoint /bin/sh nginx:alpine -c '
  sha256sum /usr/sbin/nginx /docker-entrypoint.sh
'
```

Expected:

```text
fc5885dd197fec54ee287377bf1d13a2a501eb88293dda7c07f9d083d2902400  /usr/sbin/nginx
3372fd90162da30d09f62c245e9c6bfd620fb0bb5b48ab54b16e804c2b9e8aae  /docker-entrypoint.sh
```

## Verify the running container uses the imported image

Updating an image tag does not update an existing container. `docker restart`
continues using the image that was selected when the container was created.

Compare the image referenced by the tag with the image pinned by the container:

```sh
docker inspect --format='tag image={{.Id}}' file2rtsp:ubuntu-26.04
docker inspect --format='container image={{.Image}} mounts={{json .Mounts}}' \
  streamer-file-streamer
```

- If the image IDs differ, remove and recreate the container.
- If a mount has `"Destination":"/app"`, it hides the binary contained in the
  image. Remove or correct that mount.
- If the temporary `docker run` test succeeds but the service container fails,
  the imported image is valid and the problem is in the container configuration.

Recreate a Compose service after verification:

```sh
docker rm -f streamer-file-streamer
docker compose up -d --force-recreate file-streamer
```

For older Compose installations, the command can be `docker-compose` instead of
`docker compose`.

## Very old Docker versions

If the reported Docker version is actually `1.6` or another 2015/2016-era
release, it may not understand the archive layout produced by a current Docker
engine. A failed import can leave an old image under the requested tag, which
looks like a successful update until its contents are checked.

Capture the complete version and load output:

```sh
docker version
gzip -dc file2rtsp_ubuntu-26.04_arm64.tar.gz | docker load
```

If `docker load` does not complete successfully, upgrade the Docker engine or
use an image archive specifically converted for that legacy Docker release.
